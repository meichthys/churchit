# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Social Security and Medicare of staff who are not ministers: IRS Publication 15, and 26 U.S.C. 3121(a)(16).

Both depend on the pay of the whole calendar year. A church owes none for somebody whom it pays less than $100 in the
year, and Social Security stops at the wage base of the year. So a payday is taxed on what the year comes to with it,
less what both were already taken from. A payday that left them out, such as a Correction, is made up for that way.
"""

from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

import frappe
from frappe.model.document import Document
from frappe.utils import flt, getdate

from churchit.cit_payroll.lines import OWED_KINDS, PAY, WITHHELD, round_amount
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
# A payroll company can round a tax another way.
ROUNDED_OFF = 0.011


@dataclass
class EarlierPay:
	"""The pay on a worker's other final pay slips of a calendar year that both taxes count."""

	total: float = 0
	# {tax: the part of the total that it was already taken from}
	taxed: dict[str, float] = field(default_factory=lambda: dict.fromkeys(PERCENTS, 0))
	# The first payday with pay that shows neither tax, from before Churchit worked out this worker's tax.
	unclear_since: date | None = None

	def add(self, pay: float, taxed: dict[str, float]) -> None:
		self.total = round_amount(self.total + pay)
		for tax, base in taxed.items():
			self.taxed[tax] = round_amount(self.taxed[tax] + base)


def get_bases(earlier: EarlierPay, pay: float, wage_base: float) -> dict[str, float]:
	"""{tax: the pay that it is taken from now}: *pay*, and what an *earlier* payday of the year left out."""
	yearly_pay = round_amount(earlier.total + pay)
	if yearly_pay < LOWEST_YEARLY_PAY:
		yearly_pay = 0
	return {
		SOCIAL_SECURITY: round_amount(
			min(yearly_pay, wage_base) - min(earlier.taxed[SOCIAL_SECURITY], wage_base)
		),
		MEDICARE: round_amount(yearly_pay - earlier.taxed[MEDICARE]),
	}


def get_tax_lines(earlier: EarlierPay, pay: float, wage_base: float) -> list[dict]:
	"""The worker's part and the church's part of both taxes on *pay*. Pay that is taken back takes its taxes back."""
	return [
		{
			"item": item,
			"kind": kind,
			"amount": get_tax(item, base),
			"taxable_base": base,
			"owed_to": IRS,
		}
		for kind in OWED_KINDS
		for item, base in get_bases(earlier, pay, wage_base).items()
		if base
	]


def get_tax(item: str, base: float) -> float:
	return float(round_to_cent(to_decimal(base) * PERCENTS[item] / 100))


def add_up_pay(lines: Iterable) -> float:
	"""The pay of *lines* that both taxes are taken from. Pay with a name that is not a pay item, from before the
	employer chose Calculate, says nothing about the taxes. There the tax beside it does, or else all of it counts."""
	lines = list(lines)
	pay = sum(
		flt(line.get("amount")) * ITEMS[line.get("item")].social_security
		for line in lines
		if line.get("item") in ITEMS
	)
	unknown = sum(
		flt(line.get("amount")) for line in lines if line.get("kind") == PAY and line.get("item") not in ITEMS
	)
	if unknown:
		taxes = {line.get("item"): flt(line.get("amount")) for line in get_taxes(lines)}
		item = next((tax for tax in (MEDICARE, SOCIAL_SECURITY) if tax in taxes), None)
		return get_base_of(item, taxes[item]) if item else round_amount(pay + unknown)
	return round_amount(pay)


def get_taxes(lines: Iterable) -> list:
	"""The worker's part of both taxes on *lines*."""
	return [
		line
		for line in lines
		if line.get("item") in PERCENTS and line.get("kind") == WITHHELD and flt(line.get("amount"))
	]


def get_base_of(item: str, tax: float) -> float:
	return round_amount(tax * 100 / float(PERCENTS[item]))


def get_taxed(lines: Iterable) -> dict[str, float]:
	"""{tax: the pay that it was taken from} on the *lines* of a final slip. A tax that somebody typed was taken from the
	pay beside it, unless the amount says something else."""
	lines = list(lines)
	pay, bases = add_up_pay(lines), {}
	for line in get_taxes(lines):
		item, amount = line.get("item"), flt(line.get("amount"))
		base = flt(line.get("taxable_base"))
		if not base:
			is_on_pay = abs(get_tax(item, pay) - amount) <= ROUNDED_OFF
			base = pay if is_on_pay else get_base_of(item, amount)
		bases[item] = round_amount(bases.get(item, 0) + base)
	return bases


def get_earlier_pay(worker: Document, slip: Document) -> EarlierPay:
	"""What *worker* got on the other final pay slips in the calendar year of *slip*. The pay of a minister, and of
	somebody whose tax the treasurer types, counts only where one of the taxes was taken from it."""
	earlier, unclear = EarlierPay(), []
	answers = get_kinds_of_answers(worker)
	for other in get_other_slips(worker, slip):
		pay, taxed = add_up_pay(other.lines), get_taxed(other.lines)
		answer = next((row for row in answers if row.from_date <= other.payday), None)
		if not taxed and not answer:
			unclear.append((other.payday, pay))
		elif taxed or (answer.kind == OTHER_STAFF and not answer.is_rare_case):
			earlier.add(pay, taxed)

	pay = round_amount(sum(pay for _payday, pay in unclear))
	# Below the limit the church rightly took none. Above it, somebody else worked it out under another name.
	is_taxed = pay >= LOWEST_YEARLY_PAY
	earlier.add(pay, dict.fromkeys(PERCENTS, pay) if is_taxed else {})
	if is_taxed:
		earlier.unclear_since = min(payday for payday, _pay in unclear)
	return earlier


def get_other_slips(worker: Document, slip: Document) -> list[frappe._dict]:
	"""The other final slips of *worker* in the calendar year of *slip*, each with its `lines`."""
	year = getdate(slip.payday).year
	# church-scope: the slips of one worker, whom the caller has checked
	slips = frappe.get_all(
		"Cit Pay Slip",
		filters={
			"worker": worker.name,
			"employer": worker.employer,
			"docstatus": 1,
			"payday": ("between", (date(year, 1, 1), date(year, 12, 31))),
			"name": ("!=", slip.name or ""),
		},
		fields=["name", "payday"],
	)
	lines = {slip.name: [] for slip in slips}
	if slips:
		for line in frappe.get_all(
			"Cit Pay Slip Line",
			filters={"parenttype": "Cit Pay Slip", "parent": ("in", list(lines))},
			fields=["parent", "item", "kind", "amount", "taxable_base"],
		):
			lines[line.parent].append(line)
	return [frappe._dict(payday=slip.payday, lines=lines[slip.name]) for slip in slips]


def get_kinds_of_answers(worker: Document) -> list[frappe._dict]:
	# church-scope: the answers of one worker, whom the caller has checked
	return frappe.get_all(
		US_TAX_ANSWERS,
		filters={"worker": worker.name},
		fields=["from_date", "kind", "is_rare_case"],
		order_by="from_date desc",
	)
