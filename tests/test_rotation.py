"""The leftover rupee rotates across expenses (SPEC.md: running count per person).

Each test pins one rule that the first ledger implementation broke.
"""

import os

import pytest
from fastapi.testclient import TestClient

from app.ledger import net_balances, split_shares
from app.main import create_app

DINNER = ["Dev", "Rhea", "Asha"]


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("SPLITBILL_DB", os.path.join(tmp_path, "rotation.db"))
    return TestClient(create_app())


def new_group(client, people):
    response = client.post("/groups", json={"name": "Weekend", "participants": people})
    return response.json()["id"]


def pay(client, group_id, payer, amount, people):
    body = {"payer": payer, "amount": amount, "description": "bill", "participants": people}
    assert client.post(f"/groups/{group_id}/expenses", json=body).status_code == 201


def transfers(client, group_id):
    return client.get(f"/groups/{group_id}/settlement").json()["transfers"]


# --- who takes the leftover rupee -------------------------------------------


def test_rupee_goes_to_the_smallest_count_then_rotates():
    counts: dict[str, int] = {}
    first = split_shares(10000, DINNER, counts)
    second = split_shares(10000, DINNER, counts)
    third = split_shares(10000, DINNER, counts)
    fourth = split_shares(10000, DINNER, counts)
    assert first == [3400, 3300, 3300]
    assert second == [3300, 3400, 3300]
    assert third == [3300, 3300, 3400]
    assert fourth == [3400, 3300, 3300]
    assert counts == {"Dev": 2, "Rhea": 1, "Asha": 1}


def test_tie_always_goes_to_the_earlier_name_even_when_counts_differ():
    # Dev already has one. Rhea and Asha tie at zero, so Rhea (earlier) takes it.
    # The first ledger flipped to "later name" whenever counts were unequal.
    counts = {"Dev": 1}
    assert split_shares(10000, DINNER, counts) == [3300, 3400, 3300]
    assert counts == {"Dev": 1, "Rhea": 1}


def test_several_leftover_rupees_go_one_each_to_the_smallest_counts():
    counts = {"Dev": 1}
    assert split_shares(1100, DINNER, counts) == [300, 400, 400]
    assert counts == {"Dev": 1, "Rhea": 1, "Asha": 1}


def test_tie_order_is_this_expenses_list_not_the_groups():
    counts: dict[str, int] = {}
    assert split_shares(10000, ["Asha", "Dev", "Rhea"], counts) == [3400, 3300, 3300]
    assert counts == {"Asha": 1}


def test_people_not_on_the_expense_are_skipped():
    counts = {"Dev": 1, "Asha": 0}
    assert split_shares(10000, ["Dev", "Kabir", "Rhea"], counts) == [3300, 3400, 3300]
    assert counts["Asha"] == 0


# --- anything under one rupee is not a leftover rupee ------------------------


def test_sub_rupee_stays_with_the_first_name_and_is_not_counted():
    # Rhea ends up with the 0.50 but still counts as zero. The first ledger rounded it up to 1.
    counts: dict[str, int] = {}
    assert split_shares(1050, ["Rhea", "Dev"], counts) == [550, 500]
    assert counts == {}


def test_sub_rupee_does_not_move_the_next_leftover_rupee():
    counts = {"Dev": 1}
    split_shares(1050, ["Rhea", "Dev"], counts)
    assert split_shares(10000, DINNER, counts) == [3300, 3400, 3300]


def test_amounts_below_one_rupee_per_person_still_balance():
    counts: dict[str, int] = {}
    assert split_shares(50, DINNER, counts) == [50, 0, 0]
    assert split_shares(200, DINNER, counts) == [100, 100, 0]


# --- through the API ---------------------------------------------------------


def test_three_dinners_rotate_so_everyone_pays_the_same(client):
    group_id = new_group(client, DINNER)
    for _ in range(3):
        pay(client, group_id, "Asha", "100.00", DINNER)
    assert transfers(client, group_id) == [
        {"from": "Dev", "to": "Asha", "amount": "100.00"},
        {"from": "Rhea", "to": "Asha", "amount": "100.00"},
    ]


def test_count_is_kept_per_person_across_different_participant_lists(client):
    group_id = new_group(client, [*DINNER, "Kabir"])
    pay(client, group_id, "Asha", "100.00", DINNER)
    pay(client, group_id, "Kabir", "100.00", ["Dev", "Kabir", "Rhea"])
    # Dev took the first rupee, so Kabir (earlier than Rhea on the second list) takes this one.
    balances = net_balances(
        [
            {"payer": "Asha", "amount": "100.00", "participants": DINNER},
            {"payer": "Kabir", "amount": "100.00", "participants": ["Dev", "Kabir", "Rhea"]},
        ]
    )
    assert balances["Kabir"] == 10000 - 3400
    assert balances["Dev"] == -(3400 + 3300)
    assert balances["Rhea"] == -(3300 + 3300)


# --- settlement order --------------------------------------------------------


def test_settlement_walks_debtors_in_group_order_not_by_amount(client):
    group_id = new_group(client, ["Dev", "Rhea", "Asha", "Kabir"])
    pay(client, group_id, "Asha", "40.00", ["Dev", "Asha"])
    pay(client, group_id, "Kabir", "100.00", ["Rhea", "Kabir"])
    # Dev owes 20 and Rhea owes 50. The bigger debt must not jump the queue.
    assert transfers(client, group_id) == [
        {"from": "Dev", "to": "Asha", "amount": "20.00"},
        {"from": "Rhea", "to": "Kabir", "amount": "50.00"},
    ]


def test_settlement_pays_creditors_in_group_order_not_by_amount(client):
    group_id = new_group(client, ["Dev", "Rhea", "Asha", "Kabir"])
    pay(client, group_id, "Asha", "30.00", ["Dev", "Asha"])
    pay(client, group_id, "Kabir", "300.00", ["Dev", "Kabir"])
    # Dev owes 15 to Asha (listed first) before anything goes to Kabir.
    assert transfers(client, group_id) == [
        {"from": "Dev", "to": "Asha", "amount": "15.00"},
        {"from": "Dev", "to": "Kabir", "amount": "150.00"},
    ]


def test_no_one_both_pays_and_receives(client):
    group_id = new_group(client, ["Dev", "Rhea", "Asha", "Kabir"])
    pay(client, group_id, "Kabir", "200.00", ["Dev", "Rhea"])
    pay(client, group_id, "Asha", "100.00", ["Dev", "Rhea"])
    pay(client, group_id, "Dev", "50.00", ["Rhea", "Asha", "Kabir"])
    result = transfers(client, group_id)
    payers = {t["from"] for t in result}
    receivers = {t["to"] for t in result}
    assert payers.isdisjoint(receivers)


def test_settled_group_has_no_transfers(client):
    group_id = new_group(client, ["Dev", "Asha"])
    pay(client, group_id, "Asha", "40.00", ["Dev", "Asha"])
    pay(client, group_id, "Dev", "40.00", ["Dev", "Asha"])
    assert transfers(client, group_id) == []
