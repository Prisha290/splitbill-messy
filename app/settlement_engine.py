from app.currency_utils import PAISE_PER_RUPEE, as_money, parse_amount
from app.models import transfer_payload


def split_shares(total: int, count: int) -> list[int]:
    """Split paise into `count` whole-rupee shares; leftover rupees go to the earliest names.

    Any sub-rupee remainder (amounts such as 100.50) goes to the first name.
    """
    base = (total // (PAISE_PER_RUPEE * count)) * PAISE_PER_RUPEE
    shares = [base] * count
    leftover = total - base * count
    for index in range(leftover // PAISE_PER_RUPEE):
        shares[index] += PAISE_PER_RUPEE
    shares[0] += leftover % PAISE_PER_RUPEE
    return shares


def balances_for(expenses, members) -> dict[str, int]:
    """Net paise per person: positive means they are owed, negative means they owe."""
    balances = dict.fromkeys(members, 0)
    for expense in expenses:
        total = parse_amount(expense["amount"])
        balances[expense["payer"]] += total
        shares = split_shares(total, len(expense["participants"]))
        for person, share in zip(expense["participants"], shares, strict=True):
            balances[person] -= share
    return balances


def settle(expenses, members) -> list[dict]:
    balances = balances_for(expenses, members)
    debtors = sorted((-amount, name) for name, amount in balances.items() if amount < 0)
    creditors = sorted((amount, name) for name, amount in balances.items() if amount > 0)
    transfers = []
    i = j = 0
    while i < len(debtors) and j < len(creditors):
        owed, debtor = debtors[i]
        due, creditor = creditors[j]
        paid = min(owed, due)
        transfers.append(transfer_payload(debtor, creditor, as_money(paid)))
        debtors[i] = (owed - paid, debtor)
        creditors[j] = (due - paid, creditor)
        i += debtors[i][0] == 0
        j += creditors[j][0] == 0
    return transfers
