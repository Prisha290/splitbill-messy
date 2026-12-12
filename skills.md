# SplitBill: skills for AI agents

Shared playbook for any coding agent (Claude Code, Cursor, Copilot, others).
Read this, then [SPEC.md](SPEC.md). `SPEC.md` is the contract and **must never be edited**.

## What this repo is

A small FastAPI + SQLite service that records group expenses and says who pays whom, in rupees.
It is a workshop starter: it runs, but the settlement is deliberately wrong and the code is messy.
Python 3.11+ (use 3.12 or 3.13; 3.15 cannot build the pinned `pydantic-core`).

## Source of truth, in order

1. `SPEC.md` — behavior. If code and spec disagree, the code is wrong.
2. `tests/` — executable form of the spec. Never delete or weaken a test to get green.
3. These rules files — conventions.
4. `README.md` / `COMMANDS.md` — workshop instructions, not behavior.

## Map of the code

| File | Role |
| --- | --- |
| `app/main.py` | `create_app()` builds the FastAPI app and mounts both routers. |
| `app/routes_groups.py` | `POST /groups`, `GET /groups/{id}`. |
| `app/routes_expenses.py` | `POST /groups/{id}/expenses`, `GET .../settlement`, `GET .../summary`. |
| `app/validation.py` | Request-body checks (`check_group`, `check_expense`, ...). Every refusal is a `BadRequest`. |
| `app/ledger.py` | `split_shares(total, participants, counts)` (whole-rupee split with the rotating leftover rupee) and `net_balances(expenses)` (net paise per person, expenses in recorded order). |
| `app/settlement_engine.py` | `settle`: walks debtors then creditors in group order, each transfer the smaller remaining amount. |
| `app/currency_utils.py` | `parse_amount` (string → integer paise, refuses bad input) and `as_money` (paise → `"34.00"`). |
| `app/db.py` | SQLite access via the `connection()` context manager (parameterized SQL, commit/rollback, always closes). |
| `app/exceptions.py` | `NotFound` (404) and `BadRequest` (400) plus `register_handlers`. |
| `app/models.py` | Response payload builders. |
| `app/config.py`, `app/notifications.py` | Env config (`SPLITBILL_DB`, `SPLITBILL_CURRENCY`) and the `/summary` text. |
| `app/demo.py` | `python -m app.demo` prints the Friday-dinner settlement. |
| `seed_data.py`, `scripts/parse_issue.py` | Helpers outside `app/`; not part of the scored surface. |

Database path comes from env `SPLITBILL_DB` (tests and the demo set it to a temp file).

## Hard rules (from the spec)

- Amounts are **strings with two decimals**: `"100.00"`. Responses use the same form.
- Split in **whole rupees**. Each person has a running **count of leftover rupees received** on earlier
  expenses in the group. This expense's leftover ₹1s go, one each, to the participants with the
  **smallest count**. **Ties go to the earlier name on this expense's list** (always, not just when
  counts are equal). People not on the expense are skipped for that bill.
  First dinner, `100.00` over Dev, Rhea, Asha → Dev 34, Rhea 33, Asha 33. Same dinner again → Rhea 34.
- **Under ₹1 is not a leftover rupee**: it stays with the first name on that expense and does **not**
  change their count (`10.50` over Rhea, Dev → Rhea 5.50, Dev 5.00, counts unchanged).
- Settlement = the net of every expense, in recorded order. Walk people who owe in **group order**,
  paying people who are owed in **group order**; each transfer is the smaller of the two remaining
  amounts. Never order by amount. No one both pays and receives.
- The payer is owed the full amount, then owes their own share like everyone else.
  Paying only for yourself creates **no transfer**.
- Omitted `participants` on an expense = the whole group, **in the group's order**.
- Status codes: created `201`; missing group `404`; bad amount, unknown person (including the payer),
  blank group name or blank participant `400` or `422`. **Never `500` for bad input.**
- Names are stored exactly as given. `O'Brien` must work end to end.
- Do not change URLs, response field names, or public function names.

## Conventions

- Money: integer paise (see `currency_utils`). **Never float** for money. Amounts with more than two decimals are refused.
- SQL: **parameterized queries** for every value (`conn.execute("... WHERE id = ?", (id,))`). Only fixed table/column names from our own code may appear in an f-string.
  Names with quotes must not break or inject.
- Errors: raise `NotFound` or `BadRequest`; `register_handlers` maps them to 404 / 400. Do not catch `Exception` and answer 500; a real crash should stay a crash.
- Always go through `db.connection()` so connections are closed and writes roll back on error.
- One definition per setting: read env vars only in `app/config.py`.
- Style: `ruff check .` must pass (rules E, F, I, B; line length 100, in `pyproject.toml`). Functions stay under 45 lines and 8 branches; the score penalizes long lines and long or tangled functions.
- Coverage: every line in `app/` except `demo.py` should be hit by a test (`pytest --cov=app --cov-report=term-missing`).
- Only edit `app/` for behavior changes. Add tests under `tests/`.

## Behavior notes

- Names are stored exactly as given (no trimming); blank or whitespace-only names are refused.
- Amounts accept digits with up to two decimals (`"7"`, `"12.5"`, `"100.00"`). Signs, exponents, currency symbols, `NaN` and 3+ decimals are `400`.
- Sub-rupee amounts (e.g. `100.50` over 3): whole-rupee split first; the leftover paise land on the first name on that expense and never change a count.
- Duplicate names in a group or in an expense's participants are refused.
- The leftover count is recomputed from all stored expenses on every settlement (nothing is persisted), so it always matches the expense list.
- The upstream repo has more than one branch (`main`, `smartdevs`). `SPEC.md` changed on `smartdevs`; after any pull, re-read `SPEC.md` and diff it against these notes.
- `python -m app.demo` and `seed_data.py` are workshop helpers; `demo.py` is excluded from coverage.

If you find a new spec violation, add it here until it is fixed and tested.

## Workflows

### Run

```bash
source .venv/bin/activate        # every new terminal
python -m app.demo               # prints the Friday-dinner settlement
pytest                           # runs tests/
ruff check . && ruff format --check .
pytest --cov=app --cov-report=term-missing
uvicorn app.main:create_app --factory --reload
```

### Fix a spec violation

1. Find or write the failing test in `tests/` that states the rule (use `tests/test_spec_contract.py` as the pattern).
2. Run it and watch it fail for the right reason.
3. Make the smallest change in `app/` that satisfies `SPEC.md`.
4. Run the full `pytest` and `python -m app.demo`; both must agree with the spec.
5. Show the diff. Reject anything outside `app/` and `tests/`, renamed public names, or deleted tests.

### Add a test

- Leftover-rupee and settlement-order rules: `tests/test_rotation.py` (unit tests on `split_shares` with explicit `counts`, plus API tests).
- Use a `TestClient(create_app())` with `SPLITBILL_DB` pointed at `tmp_path` via `monkeypatch.setenv` (see the `client` fixture in `tests/test_spec_contract.py`).
- Name the test after the rule it pins. Assert on status code **and** body.
- Cover refusals: accept `400` or `422`, never `500`.

### Map the code (read-only)

Read `SPEC.md` and `app/`, list modules and what each does, list where the code disagrees with the spec. Change nothing.

## Do not

- Edit `SPEC.md`.
- Delete, skip, or loosen tests; use `xfail` to hide a real failure.
- Introduce floats for money, string-built SQL, or blanket `except Exception`.
- Commit `.venv/`, `*.db`, or caches (already in `.gitignore`).
- Push, merge, or open PRs unless the user asks.

## Submission context (workshop)

Score is out of 100: own-test coverage of `app/` (45), hidden contract checks of `SPEC.md` (30), code shape (25).
The fork must be public; the default branch is what gets scored.
