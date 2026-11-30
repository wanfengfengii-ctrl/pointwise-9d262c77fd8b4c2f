import json
from dataclasses import dataclass

from app.core import BusinessError, json_text
from app.display.history import ShownViewStore
from app.layout.placements import PlacementStore
from app.marks.acceptance import AcceptedMarkStore


SCHEMA = '''
CREATE TABLE IF NOT EXISTS closeout_boundaries (
    closeout_id TEXT PRIMARY KEY NOT NULL,
    show TEXT NOT NULL,
    layout_id TEXT NOT NULL,
    shown_ids TEXT NOT NULL,
    mark_ids TEXT NOT NULL,
    FOREIGN KEY (show, layout_id) REFERENCES placements (show, layout_id)
);
'''


@dataclass(frozen=True)
class CloseoutBoundary:
    closeout_id: str
    show: str
    layout_id: str
    shown_ids: tuple[str, ...]
    mark_ids: tuple[str, ...]


class CloseoutBoundaryStore:
    def __init__(self, db):
        self.db = db

    def get(self, closeout_id):
        row = self.db.execute(
            'SELECT show, layout_id, shown_ids, mark_ids FROM closeout_boundaries WHERE closeout_id = ?',
            (closeout_id,),
        ).fetchone()
        if row is None:
            return None
        return CloseoutBoundary(
            closeout_id, row['show'], row['layout_id'],
            tuple(json.loads(row['shown_ids'])), tuple(json.loads(row['mark_ids'])),
        )

    def record(self, boundary):
        self.db.execute(
            'INSERT INTO closeout_boundaries VALUES (?, ?, ?, ?, ?)',
            (boundary.closeout_id, boundary.show, boundary.layout_id,
             json_text(boundary.shown_ids), json_text(boundary.mark_ids)),
        )


def capture_closeout_boundary(db, show, closeout_id):
    placement = PlacementStore(db).current(show)
    if placement is None:
        raise BusinessError(404, 'show_not_found')
    shown_ids = tuple(shown.shown_id for shown in ShownViewStore(db).for_show(show))
    mark_ids = tuple(mark.mark_id for mark in AcceptedMarkStore(db).for_show(show))
    boundary = CloseoutBoundary(closeout_id, show, placement.layout_id, shown_ids, mark_ids)
    CloseoutBoundaryStore(db).record(boundary)
    return boundary
