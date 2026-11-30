from app.core import BusinessError, json_text, transaction
from app.display.history import ShownViewStore


SCHEMA = '''
CREATE TABLE IF NOT EXISTS shown_reports (
    shown_id TEXT PRIMARY KEY NOT NULL,
    show TEXT NOT NULL,
    payload TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS shown_reports_show ON shown_reports (show, shown_id);
'''


class ShownReportStore:
    def __init__(self, db):
        self.db = db

    def record_received(self, shown):
        data = json_text(shown.payload())
        self.db.execute(
            'INSERT INTO shown_reports (shown_id, show, payload) VALUES (?, ?, ?) '
            'ON CONFLICT(shown_id) DO NOTHING',
            (shown.shown_id, shown.show, data),
        )
        row = self.db.execute(
            'SELECT show, payload FROM shown_reports WHERE shown_id = ?', (shown.shown_id,)
        ).fetchone()
        if row['show'] != shown.show or row['payload'] != data:
            raise BusinessError(409, 'shown_report_conflict')

    def received_numbers(self, show):
        rows = self.db.execute('SELECT shown_id FROM shown_reports WHERE show = ?', (show,))
        return {row['shown_id'] for row in rows}


def deliver_shown_report(db, show, shown_id):
    shown = ShownViewStore(db).get(shown_id)
    if shown is None or shown.show != show:
        raise BusinessError(422, 'shown_evidence_required')
    with transaction(db, write=True):
        ShownReportStore(db).record_received(shown)
