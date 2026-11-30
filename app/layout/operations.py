import json

from app.catalog.eligibility import require_display_revision
from app.catalog.revisions import RevisionStore
from app.core import BusinessError, identifier, json_text, require_fields, transaction
from app.layout.placements import Placement, PlacementStore, validate_slots
from app.layout.previews import preview_placement
from app.layout.swaps import SwapStore, apply_swap, undo_swap


SCHEMA = '''
CREATE TABLE IF NOT EXISTS layout_operations (
    show TEXT NOT NULL,
    op_id TEXT NOT NULL,
    request TEXT NOT NULL,
    response TEXT NOT NULL,
    PRIMARY KEY (show, op_id)
);
'''

_ACTION_FIELDS = {
    'arrange': ('slots',),
    'preview': ('slots',),
    'swap': (),
    'undo': ('swap_id',),
}


def _replay(db, show, op_id, request):
    row = db.execute(
        'SELECT request, response FROM layout_operations WHERE show = ? AND op_id = ?',
        (show, op_id),
    ).fetchone()
    if row is None:
        return None
    if row['request'] != request:
        raise BusinessError(409, 'layout_operation_conflict')
    return json.loads(row['response'])


def _arrange(db, placements, show, layout_id, candidate):
    slots = validate_slots(candidate)
    revisions = RevisionStore(db)
    for key in slots.values():
        require_display_revision(revisions, *key)
    return placements.commit(Placement(show, layout_id, slots))


def handle_layout_operation(db, body):
    action = body.get('action') if isinstance(body, dict) else None
    if not isinstance(action, str) or action not in _ACTION_FIELDS:
        raise BusinessError(400, 'invalid_action')
    require_fields(body, 'show', 'op_id', 'action', *_ACTION_FIELDS[action])
    show = identifier(body['show'], 'show')
    op_id = identifier(body['op_id'], 'op_id')
    if action == 'preview':
        with transaction(db):
            return preview_placement(db, show, op_id, body['slots'])

    # Formal numbers use a prefix containing a character excluded from operation numbers.
    layout_id = f'L.{op_id}'
    request = json_text(body)
    with transaction(db, write=True):
        saved = _replay(db, show, op_id, request)
        if saved is not None:
            return saved
        placements = PlacementStore(db)
        swaps = SwapStore(db)
        response = {'show': show, 'op_id': op_id, 'action': action}
        if action == 'arrange':
            placement = _arrange(db, placements, show, layout_id, body['slots'])
        elif action == 'swap':
            placement = apply_swap(placements, swaps, show, op_id, layout_id)
            response['swap_id'] = op_id
        else:
            swap_id = identifier(body['swap_id'], 'swap_id')
            placement = undo_swap(placements, swaps, show, swap_id, layout_id)
            response['swap_id'] = swap_id
        response.update(layout_id=placement.layout_id, slots=placement.public_slots())
        db.execute(
            'INSERT INTO layout_operations VALUES (?, ?, ?, ?)',
            (show, op_id, request, json_text(response)),
        )
        return response
