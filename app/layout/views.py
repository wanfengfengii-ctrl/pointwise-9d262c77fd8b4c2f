from app.catalog.cards import build_card_payload
from app.catalog.eligibility import require_display_revision
from app.catalog.revisions import RevisionStore
from app.core import BusinessError, transaction
from app.layout.mark_reports import MarkReportStore
from app.layout.placements import PlacementStore, SCREENS


def compose_view(db, placement, reports):
    revisions = RevisionStore(db)
    marks_by_target = {}
    for report in sorted(reports, key=lambda item: item.mark_id):
        key = (report.kind, report.target)
        marks_by_target.setdefault(key, []).append(report)

    screens = []
    for screen in SCREENS:
        exhibit, revision = placement.slots[screen]
        card = require_display_revision(revisions, exhibit, revision)
        marks = marks_by_target.get(('exhibit', exhibit), []) + marks_by_target.get(('screen', screen), [])
        screens.append({
            'screen': screen,
            **build_card_payload(card),
            'marks': [mark.payload() for mark in sorted(marks, key=lambda item: item.mark_id)],
        })
    return {'show': placement.show, 'layout_id': placement.layout_id, 'screens': screens}


def read_current_view(db, show):
    with transaction(db):
        placement = PlacementStore(db).current(show)
        if placement is None:
            raise BusinessError(404, 'show_not_found')
        reports = MarkReportStore(db).for_show(show)
        return compose_view(db, placement, reports)
