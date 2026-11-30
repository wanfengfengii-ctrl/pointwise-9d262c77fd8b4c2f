"""Signing brightness-trial tickets and enforcing the paired level guarantee.

A trial group is signed from the two screens' latest actual shows.  Signing
keeps, per screen, only submitted candidate levels that preserve the
service-wide guarantee:

* before either ticket is used, an ordinary show on either screen (level 2 when
  omitted) must be compatible with the other screen's current level and with
  every level the peer may still redeem;
* after one screen takes its ticket, the other screen may still take any level
  of its original ticket, so the signed sets must stay mutually compatible;
* either screen may take any of its signed levels first.

The signed sets are the largest feasible pair, so putting any dropped level
back breaks the guarantee.  If no non-empty pair is feasible nothing is signed.
"""

import json
from dataclasses import dataclass
from itertools import combinations

from app.core import BusinessError, identifier, json_text, require_fields, transaction
from app.display.levels import DEFAULT_LEVEL, LEVELS, POLICY, shown_level
from app.display.viewport import ViewportStore
from app.layout.placements import PlacementStore, SCREENS


SCHEMA = '''
CREATE TABLE IF NOT EXISTS balance_trial_orders (
    trial_id TEXT PRIMARY KEY NOT NULL,
    show TEXT NOT NULL,
    request TEXT NOT NULL,
    response TEXT NOT NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS balance_trial_orders_show ON balance_trial_orders (show);
CREATE TABLE IF NOT EXISTS balance_trial_tickets (
    trial_id TEXT NOT NULL REFERENCES balance_trial_orders (trial_id),
    screen TEXT NOT NULL CHECK (screen IN ('left', 'right')),
    level INTEGER NOT NULL CHECK (level IN (1, 2, 3)),
    redeemed_shown_id TEXT REFERENCES shown_views (shown_id),
    PRIMARY KEY (trial_id, screen, level)
);
'''


@dataclass(frozen=True)
class TrialOrder:
    trial_id: str
    show: str
    request: str
    response: dict


@dataclass(frozen=True)
class TrialTicket:
    trial_id: str
    screen: str
    level: int
    redeemed_shown_id: str | None


class TrialOrderStore:
    def __init__(self, db):
        self.db = db

    def get(self, trial_id):
        row = self.db.execute(
            'SELECT trial_id, show, request, response FROM balance_trial_orders '
            'WHERE trial_id = ?',
            (trial_id,),
        ).fetchone()
        if row is None:
            return None
        return TrialOrder(row['trial_id'], row['show'], row['request'], json.loads(row['response']))

    def for_show(self, show):
        row = self.db.execute(
            'SELECT trial_id, show, request, response FROM balance_trial_orders WHERE show = ?',
            (show,),
        ).fetchone()
        if row is None:
            return None
        return TrialOrder(row['trial_id'], row['show'], row['request'], json.loads(row['response']))

    def insert(self, order, tickets):
        self.db.execute(
            'INSERT INTO balance_trial_orders VALUES (?, ?, ?, ?)',
            (order.trial_id, order.show, order.request, json_text(order.response)),
        )
        self.db.executemany(
            'INSERT INTO balance_trial_tickets (trial_id, screen, level) VALUES (?, ?, ?)',
            [(order.trial_id, screen, level)
             for screen in SCREENS for level in tickets[screen]],
        )


class TrialTicketStore:
    def __init__(self, db):
        self.db = db

    def rows(self, trial_id, screen):
        return self.db.execute(
            'SELECT level, redeemed_shown_id FROM balance_trial_tickets '
            'WHERE trial_id = ? AND screen = ? ORDER BY level',
            (trial_id, screen),
        ).fetchall()

    def remaining(self, trial_id, screen):
        rows = self.rows(trial_id, screen)
        if any(row['redeemed_shown_id'] is not None for row in rows):
            return set()
        return {row['level'] for row in rows}

    def redeem(self, trial_id, screen, level, shown_id):
        rows = self.rows(trial_id, screen)
        if any(row['redeemed_shown_id'] is not None for row in rows):
            return False
        if level not in {row['level'] for row in rows}:
            return False
        cursor = self.db.execute(
            'UPDATE balance_trial_tickets SET redeemed_shown_id = ? '
            'WHERE trial_id = ? AND screen = ? AND level = ? AND redeemed_shown_id IS NULL',
            (shown_id, trial_id, screen, level),
        )
        return cursor.rowcount == 1


def _screen_candidates(value, screen):
    if not isinstance(value, list):
        raise BusinessError(400, f'invalid_candidates_{screen}')
    chosen = []
    for level in value:
        if isinstance(level, bool) or not isinstance(level, int) or level not in LEVELS:
            raise BusinessError(400, f'invalid_candidates_{screen}')
        if level not in chosen:
            chosen.append(level)
    return chosen


def parse_candidates(value):
    require_fields(value, *SCREENS)
    return {screen: _screen_candidates(value[screen], screen) for screen in SCREENS}


def _subsets(levels):
    for size in range(1, len(levels) + 1):
        for combination in combinations(levels, size):
            yield set(combination)


def _compatible(left, right):
    return abs(left - right) <= 1


def _feasible(left_levels, right_levels, left_start, right_start):
    """The two guarantee clauses for a signed pair."""
    if not left_levels or not right_levels:
        return False
    # Ordinary shows (level 2) must be admissible from the starting levels.
    if not _compatible(DEFAULT_LEVEL, left_start) or not _compatible(DEFAULT_LEVEL, right_start):
        return False
    for level in left_levels:
        if not _compatible(level, DEFAULT_LEVEL) or not _compatible(level, right_start):
            return False
    for level in right_levels:
        if not _compatible(level, DEFAULT_LEVEL) or not _compatible(level, left_start):
            return False
    # A redeemed level on one screen must suit every level the peer may still
    # take from its original ticket.
    for left in left_levels:
        for right in right_levels:
            if not _compatible(left, right):
                return False
    return True


def _best(left_candidates, right_candidates, left_start, right_start):
    best = None
    best_key = None
    for left_set in _subsets(left_candidates):
        for right_set in _subsets(right_candidates):
            if not _feasible(left_set, right_set, left_start, right_start):
                continue
            # Prefer the most levels overall; on a tie widen the left ticket
            # first, then the right, so the published rule stays deterministic.
            key = (-(len(left_set) + len(right_set)), -len(left_set),
                   tuple(sorted(right_set)), tuple(sorted(left_set)))
            if best_key is None or key < best_key:
                best_key = key
                best = (left_set, right_set)
    return best


def _ordered(candidates, chosen):
    return [level for level in candidates if level in chosen]


def sign_trial(db, body):
    require_fields(body, 'show', 'trial_id', 'candidates')
    show = identifier(body['show'], 'show')
    trial_id = identifier(body['trial_id'], 'trial_id')
    candidates = parse_candidates(body['candidates'])
    request = json_text(body)
    with transaction(db, write=True):
        orders = TrialOrderStore(db)
        existing = orders.get(trial_id)
        if existing is not None:
            if existing.show != show or existing.request != request:
                raise BusinessError(409, 'trial_conflict')
            return existing.response
        if orders.for_show(show) is not None:
            raise BusinessError(409, 'trial_already_signed')
        if PlacementStore(db).current(show) is None:
            raise BusinessError(404, 'show_not_found')

        viewport = ViewportStore(db)
        starts = {}
        for screen in SCREENS:
            shown = viewport.current_shown_view(show, screen)
            if shown is None:
                raise BusinessError(409, 'trial_evidence_required')
            starts[screen] = shown_level(shown)

        best = _best(candidates['left'], candidates['right'], starts['left'], starts['right'])
        if best is None:
            raise BusinessError(409, 'no_trial_combination')
        left_set, right_set = best
        tickets = {
            'left': _ordered(candidates['left'], left_set),
            'right': _ordered(candidates['right'], right_set),
        }
        response = {
            'show': show,
            'trial_id': trial_id,
            'policy': POLICY,
            'tickets': tickets,
        }
        orders.insert(TrialOrder(trial_id, show, request, response), tickets)
        return response


def active_trial(db, show):
    """Return (trial_id, remaining_by_screen) while a trial is still running."""
    order = TrialOrderStore(db).for_show(show)
    if order is None:
        return None
    tickets = TrialTicketStore(db)
    remaining = {screen: tickets.remaining(order.trial_id, screen) for screen in SCREENS}
    if not remaining['left'] and not remaining['right']:
        return None
    return order.trial_id, remaining


def check_ordinary_level(db, show, screen, level):
    """Require an ordinary show to suit the peer's current and redeemable levels.

    The peer contributes a constraint only while its screen still holds its
    ticket; once that screen has taken its one show its ticket leaves the trial
    and no longer limits ordinary shows.  Ordinary shows never consume a ticket.
    """
    active = active_trial(db, show)
    if active is None:
        return
    _, remaining = active
    peer = 'right' if screen == 'left' else 'left'
    peer_levels = remaining[peer]
    if not peer_levels:
        return
    current = ViewportStore(db).current_shown_view(show, peer)
    if not _compatible(level, shown_level(current)):
        raise BusinessError(409, 'ordinary_level_conflict')
    if any(not _compatible(level, other) for other in peer_levels):
        raise BusinessError(409, 'ordinary_level_conflict')


def redeem_trial_ticket(db, show, screen, level, trial_id):
    """Validate a held presentation and return the store to redeem it on commit.

    The screen's whole ticket leaves the redeemable range once it takes a show,
    so redemption is recorded against the actual picture after it is appended.
    """
    order = TrialOrderStore(db).get(trial_id)
    if order is None or order.show != show:
        raise BusinessError(409, 'trial_ticket_invalid')
    tickets = TrialTicketStore(db)
    if level not in tickets.remaining(trial_id, screen):
        raise BusinessError(409, 'trial_ticket_invalid')
    return tickets
