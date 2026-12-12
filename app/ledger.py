"""Net every expense, in the order recorded, into one balance per person.

Money is integer paise. A running count of leftover rupees received decides who takes the
next one, so the rupee rotates across expenses instead of always landing on the first name.
"""

from app.currency_utils import PAISE_PER_RUPEE, parse_amount


def split_shares(total: int, participants: list[str], counts: dict[str, int]) -> list[int]:
    """Split paise into whole-rupee shares, in the order of `participants`.

    Each leftover rupee goes, one each, to the people with the smallest count so far; ties go
    to the earlier name on this expense. `counts` is updated. Anything under one rupee stays
    with the first name and is not counted.
    """
    rupees, sub_rupee = divmod(total, PAISE_PER_RUPEE)
    base, extra = divmod(rupees, len(participants))
    shares = [base * PAISE_PER_RUPEE] * len(participants)
    by_count = sorted(range(len(participants)), key=lambda i: (counts.get(participants[i], 0), i))
    for index in by_count[:extra]:
        shares[index] += PAISE_PER_RUPEE
        counts[participants[index]] = counts.get(participants[index], 0) + 1
    shares[0] += sub_rupee
    return shares


def net_balances(expenses: list[dict]) -> dict[str, int]:
    """Paise per person: positive means they are owed, negative means they owe."""
    counts: dict[str, int] = {}
    balances: dict[str, int] = {}
    for expense in expenses:
        total = parse_amount(expense["amount"])
        people = expense["participants"]
        balances[expense["payer"]] = balances.get(expense["payer"], 0) + total
        for person, share in zip(people, split_shares(total, people, counts), strict=True):
            balances[person] = balances.get(person, 0) - share
    return balances
