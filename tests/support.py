import json
import tempfile
import threading
import unittest
from contextlib import ExitStack
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from pathlib import Path

from app.__main__ import build_request_handler, initialize_database


_EXAMPLE = Path(__file__).resolve().parents[1] / 'examples' / 'exhibition.json'


def load_sample():
    return json.loads(_EXAMPLE.read_text(encoding='utf-8'))


class TransportControls:
    def __init__(self):
        self.paused = set()
        self.lost_acknowledgements = set()
        self.lost_responses = set()
        self.mark_acknowledgements = []
        self.lock = threading.Lock()

    def allow(self, kind, number):
        with self.lock:
            return (kind, number) not in self.paused

    def pause(self, kind, number):
        with self.lock:
            self.paused.add((kind, number))

    def release(self, kind, number):
        with self.lock:
            self.paused.remove((kind, number))

    def acknowledge(self, mark_id):
        with self.lock:
            self.mark_acknowledgements.append(mark_id)
            if mark_id not in self.lost_acknowledgements:
                return True
            self.lost_acknowledgements.remove(mark_id)
            return False

    def drop(self, route, status, result):
        number = result.get('mark_id')
        with self.lock:
            if status == 200 and (route, number) in self.lost_responses:
                self.lost_responses.remove((route, number))
                return True
        return False


class LiveDesk:
    def __init__(self, path, controls=None):
        self.path = path
        self.controls = controls if controls is not None else TransportControls()

    def __enter__(self):
        initialize_database(self.path)
        handler = build_request_handler(
            self.path,
            allow_delivery=self.controls.allow,
            acknowledge_mark=self.controls.acknowledge,
            drop_response=self.controls.drop,
        )
        self.server = ThreadingHTTPServer(('127.0.0.1', 0), handler)
        self.thread = threading.Thread(target=self.server.serve_forever, kwargs={'poll_interval': 0.01})
        self.thread.start()
        return self

    def __exit__(self, *exc_info):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()

    def request(self, method, path, body=None):
        connection = HTTPConnection('127.0.0.1', self.server.server_port, timeout=5)
        try:
            if body is None:
                connection.request(method, path)
            else:
                data = json.dumps(body, ensure_ascii=False).encode('utf-8')
                connection.request(method, path, data, {'Content-Type': 'application/json'})
            response = connection.getresponse()
            return response.status, json.loads(response.read())
        finally:
            connection.close()


def mark_body(mark_id, shown, kind, content, *, show=None):
    return {
        'show': shown['show'] if show is None else show,
        'mark_id': mark_id,
        'shown_id': shown['shown_id'],
        'kind': kind,
        'content': content,
    }


def marks_by_screen(view):
    return {screen['screen']: [mark['mark_id'] for mark in screen['marks']]
            for screen in view['screens']}


def emit_scenario(case_id, *, input, expected, actual, downstream_expected, downstream_actual,
                  code_paths, oracle):
    record = {
        'case_id': case_id,
        'input': input,
        'expected': expected,
        'actual': actual,
        'downstream_expected': downstream_expected,
        'downstream_actual': downstream_actual,
        'code_paths': code_paths,
        'oracle': oracle,
    }
    print('POINTWISE_SCENARIO ' + json.dumps(record, ensure_ascii=False, sort_keys=True), flush=True)


class DeskCase(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.db = Path(temporary.name) / 'exhibition.sqlite3'
        self.controls = TransportControls()
        self.servers = ExitStack()
        self.addCleanup(self.servers.close)
        self.restart()
        self.sample = load_sample()

    def restart(self):
        self.servers.close()
        self.desk = self.servers.enter_context(LiveDesk(self.db, self.controls))

    def post(self, route, body, status=200):
        actual, result = self.desk.request('POST', route, body)
        self.assertEqual(actual, status, result)
        return result

    def get(self, route, status=200):
        actual, result = self.desk.request('GET', route)
        self.assertEqual(actual, status, result)
        return result

    def layout(self, op_id, action, *, show='S', status=200, **extra):
        return self.post('/layouts', {'show': show, 'op_id': op_id, 'action': action, **extra}, status)

    def open_show(self, show='S'):
        for revision in self.sample['exhibits']:
            self.assertEqual(self.post('/exhibits', revision), revision)
        return self.layout('opening', 'arrange', show=show, slots=self.sample['slots'])

    def present(self, request_id, placement, screen, *, status=200):
        data = {'show': placement['show'], 'request_id': request_id, 'screen': screen,
                'layout_id': placement['layout_id']}
        return self.post('/presentations', data, status)

    def closeout(self, closeout_id='close', *, show='S', status=200):
        return self.post('/closeouts', {'show': show, 'closeout_id': closeout_id}, status)
