from dataclasses import dataclass

from app.core import BusinessError


SCHEMA = '''
CREATE TABLE IF NOT EXISTS exhibit_revisions (
    exhibit TEXT NOT NULL,
    revision TEXT NOT NULL,
    text TEXT NOT NULL,
    PRIMARY KEY (exhibit, revision)
);
'''


@dataclass(frozen=True)
class ExhibitRevision:
    exhibit: str
    revision: str
    text: str


class RevisionStore:
    def __init__(self, db):
        self.db = db

    def insert_or_read(self, revision):
        self.db.execute(
            'INSERT INTO exhibit_revisions VALUES (?, ?, ?) '
            'ON CONFLICT(exhibit, revision) DO NOTHING',
            (revision.exhibit, revision.revision, revision.text),
        )
        fixed = self.get(revision.exhibit, revision.revision)
        if fixed != revision:
            raise BusinessError(409, 'revision_conflict')
        return fixed

    def get(self, exhibit, revision):
        row = self.db.execute(
            'SELECT exhibit, revision, text FROM exhibit_revisions '
            'WHERE exhibit = ? AND revision = ?',
            (exhibit, revision),
        ).fetchone()
        return ExhibitRevision(**row) if row else None
