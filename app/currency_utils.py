"""Money is handled as an integer number of paise. Never as a float."""

import re
from decimal import Decimal

from app.exceptions import BadRequest

PAISE_PER_RUPEE = 100
_AMOUNT = re.compile(r"\d+(\.\d{1,2})?")


def parse_amount(value) -> int:
    """Turn a request amount such as "100.00" into positive paise, or refuse it."""
    if isinstance(value, bool) or not isinstance(value, (str, int, float)):
        raise BadRequest("amount must be a rupee string such as '100.00'")
    text = str(value).strip()
    if not _AMOUNT.fullmatch(text):
        raise BadRequest("amount must be a positive number with at most two decimals")
    paise = int(Decimal(text) * PAISE_PER_RUPEE)
    if paise <= 0:
        raise BadRequest("amount must be greater than zero")
    return paise


def as_money(paise: int) -> str:
    """Render paise as a two-decimal rupee string: 3400 -> "34.00"."""
    rupees, rest = divmod(paise, PAISE_PER_RUPEE)
    return f"{rupees}.{rest:02d}"
