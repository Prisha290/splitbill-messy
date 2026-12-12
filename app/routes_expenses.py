from fastapi import APIRouter
from fastapi.responses import JSONResponse

from app.db import get_group, insert_expense, list_expenses
from app.exceptions import NotFound
from app.models import expense_payload
from app.notifications import format_summary
from app.settlement_engine import settle
from app.validation import check_expense

router = APIRouter()


def _group_or_404(group_id: int) -> dict:
    group = get_group(group_id)
    if group is None:
        raise NotFound("group not found")
    return group


def _transfers(group_id: int) -> tuple[dict, list[dict]]:
    group = _group_or_404(group_id)
    return group, settle(list_expenses(group_id), group["participants"])


@router.post("/groups/{group_id}/expenses")
def post_expense(group_id: int, payload: dict):
    group = _group_or_404(group_id)
    payer, amount, description, participants = check_expense(payload, group["participants"])
    expense_id = insert_expense(group_id, payer, amount, description, participants)
    return JSONResponse(
        status_code=201,
        content=expense_payload(expense_id, payer, amount, description, participants),
    )


@router.get("/groups/{group_id}/settlement")
def read_settlement(group_id: int):
    _, transfers = _transfers(group_id)
    return JSONResponse(content={"transfers": transfers})


@router.get("/groups/{group_id}/summary")
def read_summary(group_id: int):
    group, transfers = _transfers(group_id)
    return JSONResponse(content={"summary": format_summary(group["name"], transfers)})
