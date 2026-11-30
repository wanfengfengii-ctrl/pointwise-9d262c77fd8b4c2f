from dataclasses import dataclass

from app.core import BusinessError


SCHEMA = '''
CREATE TABLE IF NOT EXISTS mark_reports (
    mark_id TEXT PRIMARY KEY NOT NULL,
    show TEXT NOT NULL,
    shown_id TEXT NOT NULL,
    kind TEXT NOT NULL CHECK (kind IN ('exhibit', 'screen')),
    target TEXT NOT NULL,
    content TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS mark_reports_show ON mark_reports (show, mark_id);
'''


@dataclass(frozen=True)
class MarkReport:
    mark_id: str
    show: str
    shown_id: str
    kind: str
    target: str
    content: str

    def payload(self):
        return {
            'mark_id': self.mark_id,
            'show': self.show,
            'shown_id': self.shown_id,
            'target': {'kind': self.kind, 'id': self.target},
            'content': self.content,
        }


class MarkReportStore:
    def __init__(self, db):
        self.db = db

    def receive(self, report):
        self.db.execute(
            'INSERT INTO mark_reports (mark_id, show, shown_id, kind, target, content) '
            'VALUES (?, ?, ?, ?, ?, ?) ON CONFLICT(mark_id) DO NOTHING',
            (report.mark_id, report.show, report.shown_id, report.kind, report.target, report.content),
        )
        row = self.db.execute(
            'SELECT * FROM mark_reports WHERE mark_id = ?', (report.mark_id,)
        ).fetchone()
        fixed = MarkReport(**row)
        if fixed != report:
            raise BusinessError(409, 'mark_report_conflict')
        return fixed

    def for_show(self, show):
        rows = self.db.execute(
            'SELECT * FROM mark_reports WHERE show = ? ORDER BY mark_id', (show,)
        )
        return [MarkReport(**row) for row in rows]

    def received_numbers(self, show):
        rows = self.db.execute('SELECT mark_id FROM mark_reports WHERE show = ?', (show,))
        return {row['mark_id'] for row in rows}
