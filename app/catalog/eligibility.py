from app.core import BusinessError


def require_display_revision(store, exhibit, revision):
    record = store.get(exhibit, revision)
    if record is None:
        raise BusinessError(422, 'revision_not_found')
    return record
