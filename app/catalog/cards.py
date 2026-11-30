from app.core import nonblank


def validate_card_text(value):
    return nonblank(value, 'text')


def build_card_payload(revision):
    return {
        'exhibit': revision.exhibit,
        'revision': revision.revision,
        'text': revision.text,
    }
