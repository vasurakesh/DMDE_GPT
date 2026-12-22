import pytest
from django.db import DatabaseError, connection, transaction

from audit.models import AuditLog
from audit.service import record, verify


def _entries(count=3):
    for number in range(count):
        record("test.event", detail={"n": number, "text": "é 日本", "nested": {"b": 1, "a": None}})


def test_chain_survives_the_database_round_trip(db, make_user, client_for, model):
    _entries()
    client = client_for(make_user("root", "super_admin"))
    client.post("/api/conversations", {}, format="json", REMOTE_ADDR="2001:db8::1")
    record("test.request", target=model)
    assert verify().broken_at is None
    assert verify().checked == AuditLog.objects.count() >= 4


@pytest.mark.parametrize(
    "sql",
    [
        "UPDATE audit_auditlog SET action = 'x'",
        "DELETE FROM audit_auditlog",
        "TRUNCATE audit_auditlog",
    ],
)
def test_entries_cannot_be_changed(db, sql):
    _entries()
    with pytest.raises(DatabaseError, match="append-only"), transaction.atomic():
        with connection.cursor() as cursor:
            cursor.execute(sql)


@pytest.mark.parametrize(
    "sql",
    [
        "UPDATE audit_auditlog SET actor_name = 'someone else' WHERE seq = %s",
        "DELETE FROM audit_auditlog WHERE seq = %s",
    ],
)
def test_tampering_by_the_database_owner_is_found(db, sql):
    _entries()
    second = AuditLog.objects.order_by("seq")[1].seq
    with connection.cursor() as cursor:
        cursor.execute("ALTER TABLE audit_auditlog DISABLE TRIGGER audit_append_only")
        cursor.execute(sql, [second])
        cursor.execute("ALTER TABLE audit_auditlog ENABLE TRIGGER audit_append_only")
    assert verify().broken_at in {second, second + 1}


def test_filters(db, make_user, client_for):
    _entries()
    client = client_for(make_user("root", "super_admin"))
    record("auth.login", actor=make_user("bo"))
    rows = client.get("/api/admin/audit?action=auth&actor=bo").json()["results"]
    assert [r["action"] for r in rows] == ["auth.login"]
