# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Social Security and Medicare of staff who are not ministers: IRS Publication 15, and 26 U.S.C. 3121(a)(16).

Both depend on the pay of the whole calendar year. A church owes none for somebody whom it pays less than $100 in the
year, and Social Security stops at the wage base of the year. So a payday is taxed on what the year comes to with it,
less what the paydays before it already counted for.
"""

from collections.abc import Iterable
from datetime import date
from decimal import Decimal

import frappe
from frappe.model.document import Document
from frappe.utils import flt, getdate

from churchit.cit_payroll.lines import OWED_KINDS
from churchit.cit_payroll_us.doctype.cit_us_tax_answers.cit_us_tax_answers import (
	OTHER_STAFF,
	US_TAX_ANSWERS,
)
from churchit.cit_payroll_us.items import IRS, ITEMS, MEDICARE, SOCIAL_SECURITY
from churchit.cit_payroll_us.withholding import round_to_cent, to_decimal

# What the worker pays, and the church pays the same again.
PERCENTS = {SOCIAL_SECURITY: Decimal("6.2"), MEDICARE: Decimal("1.45")}
LOWEST_YEARLY_PAY = 100
# Above it the worker owes Additional Medicare Tax, which Churchit does not work out.
HIGHEST_YEARLY_PAY = 200_000


def get_bases(pay_before: Decimal, pay: Decimal, wage_base: Decimal) -> dict[str, Decimal]:
	"""{tax: the part of *pay* that it is taken from}, after *pay_before* on the other paydays of the year."""

	def get_taxed(yearly_pay: Decimal) -> Decimal:
		return yearly_pay if yearly_pay >= LOWEST_YEARLY_PAY else Decimal(0)

	before, after = get_taxed(pay_before), get_taxed(pay_before + pay)
	return {SOCIAL_SECURITY: min(after, wage_base) - min(before, wage_base), MEDICARE: after - before}


def get_tax_lines(pay_before: float, pay: float, wage_base: float) -> list[dict]:
	"""The worker's part and the church's part of both taxes on *pay*. Pay that is taken back takes its taxes back."""
	bases = get_bases(*map(to_decimal, (pay_before, pay, wage_base)))
	return [
		{
			"item": item,
			"kind": kind,
			"amount": float(round_to_cent(base * PERCENTS[item] / 100)),
			"taxable_base": float(base),
			"owed_to": IRS,
		}
		for kind in OWED_KINDS
		for item, base in bases.items()
		if base
	]


def add_up_pay(lines: Iterable) -> float:
	"""The pay of *lines* that both taxes are taken from."""
	return sum(
		flt(line.get("amount")) * ITEMS[line.get("item")].social_security
		for line in lines
		if line.get("item") in ITEMS
	)


def get_pay_before(worker: Document, slip: Document) -> float:
	"""The pay on *worker*'s other final pay slips in the calendar year of *slip* that both taxes were taken from, or
	would have been above $100. Pay for the work of a minister is none of it."""
	payday = getdate(slip.payday)
	# church-scope: the slips and the answers of one worker, whom the caller has checked
	slips = frappe.get_all(
		"Cit Pay Slip",
		filters={
			"worker": worker.name,
			"employer": worker.employer,
			"docstatus": 1,
			"payday": ("between", (date(payday.year, 1, 1), date(payday.year, 12, 31))),
			"name": ("!=", slip.name or ""),
		},
		fields=["name", "payday"],
	)
	if not slips:
		return 0
	answers = frappe.get_all(
		US_TAX_ANSWERS,
		filters={"worker": worker.name},
		fields=["from_date", "kind", "is_rare_case"],
		order_by="from_date desc",
	)
	lines = {slip.name: [] for slip in slips}
	for line in frappe.get_all(
		"Cit Pay Slip Line",
		filters={"parenttype": "Cit Pay Slip", "parent": ("in", list(lines))},
		fields=["parent", "item", "amount"],
	):
		lines[line.parent].append(line)
	return sum(add_up_pay(lines[slip.name]) for slip in slips if is_taxed(slip, lines[slip.name], answers))


def is_taxed(slip: frappe._dict, lines: list[frappe._dict], answers: list[frappe._dict]) -> bool:
	"""True when both taxes count for the final *slip*: it has one of them, or the newest of the worker's *answers* on
	its payday say so."""
	if any(line.item in PERCENTS and line.amount for line in lines):
		return True
	answer = next((row for row in answers if row.from_date <= slip.payday), None)
	return bool(answer) and answer.kind == OTHER_STAFF and not answer.is_rare_case
