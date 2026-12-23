import importlib.util
import sqlite3
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from zcatalyst_sdk.exceptions import CatalystAPIError

sys.dont_write_bytecode = True  # keep __pycache__ out of the folders that get deployed
FUNCTIONS = Path(__file__).parents[1]
SCHEMA = FUNCTIONS.parent / "catalyst" / "provisioning" / "schema.txt"


def load(name):
    """Import functions/<name>/main.py with its own sibling modules, as Catalyst does."""
    folder = str(FUNCTIONS / name)
    for sibling in ("common", "college_email"):
        sys.modules.pop(sibling, None)
    sys.path.insert(0, folder)
    try:
        spec = importlib.util.spec_from_file_location(f"{name}_main", FUNCTIONS / name / "main.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module
    finally:
        sys.path.remove(folder)


def schema():
    tables = {}
    for line in SCHEMA.read_text("utf-8").splitlines():
        if line.strip() and not line.startswith("#"):
            table, _, rest = line.partition(":")
            tables[table] = dict(item.split("=") for item in rest.split())
    return tables


class FakeCatalyst:
    """The SDK calls the functions use. ZCQL runs on SQLite, with the real schema's unique and mandatory columns."""

    def __init__(self):
        self.schema = schema()
        self.db = sqlite3.connect(":memory:")
        for table, columns in self.schema.items():
            self.db.execute(f"CREATE TABLE {table} (" + ", ".join(
                n + (" NOT NULL" if "!" in k else "") + (" UNIQUE" if "*" in k else "") for n, k in columns.items()) + ")")
        self.queries, self.mail, self.mail_error = [], [], None
        self.pdf_calls, self.pdf_content, self.objects = [], b"%PDF-1.7 test", {}

    # Data Store
    def zcql(self):
        return SimpleNamespace(execute_query=self._query)

    def _query(self, query):
        self.queries.append(query)
        table = query.split(" FROM ")[1].split()[0]
        cursor = self.db.execute(query)
        names = ["ROWID", *[c[0] for c in cursor.description][1:]]
        kinds = self.schema[table]
        return [{table: {
            n: (None if v is None else bool(v) if kinds.get(n, "").startswith("f") else str(v)) for n, v in zip(names, row)
        }} for row in cursor.fetchall()]

    def datastore(self):
        return SimpleNamespace(table=lambda name: SimpleNamespace(
            insert_row=lambda row: self.add(name, **row), update_row=lambda row: self._update(name, row)))

    def add(self, table, **row):
        try:
            cursor = self.db.execute(
                f"INSERT INTO {table} ({', '.join(row)}) VALUES ({', '.join('?' * len(row))})", list(row.values()))
        except sqlite3.IntegrityError as err:
            raise CatalystAPIError("DUPLICATE_VALUE" if "UNIQUE" in str(err) else "INVALID_INPUT", str(err)) from None
        return {**row, "ROWID": str(cursor.lastrowid)}

    def _update(self, table, row):
        values = {k: v for k, v in row.items() if k != "ROWID"}
        self.db.execute(f"UPDATE {table} SET {', '.join(f'{k} = ?' for k in values)} WHERE ROWID = ?", [*values.values(), row["ROWID"]])

    def rows(self, table, **where):
        query = f"SELECT ROWID AS id, * FROM {table}" + (" WHERE " + " AND ".join(f"{k} = ?" for k in where) if where else "")
        cursor = self.db.execute(query, list(where.values()))
        return [dict(zip([c[0] for c in cursor.description], row)) for row in cursor.fetchall()]

    # Mail, SmartBrowz, Stratus
    def email(self):
        def send_mail(message):
            if self.mail_error:
                raise self.mail_error
            self.mail.append(message)
        return SimpleNamespace(send_mail=send_mail)

    def smart_browz(self):
        def convert_to_pdf(source, **options):
            self.pdf_calls.append((source, options))
            return SimpleNamespace(content=self.pdf_content)
        return SimpleNamespace(convert_to_pdf=convert_to_pdf)

    def stratus(self):
        def put_object(key, body, options=None):
            self.objects[key] = (body, options)
            return True
        return SimpleNamespace(bucket=lambda name: SimpleNamespace(put_object=put_object))

    # Rows used by most tests
    def event(self, **values):
        return self.add("Events", **{
            "title": "Robotics Day", "department_id": 7, "category": "Tech", "publication_status": "published",
            "cancelled": False, "starts_at": NOW + 5 * DAY, "ends_at": NOW + 5 * DAY + HOUR, "reg_opens_at": NOW - 9 * DAY,
            "reg_closes_at": NOW + 4 * DAY, "capacity": 50, "participation": "individual", "featured": False,
            "certificate_enabled": True, "updated_at": NOW, **values})["ROWID"]

    def registration(self, event_id, user, **values):
        code = f"R{event_id}-{user}"
        self.add("UserProfiles", user_id=user, email=f"{user}@rmkcet.ac.in", full_name=f"Student {user}", department_id=7, study_year=2)
        return self.add("Registrations", **{
            "active_key": f"{event_id}:{user}", "seat_key": f"{event_id}:{user}", "registration_code": code,
            "idempotency_key": code, "event_id": int(event_id), "user_id": user, "status": "confirmed",
            "created_at": NOW - 3 * DAY, **values})["ROWID"]


HOUR, DAY = 3_600_000, 86_400_000
NOW = 1_800_000_000_000
SENDER = "events@rmkcet.ac.in"


@pytest.fixture
def cloud():
    return FakeCatalyst()


def always():
    return True
