from dataclasses import dataclass

from app.display.reporting import ShownReportStore
from app.layout.mark_reports import MarkReportStore


@dataclass(frozen=True)
class ReconciliationResult:
    missing_shown: frozenset[str]
    missing_marks: frozenset[str]

    @property
    def complete(self):
        return not (self.missing_shown or self.missing_marks)


def reconcile_closeout(db, boundary):
    received_views = ShownReportStore(db).received_numbers(boundary.show)
    received_marks = MarkReportStore(db).received_numbers(boundary.show)
    return ReconciliationResult(
        frozenset(boundary.shown_ids).difference(received_views),
        frozenset(boundary.mark_ids).difference(received_marks),
    )
