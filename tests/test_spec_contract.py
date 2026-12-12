"""Tests that pin the rules in SPEC.md. Do not weaken these to make code pass.

Each test names the SPEC.md rule it covers. A failing test here means the code
disagrees with the spec, not that the test is wrong.
"""

import os

import pytest
from fastapi.testclient import TestClient

from app.main import create_app

REFUSED = (400, 422)


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("SPLITBILL_DB", os.path.join(tmp_path, "test.db"))
    return TestClient(create_app())


def make_group(client, participants, name="Trip"):
    response = client.post("/groups", json={"name": name, "participants": participants})
    assert response.status_code == 201
    return response.json()["id"]


def add_expense(client, group_id, payer, amount, participants=None):
    body = {"payer": payer, "amount": amount, "description": "x"}
    if participants is not None:
        body["participants"] = participants
    return client.post(f"/groups/{group_id}/expenses", json=body)


def settlement(client, group_id):
    response = client.get(f"/groups/{group_id}/settlement")
    assert response.status_code == 200
    return response.json()["transfers"]


def owed_by(transfers):
    return {(t["from"], t["to"]): t["amount"] for t in transfers}


# --- Splitting: whole rupees, leftover rupees go to earlier names -----------


def test_leftover_rupee_goes_to_the_earliest_name(client):
    group_id = make_group(client, ["Dev", "Rhea", "Asha"])
    add_expense(client, group_id, "Asha", "100.00", ["Dev", "Rhea", "Asha"])
    assert owed_by(settlement(client, group_id)) == {
        ("Dev", "Asha"): "34.00",
        ("Rhea", "Asha"): "33.00",
    }


def test_two_leftover_rupees_go_to_the_two_earliest_names(client):
    group_id = make_group(client, ["Dev", "Rhea", "Asha"])
    add_expense(client, group_id, "Asha", "11.00", ["Dev", "Rhea", "Asha"])
    # 11 = 4 + 4 + 3, so Dev and Rhea carry the leftover rupees.
    assert owed_by(settlement(client, group_id)) == {
        ("Dev", "Asha"): "4.00",
        ("Rhea", "Asha"): "4.00",
    }


def test_payer_listed_first_keeps_the_leftover_rupee(client):
    group_id = make_group(client, ["Asha", "Dev", "Rhea"])
    add_expense(client, group_id, "Asha", "100.00", ["Asha", "Dev", "Rhea"])
    # Asha's own share is 34, so the other two pay 33 each.
    assert owed_by(settlement(client, group_id)) == {
        ("Dev", "Asha"): "33.00",
        ("Rhea", "Asha"): "33.00",
    }


def test_even_split_has_no_leftover(client):
    group_id = make_group(client, ["Dev", "Asha"])
    add_expense(client, group_id, "Asha", "50.00", ["Dev", "Asha"])
    assert owed_by(settlement(client, group_id)) == {("Dev", "Asha"): "25.00"}


def test_transfer_amounts_are_two_decimal_strings(client):
    group_id = make_group(client, ["Dev", "Asha"])
    add_expense(client, group_id, "Asha", "50.00", ["Dev", "Asha"])
    (transfer,) = settlement(client, group_id)
    assert isinstance(transfer["amount"], str)
    assert transfer["amount"].count(".") == 1
    assert len(transfer["amount"].split(".")[1]) == 2


# --- Participants ------------------------------------------------------------


def test_omitted_participants_means_the_whole_group_in_order(client):
    group_id = make_group(client, ["Dev", "Rhea", "Asha"])
    response = add_expense(client, group_id, "Asha", "100.00")
    assert response.status_code == 201
    assert response.json()["participants"] == ["Dev", "Rhea", "Asha"]
    assert owed_by(settlement(client, group_id)) == {
        ("Dev", "Asha"): "34.00",
        ("Rhea", "Asha"): "33.00",
    }


def test_expense_can_leave_people_out(client):
    group_id = make_group(client, ["Dev", "Rhea", "Asha"])
    add_expense(client, group_id, "Asha", "40.00", ["Dev", "Asha"])
    assert owed_by(settlement(client, group_id)) == {("Dev", "Asha"): "20.00"}


def test_paying_only_for_yourself_creates_no_transfer(client):
    group_id = make_group(client, ["Dev", "Asha"])
    add_expense(client, group_id, "Asha", "30.00", ["Asha"])
    assert settlement(client, group_id) == []


def test_payer_not_in_group_is_refused(client):
    group_id = make_group(client, ["Dev", "Asha"])
    response = add_expense(client, group_id, "Stranger", "10.00")
    assert response.status_code in REFUSED


def test_unknown_participant_is_refused(client):
    group_id = make_group(client, ["Dev", "Asha"])
    response = add_expense(client, group_id, "Asha", "10.00", ["Dev", "Stranger"])
    assert response.status_code in REFUSED


# --- Refusals, never 500 -----------------------------------------------------


@pytest.mark.parametrize(
    "amount", ["abc", "", "-5.00", "0.00", "10.999", "1e3", "NaN", "Rs 10", True, [], None]
)
def test_bad_amount_is_refused_not_a_crash(client, amount):
    group_id = make_group(client, ["Dev", "Asha"])
    response = add_expense(client, group_id, "Asha", amount)
    assert response.status_code in REFUSED


@pytest.mark.parametrize("name", ["", "   "])
def test_blank_group_name_is_refused(client, name):
    response = client.post("/groups", json={"name": name, "participants": ["Dev"]})
    assert response.status_code in REFUSED


@pytest.mark.parametrize("person", ["", "   "])
def test_blank_participant_is_refused(client, person):
    response = client.post("/groups", json={"name": "Trip", "participants": ["Dev", person]})
    assert response.status_code in REFUSED


def test_missing_group_is_404_everywhere(client):
    assert client.get("/groups/999").status_code == 404
    assert client.get("/groups/999/settlement").status_code == 404
    assert add_expense(client, 999, "Asha", "10.00").status_code == 404


# --- Names -------------------------------------------------------------------


def test_apostrophe_names_are_stored_as_given(client):
    response = client.post("/groups", json={"name": "Pub", "participants": ["O'Brien", "Asha"]})
    assert response.status_code == 201
    assert response.json()["participants"] == ["O'Brien", "Asha"]
    group_id = response.json()["id"]
    assert client.get(f"/groups/{group_id}").json()["participants"] == ["O'Brien", "Asha"]


def test_apostrophe_payer_can_pay(client):
    group_id = make_group(client, ["O'Brien", "Asha"])
    response = add_expense(client, group_id, "O'Brien", "20.00", ["O'Brien", "Asha"])
    assert response.status_code == 201
    assert owed_by(settlement(client, group_id)) == {("Asha", "O'Brien"): "10.00"}


def test_group_response_shape(client):
    response = client.post("/groups", json={"name": "Trip", "participants": ["Dev", "Asha"]})
    assert response.status_code == 201
    body = response.json()
    assert set(body) >= {"id", "name", "participants"}
    assert body["participants"] == ["Dev", "Asha"]
