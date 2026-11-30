from app.core import BusinessError, identifier, json_text, nonblank, require_fields, transaction
from app.display.history import ShownView, ShownViewStore
from app.display.receipts import PresentationReceipt, PresentationReceiptStore
from app.display.viewport import ViewportStore
from app.layout.mark_reports import MarkReportStore
from app.layout.placements import PlacementStore, SCREENS
from app.layout.views import compose_view


def present_screen(db, body):
    require_fields(body, 'show', 'request_id', 'screen', 'layout_id')
    show = identifier(body['show'], 'show')
    request_id = identifier(body['request_id'], 'request_id')
    screen = body['screen']
    if screen not in SCREENS:
        raise BusinessError(400, 'invalid_screen')
    layout_id = nonblank(body['layout_id'], 'layout_id')
    request = json_text(body)
    with transaction(db, write=True):
        receipts = PresentationReceiptStore(db)
        existing = receipts.find(request_id)
        if existing is not None:
            if existing.request != request:
                raise BusinessError(409, 'presentation_conflict')
            return existing.payload()

        placement = PlacementStore(db).by_number(show, layout_id)
        if placement is None:
            raise BusinessError(404, 'layout_not_found')
        reports = MarkReportStore(db).for_show(show)
        view = compose_view(db, placement, reports)
        panel = view['screens'][SCREENS.index(screen)]
        viewport = ViewportStore(db)
        previous = viewport.current_shown_view(show, screen)
        shown = ShownView(
            shown_id=f'shown-{request_id}', show=show, layout_id=layout_id,
            previous_shown_id=previous.shown_id if previous else None, **panel,
        )
        ShownViewStore(db).append(shown)
        viewport.set_shown_view(shown)
        receipt = PresentationReceipt(request_id, request, shown)
        receipts.record(receipt)
        return receipt.payload()
