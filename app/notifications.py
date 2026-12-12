from app.config import currency_label


def format_summary(group_name, transfers):
    if not transfers:
        return f"{group_name} is settled"
    currency = currency_label()
    lines = [f"{t['from']} pays {t['to']} {currency} {t['amount']}" for t in transfers]
    return " | ".join([group_name, *lines])
