import json
import re
import sqlite3
from contextlib import contextmanager


class BusinessError(Exception):
    def __init__(self, status, code):
        super().__init__(code)
        self.status = status
        self.code = code


def json_text(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'))


def require_fields(value, *names):
    if not isinstance(value, dict) or value.keys() != set(names):
        raise BusinessError(400, 'invalid_fields')


def identifier(value, field):
    if not isinstance(value, str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,63}', value):
        raise BusinessError(400, f'invalid_{field}')
    return value


def nonblank(value, field):
    if not isinstance(value, str) or not value.strip():
        raise BusinessError(400, f'invalid_{field}')
    return value


@contextmanager
def open_database(path):
    db = sqlite3.connect(path, timeout=5, isolation_level=None)
    try:
        db.row_factory = sqlite3.Row
        db.execute('PRAGMA foreign_keys = ON')
        yield db
    finally:
        db.close()


@contextmanager
def transaction(db, *, write=False):
    db.execute('BEGIN IMMEDIATE' if write else 'BEGIN')
    try:
        yield
        db.commit()
    except BaseException:
        db.rollback()
        raise
