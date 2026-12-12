from fastapi import APIRouter
from fastapi.responses import JSONResponse

from app.db import get_group, insert_group
from app.exceptions import NotFound
from app.models import group_payload
from app.validation import check_group

router = APIRouter()


@router.post("/groups")
def post_group(payload: dict):
    name, participants = check_group(payload)
    group_id = insert_group(name, participants)
    return JSONResponse(status_code=201, content=group_payload(group_id, name, participants))


@router.get("/groups/{group_id}")
def read_group(group_id: int):
    group = get_group(group_id)
    if group is None:
        raise NotFound("group not found")
    return JSONResponse(content=group)
