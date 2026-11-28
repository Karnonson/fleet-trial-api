"""Canadian sales tax for an amount before tax and a province or territory code.

The rates are written here, with the date they hold from. A rate change is a small change, released like any
other.
"""
import re
from decimal import ROUND_HALF_UP, Decimal

RATES_FROM = "2026-11-28"

# Each code: its tax lines, as (tax, rate in percent). QST is on the amount before tax, like every line.
# Manitoba's tax is shown as PST (Manitoba calls it RST).
RATES = {
    "AB": [("GST", "5")],
    "BC": [("GST", "5"), ("PST", "7")],
    "MB": [("GST", "5"), ("PST", "7")],
    "NB": [("HST", "15")],
    "NL": [("HST", "15")],
    "NS": [("HST", "14")],
    "NT": [("GST", "5")],
    "NU": [("GST", "5")],
    "ON": [("HST", "13")],
    "PE": [("HST", "15")],
    "QC": [("GST", "5"), ("QST", "9.975")],
    "SK": [("GST", "5"), ("PST", "6")],
    "YT": [("GST", "5")],
}
CODES = ", ".join(sorted(RATES))
LARGEST = Decimal("999999999.99")
CENT = Decimal("0.01")
# ASCII digits only: Python's \d would also take digits of other scripts.
AMOUNT = re.compile(r"[0-9]+(\.[0-9]{1,2})?", re.ASCII)


class Refused(ValueError):
    """A request the service will not answer; its text says what is wrong, in plain words."""


def read_amount(text):
    if text is None or text == "":
        raise Refused("The amount is missing: give amount, in dollars before tax, like 100.00.")
    if not AMOUNT.fullmatch(text):
        raise Refused("The amount must be written with digits and at most one dot and two decimals, "
                      "like 100.00, with no spaces, separators or sign.")
    amount = Decimal(text)
    if amount > LARGEST:
        raise Refused("The amount must be at most 999999999.99.")
    return amount.quantize(CENT)


def read_province(text):
    if text is None or text == "":
        raise Refused(f"The province is missing: give province, one of {CODES}.")
    code = text.upper()
    if code not in RATES:
        raise Refused(f"The province is not known: give one of {CODES}.")
    return code


def calculate(amount_text, province_text):
    """The answer for an amount and a code, as written in the reply. Raises Refused."""
    amount = read_amount(amount_text)
    code = read_province(province_text)
    lines = []
    for tax, rate in RATES[code]:
        due = (amount * Decimal(rate) / 100).quantize(CENT, rounding=ROUND_HALF_UP)
        lines.append({"tax": tax, "rate": f"{rate}%", "amount": str(due)})
    total = amount + sum(Decimal(line["amount"]) for line in lines)
    return {
        "amount": str(amount),
        "province": code,
        "lines": lines,
        "total": str(total.quantize(CENT)),
        "rates_from": RATES_FROM,
    }
