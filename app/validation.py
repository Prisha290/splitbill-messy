"""Checks for request bodies. Every refusal is a BadRequest, which answers 400."""

from app.currency_utils import as_money, parse_amount
from app.exceptions import BadRequest


def require_object(payload) -> dict:
    if not isinstance(payload, dict):
        raise BadRequest("body must be a JSON object")
    return payload


def require_text(value, field: str) -> str:
    """A non-blank string, returned exactly as given (apostrophes and all)."""
    if not isinstance(value, str) or not value.strip():
        raise BadRequest(f"{field} must not be blank")
    return value


def require_names(values, field: str) -> list[str]:
    """A non-empty list of distinct, non-blank names, in the order given."""
    if not isinstance(values, list) or not values:
        raise BadRequest(f"{field} must be a non-empty list")
    names = [require_text(value, field) for value in values]
    if len(set(names)) != len(names):
        raise BadRequest(f"{field} must not repeat a name")
    return names


def require_member(value, members: list[str], field: str) -> str:
    name = require_text(value, field)
    if name not in members:
        raise BadRequest(f"{field} '{name}' is not in the group")
    return name


def check_group(payload) -> tuple[str, list[str]]:
    body = require_object(payload)
    name = require_text(body.get("name"), "name")
    return name, require_names(body.get("participants"), "participants")


def check_participants(chosen, members: list[str]) -> list[str]:
    """Omitted means the whole group, in the group's order."""
    if chosen is None:
        return list(members)
    names = require_names(chosen, "participants")
    for name in names:
        require_member(name, members, "participant")
    return names


def check_expense(payload, members: list[str]) -> tuple[str, str, str, list[str]]:
    body = require_object(payload)
    payer = require_member(body.get("payer"), members, "payer")
    amount = as_money(parse_amount(body.get("amount")))
    description = body.get("description") or ""
    if not isinstance(description, str):
        raise BadRequest("description must be text")
    participants = check_participants(body.get("participants"), members)
    return payer, amount, description, participants
