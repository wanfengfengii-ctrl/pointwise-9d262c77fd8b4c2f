import argparse
import json
from http.client import RemoteDisconnected
from http.server import ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory

from app.__main__ import build_request_handler, initialize_database
from tests.support import LiveDesk, TransportControls, load_sample


SCREENS = ("left", "right")


def serve(db, host, port):
    initialize_database(db)
    handler = build_request_handler(db)

    class ReadyHandler(handler):
        def do_GET(self):
            if self.path == "/ready":
                self._send_json(200, {"status": "ready"})
            else:
                super().do_GET()

    with ThreadingHTTPServer((host, port), ReadyHandler) as server:
        print(f"HTTP {host}:{server.server_port}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            return


class ResponseGap(TransportControls):
    def __init__(self):
        super().__init__()
        self.armed_for = None
        self.pending_shown = None
        self.saved_response = None

    def allow(self, kind, number):
        if kind == "shown" and self.armed_for is not None and self.pending_shown is None:
            self.pause(kind, number)
            self.pending_shown = number
        return super().allow(kind, number)

    def drop(self, route, status, result):
        if route == "/presentations" and status == 200 and self.armed_for is not None:
            if result.get("request_id") == self.armed_for:
                self.armed_for = None
                self.saved_response = result
                return True
        return super().drop(route, status, result)


def post(desk, route, body, status=200):
    code, result = desk.request("POST", route, body)
    assert code == status, (route, body, status, code, result)
    return result


def present_body(layout, screen, name, **fields):
    show = layout["show"]
    return dict(show=show, request_id=f"{show}-{name}", screen=screen,
                layout_id=layout["layout_id"], **fields)


def opening(desk, show, right_level=None):
    sample = load_sample()
    for revision in sample["exhibits"]:
        post(desk, "/exhibits", revision)
    layout = post(desk, "/layouts", dict(show=show, op_id="open", action="arrange", slots=sample["slots"]))
    left = post(desk, "/presentations", present_body(layout, "left", "first-left"))["shown"]
    fields = {} if right_level is None else {"level": right_level}
    right = post(desk, "/presentations", present_body(layout, "right", "first-right", **fields))["shown"]
    return layout, left, right


def sign_body(layout, left, right, name="pair"):
    show = layout["show"]
    return dict(show=show, trial_id=f"{show}-{name}", candidates=dict(left=left, right=right))


def closeout(desk, layout, status=200):
    show = layout["show"]
    return post(desk, "/closeouts", dict(show=show, closeout_id=f"close-{show}"), status)


def run_gap(db, trial):
    controls = ResponseGap()
    with LiveDesk(db, controls) as desk:
        layout, left, right = opening(desk, "gap")
        expected = [left, right]
        fields = {}
        if trial:
            order = sign_body(layout, [2, 3], [2])
            ticket = post(desk, "/balance-trials", order)
            ordinary = present_body(layout, "left", "ordinary-left", level=3)
            left = post(desk, "/presentations", ordinary)["shown"]
            assert left["level"] == 3
            expected.append(left)
            fields = dict(level=2, trial_id=order["trial_id"])
        held = present_body(layout, "left", "held", **fields)
        controls.armed_for = held["request_id"]
        try:
            desk.request("POST", "/presentations", held)
        except RemoteDisconnected:
            pass
        else:
            raise AssertionError("the exercise response was not dropped")
        original = controls.saved_response
        assert original is not None and original["shown"]["shown_id"] == controls.pending_shown
        assert original["shown"]["previous_shown_id"] == left["shown_id"]
        expected.append(original["shown"])

    with LiveDesk(db, controls) as desk:
        if trial:
            assert original["shown"]["level"] == 2 and original["shown"]["trial_id"] == order["trial_id"]
            assert post(desk, "/balance-trials", order) == ticket
            again = present_body(layout, "left", "again", **fields)
            post(desk, "/presentations", again, 409)
            ordinary = present_body(layout, "right", "ordinary-right", level=1)
            expected.append(post(desk, "/presentations", ordinary)["shown"])
            assert expected[-1]["level"] == 1
            take = present_body(layout, "right", "take-right", **fields)
            expected.append(post(desk, "/presentations", take)["shown"])
            assert expected[-1]["level"] == 2 and expected[-1]["trial_id"] == order["trial_id"]
            post(desk, "/presentations", dict(held, level=3), 409)
        pending = closeout(desk, layout, 202)
        assert pending["missing_shown"] == [controls.pending_shown], pending
        controls.release("shown", controls.pending_shown)
        assert post(desk, "/presentations", held) == original
        sealed = closeout(desk, layout)
        assert sealed["shown"] == expected, sealed

    with LiveDesk(db) as desk:
        assert desk.request("GET", "/closeouts/close-gap") == (200, sealed)
    return {"pending": pending, "restored": original, "sealed_shown": sealed["shown"]}


def run_orders(db):
    reports = []
    with LiveDesk(db) as desk:
        layout, _, _ = opening(desk, "guard")
        post(desk, "/balance-trials", sign_body(layout, [3], [1], "impossible"), 409)
        order = sign_body(layout, [2], [1, 2])
        post(desk, "/balance-trials", order)
        post(desk, "/balance-trials", sign_body(layout, [2], [2]), 409)
        first = present_body(layout, "left", "take-left", level=2, trial_id=order["trial_id"])
        second = present_body(layout, "right", "take-right", level=1, trial_id=order["trial_id"])
        left = post(desk, "/presentations", first)["shown"]
        unsafe = present_body(layout, "left", "unsafe", level=3)
        rejected = post(desk, "/presentations", unsafe, 409)
        right = post(desk, "/presentations", second)["shown"]
        assert right["level"] == 1
        after = present_body(layout, "left", "after", level=3)
        following = post(desk, "/presentations", after)["shown"]
        assert following["previous_shown_id"] == left["shown_id"]
        reports.append(dict(rejected=rejected, used=right, next_shown=following))

        layout, _, _ = opening(desk, "one-order-only", right_level=3)
        post(desk, "/balance-trials", sign_body(layout, [1], [2]), 409)

        for first_screen, second_screen in (SCREENS, SCREENS[::-1]):
            layout, _, _ = opening(desk, f"first-{first_screen}")
            order = sign_body(layout, [1, 2, 3], [1, 2, 3])
            issued = post(desk, "/balance-trials", order)
            assert isinstance(issued["policy"], str) and issued["policy"].strip()
            chosen = {screen: set(issued["tickets"][screen]) for screen in SCREENS}
            for screen in SCREENS:
                assert chosen[screen] and chosen[screen] <= set(order["candidates"][screen])
            for a in chosen["left"] | {2}:
                for b in chosen["right"] | {2}:
                    assert abs(a - b) <= 1, issued
            for screen, other in (SCREENS, SCREENS[::-1]):
                for level in set(order["candidates"][screen]) - chosen[screen]:
                    assert any(abs(level - peer) > 1 for peer in chosen[other] | {2}), issued
            receipts = []
            for screen in (first_screen, second_screen):
                level = max(chosen[screen]) if screen == first_screen else min(chosen[screen])
                body = present_body(layout, screen, f"take-{screen}", level=level, trial_id=order["trial_id"])
                shown = post(desk, "/presentations", body)["shown"]
                assert shown["level"] == level and shown["trial_id"] == order["trial_id"]
                receipts.append(shown)
            reports.append(dict(issued=issued, shown=receipts))
    return reports


def main():
    parser = argparse.ArgumentParser(description="榆桥巡展出画演练")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("legacy")
    commands.add_parser("trial")
    start = commands.add_parser("serve")
    start.add_argument("--db", required=True, type=Path)
    start.add_argument("--host", required=True, choices=("127.0.0.1",))
    start.add_argument("--port", required=True, type=int)
    args = parser.parse_args()
    if args.command == "serve":
        if not 0 <= args.port <= 65535:
            parser.error("port must be between 0 and 65535")
        serve(args.db, args.host, args.port)
        return
    with TemporaryDirectory() as tmp:
        directory = Path(tmp)
        result = {"gap": run_gap(directory / "gap.sqlite3", args.command == "trial")}
        if args.command == "trial":
            result["orders"] = run_orders(directory / "orders.sqlite3")
        print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
