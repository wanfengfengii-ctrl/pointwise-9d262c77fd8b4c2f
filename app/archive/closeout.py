from app.archive.boundaries import CloseoutBoundaryStore, capture_closeout_boundary
from app.archive.reconciliation import reconcile_closeout
from app.archive.snapshots import SnapshotStore, build_snapshot
from app.core import BusinessError, identifier, require_fields, transaction


def handle_closeout(db, body):
    require_fields(body, 'show', 'closeout_id')
    show = identifier(body['show'], 'show')
    closeout_id = identifier(body['closeout_id'], 'closeout_id')
    with transaction(db, write=True):
        boundary = CloseoutBoundaryStore(db).get(closeout_id)
        if boundary is None:
            boundary = capture_closeout_boundary(db, show, closeout_id)
        elif boundary.show != show:
            raise BusinessError(409, 'closeout_conflict')

        snapshots = SnapshotStore(db)
        existing = snapshots.get(closeout_id)
        if existing is not None:
            return 200, existing.data

        reconciliation = reconcile_closeout(db, boundary)
        if not reconciliation.complete:
            return 202, {
                'show': show,
                'closeout_id': closeout_id,
                'status': 'pending',
                'missing_shown': sorted(reconciliation.missing_shown),
                'missing_marks': sorted(reconciliation.missing_marks),
            }

        snapshot = build_snapshot(db, boundary)
        snapshots.seal(snapshot)
        return 200, snapshot.data
