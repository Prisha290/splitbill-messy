import os


def database_path() -> str:
    return os.getenv("SPLITBILL_DB", "splitbill.db")


def currency_label() -> str:
    return os.getenv("SPLITBILL_CURRENCY", "Rs")
