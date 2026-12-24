# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The four kinds of pay slip line, and what they add up to.

Pay and Church's Share leave the funds. Withheld comes out of the pay, so it only changes who gets the money.
Shown Only is printed and counts in no sum. Each sum is made from the lines, here and nowhere else.
"""

from collections.abc import Iterable

import frappe
from frappe.model.document import Document
from frappe.utils import flt

PAY = "Pay"
WITHHELD = "Withheld"
CHURCH_SHARE = "Church's Share"
SHOWN_ONLY = "Shown Only"
KINDS = (PAY, WITHHELD, CHURCH_SHARE, SHOWN_ONLY)
# What the church pays, and what it hands on to somebody else than the worker.
COST_KINDS = (PAY, CHURCH_SHARE)
OWED_KINDS = (WITHHELD, CHURCH_SHARE)


def round_amount(amount: float) -> float:
	"""*amount* in the precision of a pay slip line."""
	return flt(amount, frappe.get_precision("Cit Pay Slip Line", "amount"))


def get_sum(lines: Iterable, *kinds: str) -> float:
	"""What the *lines* of these *kinds* add up to."""
	return round_amount(sum(flt(line.amount) for line in lines if line.kind in kinds))


def clean_text(text: str | None) -> str:
	"""*text* with single spaces, so that two spellings of one item or payee do not count twice."""
	return " ".join((text or "").split())


def get_owed(slips: Iterable[Document]) -> dict[str, float]:
	"""{who gets it: amount} of the withheld money and the church's share, by payee, in the order of the slips.

	Two spellings that differ only in capitals are one payee. Lines without an Owed To are already paid.
	"""
	names, amounts = {}, {}
	for line in (line for slip in slips for line in slip.lines if line.kind in OWED_KINDS):
		payee = clean_text(line.owed_to)
		if not payee:
			continue
		key = payee.casefold()
		names.setdefault(key, payee)
		amounts[key] = amounts.get(key, 0) + flt(line.amount)
	return {name: round_amount(amounts[key]) for key, name in names.items()}


def get_already_paid(slips: Iterable[Document]) -> float:
	"""The withheld money and the church's share without an Owed To, which the payroll company already took."""
	lines = [line for slip in slips for line in slip.lines if not clean_text(line.owed_to)]
	return get_sum(lines, *OWED_KINDS)
