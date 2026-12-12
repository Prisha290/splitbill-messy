# SplitBill rules

Full playbook: [skills.md](skills.md). Contract: [SPEC.md](SPEC.md). **Never edit SPEC.md.**
If code and spec disagree, the code is wrong. Never delete, skip, or weaken a test to get green.

## What it is
FastAPI + SQLite service in `app/` that records group expenses and returns who pays whom in rupees. Python 3.11+ (use 3.12/3.13; 3.15 cannot build pinned pydantic-core). Tests: `pytest`. Demo: `python -m app.demo`. DB path: env `SPLITBILL_DB`.

## Rules every change must follow
- Amounts are strings with two decimals (`"100.00"`), in requests and responses. Never use float for money; `app/currency_utils.py` works in integer paise (`parse_amount`, `as_money`). More than two decimals (`"10.999"`) is refused.
- Split in whole rupees; each leftover ₹1 goes to the earliest names. 100.00 over Dev, Rhea, Asha = 34 / 33 / 33.
- Payer is owed the full amount, then owes their own share. Paying only for yourself makes no transfer.
- Omitted `participants` = whole group in the group's order.
- Status codes: 201 on create; 404 missing group; 400 or 422 for bad amount, unknown person (including payer), blank name. Never 500 for bad input; do not catch `Exception` and answer 500.
- Names are stored as given. `O'Brien` must work. Use parameterized SQL (`?`) for values; never put request data in an f-string.
- Do not rename URLs or response fields. Edit behavior only in `app/`; put tests in `tests/` (patterns: `tests/test_spec_contract.py` for HTTP rules, `tests/test_units.py` for helpers).
- Raise `BadRequest` (400) or `NotFound` (404) from `app/exceptions.py`; handlers map them. Validation lives in `app/validation.py`.
- Style: `ruff check .` must pass (rules E, F, I, B; line length 100). Functions stay under 45 lines and 8 branches.
- Every line in `app/` except `demo.py` should be covered by a test (`pytest --cov=app`).
- Do not commit `.venv/`, `*.db`, caches. Do not push or open PRs unless asked.

## Workflow
Write or find the failing test, make the smallest fix in `app/`, run `pytest`, `ruff check .` and `python -m app.demo`, show the diff.
