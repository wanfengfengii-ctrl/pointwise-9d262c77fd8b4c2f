import json
from dataclasses import dataclass

from app.core import json_text
from app.display.history import ShownViewStore
from app.layout.mark_reports import MarkReportStore
from app.layout.placements import PlacementStore
from app.layout.views import compose_view


SCHEMA = '''
CREATE TABLE IF NOT EXISTS sealed_shifts (
    closeout_id TEXT PRIMARY KEY NOT NULL REFERENCES closeout_boundaries (closeout_id),
    payload TEXT NOT NULL
);
'''


@dataclass(frozen=True)
class SealedShift:
    closeout_id: str
    data: dict


class SnapshotStore:
    def __init__(self, db):
        self.db = db

    def seal(self, snapshot):
        self.db.execute(
            'INSERT INTO sealed_shifts (closeout_id, payload) VALUES (?, ?)',
            (snapshot.closeout_id, json_text(snapshot.data)),
        )

    def get(self, closeout_id):
        row = self.db.execute(
            'SELECT payload FROM sealed_shifts WHERE closeout_id = ?', (closeout_id,)
        ).fetchone()
        return SealedShift(closeout_id, json.loads(row['payload'])) if row else None


def build_snapshot(db, boundary):
    placement = PlacementStore(db).by_number(boundary.show, boundary.layout_id)
    expected_marks = set(boundary.mark_ids)
    reports = [report for report in MarkReportStore(db).for_show(boundary.show)
               if report.mark_id in expected_marks]
    history = ShownViewStore(db)
    shown = [history.get(shown_id).payload() for shown_id in boundary.shown_ids]
    view = compose_view(db, placement, reports)
    data = {
        'show': boundary.show,
        'closeout_id': boundary.closeout_id,
        'status': 'sealed',
        'view': view,
        'shown': shown,
        'marks': [report.payload() for report in reports],
        'receipt': {
            'closeout_id': boundary.closeout_id,
            'show': boundary.show,
            'layout_id': boundary.layout_id,
            'shown_ids': list(boundary.shown_ids),
            'mark_ids': [report.mark_id for report in reports],
        },
    }
    return SealedShift(boundary.closeout_id, data)
