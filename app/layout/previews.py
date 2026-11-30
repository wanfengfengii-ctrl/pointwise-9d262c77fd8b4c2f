from app.catalog.cards import build_card_payload
from app.catalog.eligibility import require_display_revision
from app.catalog.revisions import RevisionStore
from app.layout.placements import SCREENS, validate_slots


def preview_placement(db, show, op_id, candidate):
    slots = validate_slots(candidate)
    store = RevisionStore(db)
    screens = []
    for screen in SCREENS:
        card = require_display_revision(store, *slots[screen])
        screens.append({'screen': screen, **build_card_payload(card)})
    return {'show': show, 'op_id': op_id, 'action': 'preview', 'screens': screens}
