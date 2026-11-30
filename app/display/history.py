import json
from dataclasses import asdict, dataclass

from app.core import json_text


SCHEMA = '''
CREATE TABLE IF NOT EXISTS shown_views (
    sequence INTEGER PRIMARY KEY,
    shown_id TEXT NOT NULL UNIQUE,
    show TEXT NOT NULL,
    payload TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS shown_views_show ON shown_views (show, sequence);
'''


@dataclass(frozen=True)
class ShownView:
    shown_id: str
    show: str
    screen: str
    layout_id: str
    exhibit: str
    revision: str
    text: str
    marks: list[dict]
    previous_shown_id: str | None
    level: int | None = None
    trial_id: str | None = None

    def payload(self):
        data = asdict(self)
        if data['level'] is None:
            del data['level']
        if data['trial_id'] is None:
            del data['trial_id']
        return data


class ShownViewStore:
    def __init__(self, db):
        self.db = db

    def append(self, shown):
        self.db.execute(
            'INSERT INTO shown_views (shown_id, show, payload) VALUES (?, ?, ?)',
            (shown.shown_id, shown.show, json_text(shown.payload())),
        )
        return shown

    def get(self, shown_id):
        row = self.db.execute(
            'SELECT payload FROM shown_views WHERE shown_id = ?', (shown_id,)
        ).fetchone()
        return ShownView(**json.loads(row['payload'])) if row else None

    def for_show(self, show):
        rows = self.db.execute(
            'SELECT payload FROM shown_views WHERE show = ? ORDER BY sequence', (show,)
        )
        return [ShownView(**json.loads(row['payload'])) for row in rows]
