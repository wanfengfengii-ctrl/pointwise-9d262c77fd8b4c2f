from dataclasses import dataclass

from app.core import BusinessError, transaction
from app.display.history import ShownViewStore
from app.marks.receipts import MarkReceiptStore, build_mark_receipt
from app.marks.requests import mark_request_fingerprint, parse_mark_request


SCHEMA = '''
CREATE TABLE IF NOT EXISTS accepted_marks (
    sequence INTEGER PRIMARY KEY,
    mark_id TEXT NOT NULL UNIQUE,
    show TEXT NOT NULL,
    shown_id TEXT NOT NULL REFERENCES shown_views (shown_id),
    kind TEXT NOT NULL CHECK (kind IN ('exhibit', 'screen')),
    target TEXT NOT NULL,
    content TEXT NOT NULL,
    delivered INTEGER NOT NULL DEFAULT 0 CHECK (delivered IN (0, 1))
);
CREATE INDEX IF NOT EXISTS accepted_marks_show ON accepted_marks (show, sequence);
'''
_COLUMNS = 'mark_id, show, shown_id, kind, target, content, delivered'


@dataclass(frozen=True)
class AcceptedMark:
    mark_id: str
    show: str
    shown_id: str
    kind: str
    target: str
    content: str
    delivered: int = 0


class AcceptedMarkStore:
    def __init__(self, db):
        self.db = db

    def insert(self, mark):
        self.db.execute(
            'INSERT INTO accepted_marks (mark_id, show, shown_id, kind, target, content) '
            'VALUES (?, ?, ?, ?, ?, ?)',
            (mark.mark_id, mark.show, mark.shown_id, mark.kind, mark.target, mark.content),
        )

    def get(self, mark_id):
        row = self.db.execute(
            f'SELECT {_COLUMNS} FROM accepted_marks WHERE mark_id = ?', (mark_id,)
        ).fetchone()
        return AcceptedMark(**row) if row else None

    def for_show(self, show):
        rows = self.db.execute(
            f'SELECT {_COLUMNS} FROM accepted_marks WHERE show = ? ORDER BY sequence', (show,)
        )
        return [AcceptedMark(**row) for row in rows]

    def mark_delivered(self, mark_id):
        self.db.execute('UPDATE accepted_marks SET delivered = 1 WHERE mark_id = ?', (mark_id,))


def accept_mark(db, body):
    request = parse_mark_request(body)
    fingerprint = mark_request_fingerprint(request)
    with transaction(db, write=True):
        receipts = MarkReceiptStore(db)
        stored = receipts.get(request.mark_id)
        if stored is not None:
            if stored.fingerprint != fingerprint:
                raise BusinessError(409, 'mark_conflict')
            return stored.data

        shown = ShownViewStore(db).get(request.shown_id)
        if shown is None or shown.show != request.show:
            raise BusinessError(422, 'shown_evidence_required')
        target = shown.exhibit if request.kind == 'exhibit' else shown.screen
        mark = AcceptedMark(
            request.mark_id, request.show, shown.shown_id, request.kind, target, request.content,
        )
        AcceptedMarkStore(db).insert(mark)
        receipt = build_mark_receipt(request, shown, target)
        receipts.record(receipt)
        return receipt.data
