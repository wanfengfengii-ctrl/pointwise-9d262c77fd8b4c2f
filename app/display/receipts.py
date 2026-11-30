from dataclasses import dataclass

from app.display.history import ShownView, ShownViewStore


SCHEMA = '''
CREATE TABLE IF NOT EXISTS presentation_receipts (
    request_id TEXT PRIMARY KEY NOT NULL,
    request TEXT NOT NULL,
    shown_id TEXT NOT NULL REFERENCES shown_views (shown_id)
);
'''


@dataclass(frozen=True)
class PresentationReceipt:
    request_id: str
    request: str
    shown: ShownView

    def payload(self):
        return {'request_id': self.request_id, 'shown': self.shown.payload()}


class PresentationReceiptStore:
    def __init__(self, db):
        self.db = db

    def record(self, receipt):
        self.db.execute(
            'INSERT INTO presentation_receipts VALUES (?, ?, ?)',
            (receipt.request_id, receipt.request, receipt.shown.shown_id),
        )

    def find(self, request_id):
        row = self.db.execute(
            'SELECT request, shown_id FROM presentation_receipts WHERE request_id = ?',
            (request_id,),
        ).fetchone()
        if row is None:
            return None
        shown = ShownViewStore(self.db).get(row['shown_id'])
        return PresentationReceipt(request_id, row['request'], shown)
