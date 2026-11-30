from dataclasses import dataclass

from app.core import BusinessError, identifier, json_text, nonblank, require_fields


@dataclass(frozen=True)
class MarkRequest:
    show: str
    mark_id: str
    shown_id: str
    kind: str
    content: str


def parse_mark_request(body):
    require_fields(body, 'show', 'mark_id', 'shown_id', 'kind', 'content')
    kind = body['kind']
    if kind not in ('exhibit', 'screen'):
        raise BusinessError(400, 'invalid_kind')
    return MarkRequest(
        identifier(body['show'], 'show'),
        identifier(body['mark_id'], 'mark_id'),
        nonblank(body['shown_id'], 'shown_id'),
        kind,
        nonblank(body['content'], 'content'),
    )


def mark_request_fingerprint(request):
    return json_text([request.show, request.shown_id, request.kind, request.content])
