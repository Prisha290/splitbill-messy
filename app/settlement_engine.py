from app.currency_utils import as_money
from app.ledger import net_balances
from app.models import transfer_payload


def _in_group_order(balances: dict[str, int], members: list[str], owed: bool) -> list[list]:
    """[name, paise] for everyone who owes (or is owed), in the group's order."""
    wanted = (lambda paise: paise > 0) if owed else (lambda paise: paise < 0)
    return [[name, abs(balances[name])] for name in members if wanted(balances.get(name, 0))]


def settle(expenses: list[dict], members: list[str]) -> list[dict]:
    """Walk debtors in group order, paying creditors in group order.

    Each transfer is the smaller of the two remaining amounts. No one both pays and receives.
    """
    balances = net_balances(expenses)
    debtors = _in_group_order(balances, members, owed=False)
    creditors = _in_group_order(balances, members, owed=True)
    transfers = []
    i = j = 0
    while i < len(debtors) and j < len(creditors):
        paid = min(debtors[i][1], creditors[j][1])
        transfers.append(transfer_payload(debtors[i][0], creditors[j][0], as_money(paid)))
        debtors[i][1] -= paid
        creditors[j][1] -= paid
        i += debtors[i][1] == 0
        j += creditors[j][1] == 0
    return transfers
