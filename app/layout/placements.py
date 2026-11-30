import json
from dataclasses import dataclass

from app.core import BusinessError, identifier, json_text, require_fields


SCREENS = ('left', 'right')
SCHEMA = '''
CREATE TABLE IF NOT EXISTS placements (
    show TEXT NOT NULL,
    layout_id TEXT NOT NULL,
    slots TEXT NOT NULL,
    PRIMARY KEY (show, layout_id)
);
CREATE TABLE IF NOT EXISTS current_placements (
    show TEXT PRIMARY KEY NOT NULL,
    layout_id TEXT NOT NULL,
    FOREIGN KEY (show, layout_id) REFERENCES placements (show, layout_id)
);
'''


@dataclass(frozen=True)
class Placement:
    show: str
    layout_id: str
    slots: dict[str, tuple[str, str]]

    def public_slots(self):
        return {
            screen: {'exhibit': exhibit, 'revision': revision}
            for screen, (exhibit, revision) in self.slots.items()
        }


def validate_slots(value):
    require_fields(value, *SCREENS)
    slots = {}
    for screen in SCREENS:
        slot = value[screen]
        require_fields(slot, 'exhibit', 'revision')
        slots[screen] = (
            identifier(slot['exhibit'], 'exhibit'),
            identifier(slot['revision'], 'revision'),
        )
    if slots['left'][0] == slots['right'][0]:
        raise BusinessError(422, 'duplicate_exhibit')
    return slots


class PlacementStore:
    def __init__(self, db):
        self.db = db

    def commit(self, placement):
        self.db.execute(
            'INSERT INTO placements (show, layout_id, slots) VALUES (?, ?, ?)',
            (placement.show, placement.layout_id, json_text(placement.slots)),
        )
        self.db.execute(
            'INSERT INTO current_placements (show, layout_id) VALUES (?, ?) '
            'ON CONFLICT(show) DO UPDATE SET layout_id = excluded.layout_id',
            (placement.show, placement.layout_id),
        )
        return placement

    def by_number(self, show, layout_id):
        row = self.db.execute(
            'SELECT show, layout_id, slots FROM placements WHERE show = ? AND layout_id = ?',
            (show, layout_id),
        ).fetchone()
        if row is None:
            return None
        slots = {screen: tuple(key) for screen, key in json.loads(row['slots']).items()}
        return Placement(row['show'], row['layout_id'], slots)

    def current(self, show):
        row = self.db.execute(
            'SELECT layout_id FROM current_placements WHERE show = ?', (show,)
        ).fetchone()
        return self.by_number(show, row['layout_id']) if row else None
