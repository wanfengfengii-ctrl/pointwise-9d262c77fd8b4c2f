from app.display.history import ShownViewStore


SCHEMA = '''
CREATE TABLE IF NOT EXISTS viewports (
    show TEXT NOT NULL,
    screen TEXT NOT NULL CHECK (screen IN ('left', 'right')),
    shown_id TEXT NOT NULL REFERENCES shown_views (shown_id),
    PRIMARY KEY (show, screen)
);
'''


class ViewportStore:
    def __init__(self, db):
        self.db = db

    def set_shown_view(self, shown):
        self.db.execute(
            'INSERT INTO viewports (show, screen, shown_id) VALUES (?, ?, ?) '
            'ON CONFLICT(show, screen) DO UPDATE SET shown_id = excluded.shown_id',
            (shown.show, shown.screen, shown.shown_id),
        )

    def current_shown_view(self, show, screen):
        row = self.db.execute(
            'SELECT shown_id FROM viewports WHERE show = ? AND screen = ?', (show, screen)
        ).fetchone()
        return ShownViewStore(self.db).get(row['shown_id']) if row else None
