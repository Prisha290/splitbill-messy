"""Unit tests for the helpers behind the routes, plus the remaining endpoints."""

import os

import pytest
from fastapi.testclient import TestClient

from app import config, db
from app.currency_utils import as_money, parse_amount
from app.exceptions import BadRequest
from app.ledger import net_balances, split_shares
from app.main import create_app
from app.models import expense_payload, group_payload, transfer_payload
from app.notifications import format_summary
from app.settlement_engine import settle
from app.validation import check_expense, check_group, check_participants


@pytest.fixture
def database(tmp_path, monkeypatch):
    monkeypatch.setenv("SPLITBILL_DB", os.path.join(tmp_path, "unit.db"))


# --- config ------------------------------------------------------------------


def test_database_path_default_and_override(monkeypatch):
    monkeypatch.delenv("SPLITBILL_DB", raising=False)
    assert config.database_path() == "splitbill.db"
    monkeypatch.setenv("SPLITBILL_DB", "other.db")
    assert config.database_path() == "other.db"


def test_currency_label_default_and_override(monkeypatch):
    monkeypatch.delenv("SPLITBILL_CURRENCY", raising=False)
    assert config.currency_label() == "Rs"
    monkeypatch.setenv("SPLITBILL_CURRENCY", "INR")
    assert config.currency_label() == "INR"


# --- money -------------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "paise"),
    [("100.00", 10000), ("0.01", 1), ("7", 700), ("12.5", 1250), (" 3.00 ", 300), (50, 5000)],
)
def test_parse_amount_accepts_valid_amounts(text, paise):
    assert parse_amount(text) == paise


@pytest.mark.parametrize("bad", ["", "abc", "-1", "0", "0.00", "1.234", "1,000", None, True, {}])
def test_parse_amount_refuses_bad_amounts(bad):
    with pytest.raises(BadRequest):
        parse_amount(bad)


def test_as_money_always_has_two_decimals():
    assert as_money(3400) == "34.00"
    assert as_money(5) == "0.05"
    assert as_money(1250) == "12.50"


# --- splitting ---------------------------------------------------------------


def test_split_shares_gives_leftover_rupees_to_earlier_names():
    assert split_shares(10000, ["A", "B", "C"], {}) == [3400, 3300, 3300]
    assert split_shares(1100, ["A", "B", "C"], {}) == [400, 400, 300]
    assert split_shares(1000, ["A"], {}) == [1000]


def test_split_shares_always_sums_to_the_total():
    for total in (1, 99, 100, 101, 10050, 99999):
        for count in range(1, 8):
            people = [str(n) for n in range(count)]
            assert sum(split_shares(total, people, {})) == total


def test_split_shares_puts_sub_rupee_remainder_on_the_first_name():
    assert split_shares(10050, ["A", "B", "C"], {}) == [3450, 3300, 3300]


def test_balances_net_to_zero():
    expenses = [
        {"payer": "A", "amount": "100.00", "participants": ["A", "B", "C"]},
        {"payer": "B", "amount": "30.00", "participants": ["A", "B"]},
    ]
    balances = net_balances(expenses)
    assert sum(balances.values()) == 0


def test_settle_clears_every_balance():
    expenses = [
        {"payer": "A", "amount": "90.00", "participants": ["A", "B", "C"]},
        {"payer": "B", "amount": "60.00", "participants": ["A", "B", "C"]},
    ]
    members = ["A", "B", "C"]
    net = net_balances(expenses)
    for transfer in settle(expenses, members):
        paid = parse_amount(transfer["amount"])
        net[transfer["from"]] += paid
        net[transfer["to"]] -= paid
    assert set(net.values()) == {0}


def test_settle_with_no_expenses_is_empty():
    assert settle([], ["A", "B"]) == []


# --- payload builders --------------------------------------------------------


def test_payload_builders():
    assert group_payload(1, "G", ("A",)) == {"id": 1, "name": "G", "participants": ["A"]}
    assert transfer_payload("A", "B", "1.00") == {"from": "A", "to": "B", "amount": "1.00"}
    assert expense_payload(2, "A", "1.00", "d", ("A", "B"))["participants"] == ["A", "B"]


# --- validation --------------------------------------------------------------


@pytest.mark.parametrize(
    "payload",
    [
        None,
        [],
        {},
        {"name": "G"},
        {"name": "G", "participants": []},
        {"name": "G", "participants": "Dev"},
        {"name": "G", "participants": ["Dev", "Dev"]},
        {"name": "G", "participants": ["Dev", 3]},
        {"name": 5, "participants": ["Dev"]},
    ],
)
def test_check_group_refuses_bad_bodies(payload):
    with pytest.raises(BadRequest):
        check_group(payload)


def test_check_group_keeps_names_exactly_as_given():
    assert check_group({"name": "Pub night", "participants": ["O'Brien", " Dev"]}) == (
        "Pub night",
        ["O'Brien", " Dev"],
    )


def test_check_participants_defaults_to_the_whole_group_in_order():
    assert check_participants(None, ["B", "A", "C"]) == ["B", "A", "C"]


@pytest.mark.parametrize("chosen", [[], ["Z"], ["A", "A"], "A", [1]])
def test_check_participants_refuses_bad_lists(chosen):
    with pytest.raises(BadRequest):
        check_participants(chosen, ["A", "B"])


def test_check_expense_returns_clean_values():
    body = {"payer": "A", "amount": "10", "description": None, "participants": ["B"]}
    assert check_expense(body, ["A", "B"]) == ("A", "10.00", "", ["B"])


@pytest.mark.parametrize(
    "body",
    [
        {"payer": "Z", "amount": "1.00"},
        {"payer": "A", "amount": "1.00", "description": 5},
        {"payer": "A", "amount": "1.00", "participants": ["Z"]},
        {"amount": "1.00"},
    ],
)
def test_check_expense_refuses_bad_bodies(body):
    with pytest.raises(BadRequest):
        check_expense(body, ["A", "B"])


# --- database ----------------------------------------------------------------


def test_group_roundtrip_keeps_order_and_odd_names(database):
    group_id = db.insert_group('Bob\'s "pub"; DROP TABLE groups;--', ["Zed", "O'Brien", "Al"])
    assert db.get_group(group_id) == {
        "id": group_id,
        "name": 'Bob\'s "pub"; DROP TABLE groups;--',
        "participants": ["Zed", "O'Brien", "Al"],
    }


def test_get_group_returns_none_when_missing(database):
    assert db.get_group(404) is None


def test_expense_roundtrip(database):
    group_id = db.insert_group("G", ["A", "B"])
    first = db.insert_expense(group_id, "A", "10.00", "o'clock", ["B", "A"])
    second = db.insert_expense(group_id, "B", "5.00", "", ["A"])
    assert [e["id"] for e in db.list_expenses(group_id)] == [first, second]
    assert db.list_expenses(group_id)[0] == {
        "id": first,
        "payer": "A",
        "amount": "10.00",
        "description": "o'clock",
        "participants": ["B", "A"],
    }


def test_list_expenses_is_empty_for_a_new_group(database):
    assert db.list_expenses(db.insert_group("G", ["A"])) == []


def test_failed_write_rolls_back_and_releases_the_database(database):
    with pytest.raises(RuntimeError), db.connection() as conn:
        conn.execute("INSERT INTO groups (name) VALUES ('ghost')")
        raise RuntimeError("boom")
    group_id = db.insert_group("real", ["A"])
    assert group_id == 1


# --- notifications -----------------------------------------------------------


def test_summary_when_settled():
    assert format_summary("Trip", []) == "Trip is settled"


def test_summary_lists_each_transfer_with_the_currency(monkeypatch):
    monkeypatch.delenv("SPLITBILL_CURRENCY", raising=False)
    transfers = [
        transfer_payload("Dev", "Asha", "34.00"),
        transfer_payload("Rhea", "Asha", "33.00"),
    ]
    expected = "Trip | Dev pays Asha Rs 34.00 | Rhea pays Asha Rs 33.00"
    assert format_summary("Trip", transfers) == expected


# --- endpoints not covered elsewhere ----------------------------------------


@pytest.fixture
def client(database):
    return TestClient(create_app())


def new_group(client, people, name="Trip"):
    response = client.post("/groups", json={"name": name, "participants": people})
    return response.json()["id"]


def pay(client, group_id, payer, amount):
    body = {"payer": payer, "amount": amount, "description": "x"}
    return client.post(f"/groups/{group_id}/expenses", json=body)


def test_get_group_returns_what_was_created(client):
    created = client.post("/groups", json={"name": "Trip", "participants": ["Dev", "Asha"]})
    response = client.get(f"/groups/{created.json()['id']}")
    assert response.status_code == 200
    assert response.json() == created.json()


def test_summary_endpoint(client):
    group_id = new_group(client, ["Dev", "Asha"])
    assert client.get(f"/groups/{group_id}/summary").json() == {"summary": "Trip is settled"}
    pay(client, group_id, "Asha", "50.00")
    summary = client.get(f"/groups/{group_id}/summary").json()["summary"]
    assert summary == "Trip | Dev pays Asha Rs 25.00"


def test_summary_for_missing_group_is_404(client):
    assert client.get("/groups/999/summary").status_code == 404


def test_error_body_explains_the_refusal(client):
    response = client.post("/groups", json={"name": "", "participants": ["Dev"]})
    assert response.status_code == 400
    assert "name" in response.json()["detail"]


@pytest.mark.parametrize("body", ["not json", "[]", "5"])
def test_non_object_bodies_are_refused(client, body):
    response = client.post("/groups", content=body, headers={"content-type": "application/json"})
    assert response.status_code in (400, 422)


def test_non_numeric_group_id_is_refused(client):
    assert client.get("/groups/abc").status_code in (400, 404, 422)


def test_repeated_expenses_accumulate(client):
    group_id = new_group(client, ["Dev", "Asha"])
    pay(client, group_id, "Asha", "50.00")
    pay(client, group_id, "Asha", "50.00")
    transfers = client.get(f"/groups/{group_id}/settlement").json()["transfers"]
    assert transfers == [{"from": "Dev", "to": "Asha", "amount": "50.00"}]


def test_debts_between_two_people_cancel_out(client):
    group_id = new_group(client, ["Dev", "Asha"])
    pay(client, group_id, "Asha", "40.00")
    pay(client, group_id, "Dev", "40.00")
    assert client.get(f"/groups/{group_id}/settlement").json() == {"transfers": []}
