import argparse
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from app.archive import boundaries, snapshots
from app.archive.closeout import handle_closeout
from app.archive.retrieval import read_closeout
from app.catalog import revisions
from app.catalog.exhibits import register_exhibit
from app.core import BusinessError, identifier, json_text, open_database
from app.display import history, receipts as presentation_receipts, reporting, trials, viewport
from app.display.presentations import present_screen
from app.display.reporting import deliver_shown_report
from app.display.trials import sign_trial
from app.layout import mark_reports, operations, placements, swaps
from app.layout.operations import handle_layout_operation
from app.layout.views import read_current_view
from app.marks import acceptance, receipts as mark_receipts
from app.marks.acceptance import accept_mark
from app.marks.delivery import deliver_mark
from app.marks.receipts import read_mark_receipt


_SCHEMA_MODULES = (
    revisions, placements, swaps, operations, history, viewport, presentation_receipts,
    reporting, acceptance, mark_receipts, mark_reports, boundaries, snapshots, trials,
)
_MAX_REQUEST_BYTES = 1_048_576
_GET_ROUTES = {
    'views': read_current_view,
    'marks': read_mark_receipt,
    'closeouts': read_closeout,
}
_POST_ROUTES = {'/exhibits', '/layouts', '/presentations', '/marks', '/closeouts', '/balance-trials'}


def initialize_database(path):
    schema = '\n'.join(module.SCHEMA for module in _SCHEMA_MODULES)
    with open_database(path) as db:
        db.executescript(f'BEGIN IMMEDIATE;\n{schema}\nCOMMIT;')


def build_request_handler(path, *, allow_delivery=None, acknowledge_mark=None, drop_response=None):
    def deliverable(kind, number):
        return allow_delivery is None or allow_delivery(kind, number)

    def post(db, route, body):
        if route == '/exhibits':
            return 200, register_exhibit(db, body)
        if route == '/layouts':
            return 200, handle_layout_operation(db, body)
        if route == '/presentations':
            receipt = present_screen(db, body)
            shown = receipt['shown']
            if deliverable('shown', shown['shown_id']):
                deliver_shown_report(db, shown['show'], shown['shown_id'])
            return 200, receipt
        if route == '/marks':
            receipt = accept_mark(db, body)
            if deliverable('mark', receipt['mark_id']):
                deliver_mark(db, receipt['mark_id'], acknowledge_mark)
            return 200, receipt
        if route == '/balance-trials':
            return 200, sign_trial(db, body)
        return handle_closeout(db, body)

    class RequestHandler(BaseHTTPRequestHandler):
        def log_message(self, format, *args):
            return

        def _send_json(self, status, payload):
            data = json_text(payload).encode('utf-8')
            self.send_response(status)
            self.send_header('Content-Type', 'application/json; charset=utf-8')
            self.send_header('Content-Length', str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def _read_json(self):
            try:
                length = int(self.headers.get('Content-Length', '0'))
            except ValueError:
                raise BusinessError(400, 'invalid_content_length') from None
            if not 0 < length <= _MAX_REQUEST_BYTES:
                raise BusinessError(400, 'invalid_content_length')
            try:
                return json.loads(self.rfile.read(length).decode('utf-8'))
            except (UnicodeError, ValueError, RecursionError):
                raise BusinessError(400, 'invalid_json') from None

        def do_POST(self):
            try:
                route = urlsplit(self.path).path
                if route not in _POST_ROUTES:
                    raise BusinessError(404, 'route_not_found')
                body = self._read_json()
                with open_database(path) as db:
                    status, result = post(db, route, body)
            except BusinessError as error:
                self._send_json(error.status, {'error': error.code})
                return
            if drop_response is not None and drop_response(route, status, result):
                self.close_connection = True
                return
            self._send_json(status, result)

        def do_GET(self):
            try:
                parts = urlsplit(self.path).path.split('/')
                if len(parts) != 3 or parts[1] not in _GET_ROUTES:
                    raise BusinessError(404, 'route_not_found')
                number = identifier(parts[2], 'id')
                with open_database(path) as db:
                    result = _GET_ROUTES[parts[1]](db, number)
            except BusinessError as error:
                self._send_json(error.status, {'error': error.code})
                return
            self._send_json(200, result)

    return RequestHandler


def main(argv=None):
    parser = argparse.ArgumentParser(description='榆桥巡展双屏展签服务')
    commands = parser.add_subparsers(dest='command', required=True)
    init = commands.add_parser('init', help='初始化持久库')
    init.add_argument('--db', type=Path, required=True)
    serve = commands.add_parser('serve', help='启动环回 HTTP 服务')
    serve.add_argument('--db', type=Path, required=True)
    serve.add_argument('--port', type=int, default=8080)
    args = parser.parse_args(argv)
    if args.command == 'serve' and not 0 <= args.port <= 65535:
        parser.error('port must be between 0 and 65535')
    initialize_database(args.db)
    if args.command == 'init':
        return 0
    with ThreadingHTTPServer(('127.0.0.1', args.port), build_request_handler(args.db)) as server:
        print(f'HTTP 127.0.0.1:{server.server_port}', flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            return 0
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
