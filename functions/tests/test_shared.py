import json
import re

import pytest
from conftest import FUNCTIONS, NOW, FakeCatalyst, load, schema

common = vars(load("reminders"))["describe"].__globals__


def test_copies_match_their_source():
    namespace = {"__name__": "sync", "__file__": str(FUNCTIONS / "sync_shared.py")}
    exec((FUNCTIONS / "sync_shared.py").read_text("utf-8"), namespace)
    assert len(namespace["COPIES"]) == 4
    for source, target in namespace["COPIES"]:
        assert source.read_bytes() == target.read_bytes(), f"run functions/sync_shared.py: {target} is out of date"


@pytest.mark.parametrize("name,kind", [
    ("signup_validation", "basicio"), ("notifications", "event"), ("reminders", "job"), ("certificates", "job")])
def test_function_folders(name, kind):
    config = json.loads((FUNCTIONS / name / "catalyst-config.json").read_text())
    assert config == {"deployment": {"name": name, "stack": "python_3_12", "type": kind}, "execution": {"main": "main.py"}}
    assert (FUNCTIONS / name / "requirements.txt").read_text().strip() == "zcatalyst-sdk==1.6.0"


def test_columns_match_the_schema():
    kinds = {"b": "bi", "f": "f", "s": "vt"}
    for table, columns in common["COLUMNS"].items():
        for column, kind in columns.items():
            assert schema()[table][column][0] in kinds[kind], f"{table}.{column}"


def test_reads_every_page():
    cloud = FakeCatalyst()
    for n in range(650):
        cloud.add("RoleAssignments", assignment_key=str(n), user_id=f"u{n}", email="x@y.z", role_name="coordinator", active=True)
    rows = common["Store"](cloud).find("RoleAssignments", [("active", "=", True)])
    assert len({r["user_id"] for r in rows}) == 650
    assert len(cloud.queries) == 3 and all(q.endswith("LIMIT 0,300") for q in cloud.queries)


def test_long_id_lists_are_split():
    cloud = FakeCatalyst()
    store = common["Store"](cloud)
    assert store.find_in("UserProfiles", "user_id", [f"u{n}" for n in range(250)]) == []
    assert len(cloud.queries) == 3
    assert store.find("UserProfiles", [("user_id", "in", [])]) == [] and len(cloud.queries) == 3


@pytest.mark.parametrize("value", ["x' OR '1'='1", 'a"b', "a\\", "a;b", "a\nb", "é"])
def test_unsafe_filter_text_is_refused(value):
    with pytest.raises(ValueError):
        common["Store"](FakeCatalyst()).find("UserProfiles", [("user_id", "=", value)])


def test_unsafe_numbers_operators_and_columns_are_refused():
    store = common["Store"](FakeCatalyst())
    for where in ([("event_id", "=", "1 OR 1=1")], [("event_id", "like", 1)], [("nope", "=", 1)]):
        with pytest.raises((ValueError, KeyError)):
            store.find("Registrations", where)


@pytest.mark.parametrize("env,sender", [
    ({}, None), ({"MAIL_ENABLED": "1"}, None), ({"MAIL_FROM": "a@b.c"}, None), ({"MAIL_ENABLED": "0", "MAIL_FROM": "a@b.c"}, None),
    ({"MAIL_ENABLED": "1", "MAIL_FROM": "a@b.c, d@e.f"}, None), ({"MAIL_ENABLED": "1", "MAIL_FROM": " a@b.c "}, "a@b.c")])
def test_mail_needs_both_settings(env, sender):
    assert common["mail_sender"](env) == sender


def test_error_descriptions_leave_out_the_message():
    try:
        raise ValueError("student@rmkcet.ac.in")
    except ValueError as err:
        assert re.fullmatch(r"ValueError code=- at=test_shared\.py:\d+", common["describe"](err))


def test_times_are_shown_in_india_time():
    assert common["format_time"](NOW) == "15 Jan 2027, 01:30 PM IST"
