# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The "This Year" column of a printed pay slip, added up from the worker's pay slips each time."""

import frappe
from frappe.model.document import Document
from frappe.utils import flt, getdate
from pypika import Order

from churchit.cit_payroll.lines import clean_text
from churchit.cit_payroll.packs import get_pack

CORRECTION = "Correction"


def get_item_key(line) -> tuple[str, str]:
	"""What makes *line* the same item as another: its kind and its name, whatever the capitals and the Owed To."""
	return line.kind, clean_text(line.item).casefold()


def get_year_lines(slip: Document) -> list[frappe._dict]:
	"""The items that the worker of *slip* got since the tax year started, those of this payday first.

	`amount` is the amount of this payday, None for an item that is not on it. `year_amount` counts up to it. `hours`
	are those of this payday that were paid at `rate`, which came to `hourly_amount`.
	"""
	# The print page sends the slip itself, so its worker is only what the browser says.
	frappe.has_permission("Cit Payroll Worker", "read", slip.worker, throw=True)
	rows = {}
	for line in sorted(get_lines_of_the_year(slip), key=lambda line: line.parent != slip.name):
		new = frappe._dict(item=clean_text(line.item), kind=line.kind, amount=None, year_amount=0)
		row = rows.setdefault(get_item_key(line), new)
		row.year_amount += flt(line.amount)
		if line.parent == slip.name:
			row.amount = flt(row.amount) + flt(line.amount)
			if line.hours:
				row.update({"hours": line.hours, "rate": line.rate, "hourly_amount": line.amount})
	return list(rows.values())


def get_lines_of_the_year(slip: Document) -> list[frappe._dict]:
	"""The lines of the final pay slips that *slip*'s worker got from its employer in this tax year up to its
	payday, newest first. A Correction that was made later for the same payday counts from its own slip on, so
	the slip that it puts right prints the same totals again."""
	# church-scope: the slips of one worker, whom the caller has checked
	Slip = frappe.qb.DocType("Cit Pay Slip")
	Line = frappe.qb.DocType("Cit Pay Slip Line")
	payday = getdate(slip.payday)
	return (
		frappe.qb.from_(Slip)
		.join(Line)
		.on((Line.parent == Slip.name) & (Line.parenttype == "Cit Pay Slip"))
		.select(Line.parent, Line.item, Line.kind, Line.amount, Line.hours, Line.rate)
		.where((Slip.worker == slip.worker) & (Slip.employer == slip.employer) & (Slip.docstatus == 1))
		.where(Slip.payday[get_pack(slip.employer).get_year_start(payday) : payday])
		.where((Slip.payday < payday) | (Slip.run_type != CORRECTION) | (Slip.creation <= slip.creation))
		.orderby(Slip.payday, Slip.creation, order=Order.desc)
		.orderby(Line.idx)
		.run(as_dict=True)
	)
