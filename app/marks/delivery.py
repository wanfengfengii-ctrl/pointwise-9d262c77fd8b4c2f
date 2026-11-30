from app.core import BusinessError, transaction
from app.layout.mark_reports import MarkReport, MarkReportStore
from app.marks.acceptance import AcceptedMarkStore


def build_mark_report(mark):
    return MarkReport(mark.mark_id, mark.show, mark.shown_id, mark.kind, mark.target, mark.content)


def deliver_mark(db, mark_id, acknowledge=None):
    marks = AcceptedMarkStore(db)
    mark = marks.get(mark_id)
    if mark is None:
        raise BusinessError(404, 'mark_not_found')
    if mark.delivered:
        return True

    with transaction(db, write=True):
        MarkReportStore(db).receive(build_mark_report(mark))

    if acknowledge is not None and not acknowledge(mark_id):
        return False
    with transaction(db, write=True):
        marks.mark_delivered(mark_id)
    return True
