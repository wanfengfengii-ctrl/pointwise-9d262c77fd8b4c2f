from app.catalog.cards import build_card_payload, validate_card_text
from app.catalog.revisions import ExhibitRevision, RevisionStore
from app.core import identifier, require_fields, transaction


def register_exhibit(db, body):
    require_fields(body, 'exhibit', 'revision', 'text')
    revision = ExhibitRevision(
        identifier(body['exhibit'], 'exhibit'),
        identifier(body['revision'], 'revision'),
        validate_card_text(body['text']),
    )
    with transaction(db, write=True):
        fixed = RevisionStore(db).insert_or_read(revision)
    return build_card_payload(fixed)
