# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Which slips of a pay run settle their period. The submit decides it once, so nothing that somebody changes on a
worker later brings a period back or hides one.

Regular pay settles its period on any day. Other pay, such as sick pay or a gift, does so only on the usual payday of
the period, and No Regular Pay This Time on that day or later. After an extra run before it, the worker still waits
for the regular pay. Where nobody can tell, the period stays open, because somebody who is listed once too often is
easier to notice than somebody who is missing.
"""

import re

import frappe
from frappe.model.document import Document
from frappe.utils import flt, getdate

from churchit.cit_payroll.lines import PAY
from churchit.cit_payroll.regular_pay import get_newest_rows
from churchit.cit_payroll.turns import Turns, get_employment


def mark_settled(slips: list[Document], turns: Turns) -> None:
	"""Set `settles_period` on all *slips* of the Regular run whose *turns* these are."""
	usual_paydays = {slip.worker: get_usual_payday(slip, turns) for slip in slips}
	has_regular_pay = {slip.worker: get_regular_pay(slip, turns) for slip in slips}

	for slip in slips:
		# Those who are paid on the same payday and go on working here show whether this run is that payday.
		others = [
			has_regular_pay[other.worker]
			for other in slips
			if usual_paydays[other.worker] == usual_paydays[slip.worker]
			and turns.get_pattern(other.flags.worker).paid
			and getdate(other.period_to) < get_employment(other.flags.worker)[1]
		]
		is_payday = others.count(True) - others.count(False)
		slip.settles_period = int(is_settled(slip, turns, has_regular_pay[slip.worker], is_payday))


def is_settled(slip: Document, turns: Turns, has_regular_pay: bool | None, is_payday: int) -> bool:
	"""True when *slip* settles its period. *has_regular_pay* is None when nobody can tell, and *is_payday* is above
	zero when more of those with the same payday got their regular pay than not."""
	worker = slip.flags.worker
	if has_regular_pay:
		return True
	if not turns.get_pattern(worker).paid:
		# No earlier payday shows when to expect the regular pay.
		return has_regular_pay is None
	usual_payday = get_usual_payday(slip, turns)
	if has_regular_pay is False and not slip.no_regular_pay:
		# On its own day it stands for the regular pay, like sick pay. On another day it is a gift or another extra.
		return turns.payday == usual_payday
	if turns.payday >= usual_payday:
		return True
	is_early = turns.has_come(worker, get_last_day(slip, turns))
	return is_early and (is_payday > 0 or (has_regular_pay is None and is_payday == 0))


def get_usual_payday(slip: Document, turns: Turns):
	"""The day that usually pays for the period of *slip*."""
	return turns.get_usual_payday(slip.flags.worker, get_last_day(slip, turns))


def get_last_day(slip: Document, turns: Turns):
	"""The last day of the whole period of *slip*, which can end earlier for somebody who left."""
	pattern = turns.get_pattern(slip.flags.worker)
	return pattern.get_end_from(getdate(slip.period_to))


def get_regular_pay(slip: Document, turns: Turns) -> bool | None:
	"""Whether *slip* holds the worker's regular pay. None when the pay has another name each time."""
	items = [get_words(line.item) for line in slip.lines if line.kind == PAY]
	if not items:
		return False
	rows = get_newest_rows(slip.flags.worker, getdate(slip.period_to)).values()
	usual = [get_words(row.item) for row in rows if row.kind == PAY and (flt(row.amount) or flt(row.rate))]
	usual = usual or get_typed_items(slip.worker, turns)
	return any(words <= item for words in usual for item in items) if usual else None


def get_typed_items(worker: str, turns: Turns) -> list[frozenset[str]]:
	"""The words that the pay of a *worker* without Regular Pay has in common on the last two paid slips: "wages" and
	"hours" for "Wages, 24 hours" and "Wages, 28 hours"."""
	names = [slip.name for slip in turns.slips if slip.worker == worker and not slip.no_regular_pay][:2]
	items = {name: [] for name in names}
	# church-scope: the lines of slips of one worker, whose church the caller has checked
	for line in frappe.get_all(
		"Cit Pay Slip Line", filters={"parent": ("in", names), "kind": PAY}, fields=["parent", "item"]
	):
		items[line.parent].append(get_words(line.item))
	if len(names) < 2:
		return [words for found in items.values() for words in found]
	newest, older = items.values()
	return [common for words in newest for other in older if (common := words & other)]


def get_words(item: str) -> frozenset[str]:
	"""The words of *item*, without numbers."""
	return frozenset(re.findall(r"[^\W\d_]+", (item or "").casefold()))
