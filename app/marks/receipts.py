import json
from dataclasses import dataclass

from app.core import BusinessError, json_text
from app.display.history import ShownView
from app.marks.requests import mark_request_fingerprint


SCHEMA = '''
CREATE TABLE IF NOT EXISTS mark_receipts (
    mark_id TEXT PRIMARY KEY NOT NULL REFERENCES accepted_marks (mark_id),
    fingerprint TEXT NOT NULL,
    payload TEXT NOT NULL
);
'''


@dataclass(frozen=True)
class MarkReceipt:
    mark_id: str
    fingerprint: str
    data: dict


def build_mark_receipt(request, shown: ShownView, target):
    data = {
        'mark_id': request.mark_id,
        'show': request.show,
        'shown': shown.payload(),
        'target': {'kind': request.kind, 'id': target},
        'content': request.content,
    }
    return MarkReceipt(request.mark_id, mark_request_fingerprint(request), data)


class MarkReceiptStore:
    def __init__(self, db):
        self.db = db

    def record(self, receipt):
        self.db.execute(
            'INSERT INTO mark_receipts VALUES (?, ?, ?)',
            (receipt.mark_id, receipt.fingerprint, json_text(receipt.data)),
        )

    def get(self, mark_id):
        row = self.db.execute(
            'SELECT fingerprint, payload FROM mark_receipts WHERE mark_id = ?', (mark_id,)
        ).fetchone()
        return MarkReceipt(mark_id, row['fingerprint'], json.loads(row['payload'])) if row else None


def read_mark_receipt(db, mark_id):
    receipt = MarkReceiptStore(db).get(mark_id)
    if receipt is None:
        raise BusinessError(404, 'mark_not_found')
    return receipt.data
