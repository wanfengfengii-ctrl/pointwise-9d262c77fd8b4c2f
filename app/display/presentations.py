from app.core import BusinessError, identifier, json_text, nonblank, require_fields, transaction
from app.display.history import ShownView, ShownViewStore
from app.display.levels import DEFAULT_LEVEL
from app.display.receipts import PresentationReceipt, PresentationReceiptStore
from app.display import trials
from app.display.viewport import ViewportStore
from app.layout.mark_reports import MarkReportStore
from app.layout.placements import PlacementStore, SCREENS
from app.layout.views import compose_view


_REQUIRED = {'show', 'request_id', 'screen', 'layout_id'}
_OPTIONAL = {'level', 'trial_id'}


def _optional_fields(body):
    if not isinstance(body, dict) or not _REQUIRED <= body.keys() \
            or body.keys() - _REQUIRED - _OPTIONAL:
        raise BusinessError(400, 'invalid_fields')
    level = body.get('level')
    trial_id = body.get('trial_id')
    if level is not None and (isinstance(level, bool) or not isinstance(level, int) or level not in (1, 2, 3)):
        raise BusinessError(400, 'invalid_level')
    if trial_id is not None:
        trial_id = identifier(trial_id, 'trial_id')
    if level is None and trial_id is not None:
        raise BusinessError(409, 'trial_ticket_invalid')
    return level, trial_id


def present_screen(db, body):
    level, trial_id = _optional_fields(body)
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

        ticket_store = None
        if trial_id is not None:
            ticket_store = trials.redeem_trial_ticket(db, show, screen, level, trial_id)
        elif trials.active_trial(db, show) is not None:
            trials.check_ordinary_level(db, show, screen,
                                        DEFAULT_LEVEL if level is None else level)

        reports = MarkReportStore(db).for_show(show)
        view = compose_view(db, placement, reports)
        panel = view['screens'][SCREENS.index(screen)]
        viewport = ViewportStore(db)
        previous = viewport.current_shown_view(show, screen)
        shown = ShownView(
            shown_id=f'shown-{request_id}', show=show, layout_id=layout_id,
            previous_shown_id=previous.shown_id if previous else None, **panel,
            level=level, trial_id=trial_id,
        )
        ShownViewStore(db).append(shown)
        viewport.set_shown_view(shown)
        if ticket_store is not None:
            ticket_store.redeem(trial_id, screen, level, shown.shown_id)
        receipt = PresentationReceipt(request_id, request, shown)
        receipts.record(receipt)
        return receipt.payload()
