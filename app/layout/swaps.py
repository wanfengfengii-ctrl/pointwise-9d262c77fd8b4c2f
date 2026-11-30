from dataclasses import dataclass

from app.core import BusinessError
from app.layout.placements import Placement


SCHEMA = '''
CREATE TABLE IF NOT EXISTS swaps (
    show TEXT NOT NULL,
    swap_id TEXT NOT NULL,
    before_layout TEXT NOT NULL,
    after_layout TEXT NOT NULL,
    undone INTEGER NOT NULL DEFAULT 0 CHECK (undone IN (0, 1)),
    PRIMARY KEY (show, swap_id),
    FOREIGN KEY (show, before_layout) REFERENCES placements (show, layout_id),
    FOREIGN KEY (show, after_layout) REFERENCES placements (show, layout_id)
);
'''


@dataclass(frozen=True)
class Swap:
    show: str
    swap_id: str
    before_layout: str
    after_layout: str
    undone: int


class SwapStore:
    def __init__(self, db):
        self.db = db

    def record(self, show, swap_id, before_layout, after_layout):
        self.db.execute(
            'INSERT INTO swaps (show, swap_id, before_layout, after_layout) '
            'VALUES (?, ?, ?, ?)',
            (show, swap_id, before_layout, after_layout),
        )

    def get(self, show, swap_id):
        row = self.db.execute(
            'SELECT * FROM swaps WHERE show = ? AND swap_id = ?', (show, swap_id)
        ).fetchone()
        return Swap(**row) if row else None

    def mark_undone(self, show, swap_id):
        self.db.execute(
            'UPDATE swaps SET undone = 1 WHERE show = ? AND swap_id = ?', (show, swap_id)
        )


def apply_swap(placements, swaps, show, op_id, layout_id):
    previous = placements.current(show)
    if previous is None:
        raise BusinessError(404, 'show_not_found')
    slots = {'left': previous.slots['right'], 'right': previous.slots['left']}
    changed = placements.commit(Placement(show, layout_id, slots))
    swaps.record(show, op_id, previous.layout_id, changed.layout_id)
    return changed


def undo_swap(placements, swaps, show, swap_id, layout_id):
    swap = swaps.get(show, swap_id)
    current = placements.current(show)
    if swap is None or swap.undone or current is None or current.layout_id != swap.after_layout:
        raise BusinessError(409, 'swap_not_applicable')
    before = placements.by_number(show, swap.before_layout)
    restored = placements.commit(Placement(show, layout_id, before.slots))
    swaps.mark_undone(show, swap_id)
    return restored
