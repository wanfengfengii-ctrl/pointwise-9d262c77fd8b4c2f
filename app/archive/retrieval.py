from app.archive.boundaries import CloseoutBoundaryStore
from app.archive.snapshots import SnapshotStore
from app.core import BusinessError, transaction


def read_closeout(db, closeout_id):
    with transaction(db):
        sealed = SnapshotStore(db).get(closeout_id)
        if sealed is not None:
            return sealed.data
        if CloseoutBoundaryStore(db).get(closeout_id) is not None:
            raise BusinessError(404, 'closeout_pending')
        raise BusinessError(404, 'closeout_not_found')
