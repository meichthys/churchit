# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The window that adds a worker in the United States: the worker and their tax answers, saved together.

`add_worker.js` takes the questions from the two doctypes, so a label or a rule has one place.
"""

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt, get_last_day, getdate

from churchit.cit_payroll.doctype.cit_payroll_worker.cit_payroll_worker import ADDRESS_FIELDS
from churchit.cit_payroll.lines import PAY, WITHHELD
from churchit.cit_payroll.packs import RecordOnly, get_pack
from churchit.cit_payroll.periods import REGULAR, get_first_period
from churchit.cit_payroll.regular_pay import get_hourly_rows
from churchit.cit_payroll.run_view import get_withheld_parts
from churchit.cit_payroll_us.doctype.cit_us_tax_answers.cit_us_tax_answers import (
	MINISTER,
	OTHER_STAFF,
	US_TAX_ANSWERS,
	CitUSTaxAnswers,
)
from churchit.cit_payroll_us.items import OVERTIME
from churchit.cit_payroll_us.pack import UnitedStates

WORKER = "Cit Payroll Worker"
WORKER_FIELDS = ("employer", "legal_name", "tax_id_ending", "pay_frequency", "start_date", *ADDRESS_FIELDS)
PAY_FIELDS = ("item", "amount", "rate", "owed_to", "approved_on")
# What the server sets itself.
NOT_ASKED = ("worker", "worker_name", "church", "from_date")
# The hours of the payday that the window shows for a worker who is paid by the hour.
EXAMPLE_HOURS = 40


@frappe.whitelist(methods=["GET"])
def get_choices(employer: str) -> dict:
	"""What the window offers for *employer*, for each kind of worker. Reads only.

	That is the pay items, and `by_hand` for a kind whose tax somebody types."""
	frappe.has_permission("Cit Payroll Employer", "read", employer, throw=True)
	pack = get_us_pack(employer)
	answers = {kind: frappe.new_doc(US_TAX_ANSWERS, kind=kind) for kind in (MINISTER, OTHER_STAFF)}
	return {
		"items": {
			**{kind: list(pack.get_items_for(answer)) for kind, answer in answers.items()},
			"by_hand": list(pack.get_items_for(None)),
		},
		"has_opted_out": pack.has_opted_out,
	}


@frappe.whitelist(methods=["POST"])
def add_worker(values: str | dict) -> dict:
	"""Add a worker with their tax answers, both or neither. Changes data.

	*values* are the fields of the two records, and `regular_pay`."""
	worker, answers = make_records(frappe._dict(frappe.parse_json(values)))
	worker.insert()
	answers.worker = worker.name
	answers.insert()
	return {"name": worker.name, "report_by": get_report_day(worker)}


@frappe.whitelist(methods=["GET"])
def preview_worker(values: str | dict) -> dict:
	"""What each payday of a worker with these *values* would be. Reads only."""
	values = frappe._dict(frappe.parse_json(values))
	frappe.has_permission(WORKER, "create", throw=True)
	frappe.has_permission("Cit Payroll Employer", "read", values.employer, throw=True)
	worker, answers = make_records(values)
	if not answers.is_calculated:
		return {
			"note": _(
				"Churchit works out no tax for this worker. You type each amount and who it is owed to on the pay run."
			)
		}
	if not answers.has_the_whole_w4:
		return {"note": _("Fill in the Form W-4 to see the tax.")}

	pack = get_pack(worker.employer)
	worker.flags.us_tax_answers = answers
	slip = make_slip(worker, pack)
	return {
		"hours": sum(flt(line.hours) for line in slip.lines),
		# The amounts that somebody types on each payday, by the label of their column.
		"typed": [_(line.item) for line in slip.lines if line.is_typed and not line.hours],
		"church_share": slip.church_share,
		"withheld_columns": [label for label, _items in pack.withheld_columns],
		"withheld_parts": get_withheld_parts(slip, pack),
		"gross_pay": slip.gross_pay,
		"take_home_pay": slip.take_home_pay,
		"reasons": pack.get_reasons(slip, worker) if slip.lines else [],
		"problems": [problem.message for problem in pack.get_problems(slip, worker) if problem.is_stop],
	}


def make_records(values: frappe._dict) -> tuple[Document, CitUSTaxAnswers]:
	"""The worker and the tax answers that *values* describe, not saved. Everything counts from the start date."""
	pack = get_us_pack(values.employer)
	worker = frappe.new_doc(WORKER)
	worker.update({field: values.get(field) for field in WORKER_FIELDS})

	answers = frappe.new_doc(US_TAX_ANSWERS)
	asked = [df.fieldname for df in answers.meta.fields if df.fieldname not in NOT_ASKED]
	answers.update({field: values[field] for field in asked if field in values})
	answers.from_date = worker.start_date

	kinds = pack.get_items_for(answers)
	for row in values.regular_pay or []:
		if row.get("item") not in kinds:
			frappe.throw(_("Choose each pay item from the list."))
		line = {field: row.get(field) for field in PAY_FIELDS}
		line.update({"kind": kinds[row["item"]][0], "from_date": worker.start_date})
		worker.append("regular_pay", line)
	return worker, answers


def get_us_pack(employer: str) -> UnitedStates:
	pack = get_pack(employer)
	if not isinstance(pack, UnitedStates):
		frappe.throw(
			_("Churchit does not work out the tax for this employer. Add the worker on the full form.")
		)
	return pack


def make_slip(worker: Document, pack: RecordOnly) -> Document:
	"""The pay slip of *worker* for the last day of this month, or of the month that they start in. Not saved.

	Pay by the hour counts for `EXAMPLE_HOURS`, and what somebody types on each payday is 0."""
	payday = getdate(get_last_day(max(getdate(), getdate(worker.start_date))))
	period_from, _period_to = get_first_period(worker.pay_frequency, payday)
	slip = frappe.new_doc(
		"Cit Pay Slip",
		payday=payday,
		run_type=REGULAR,
		pay_frequency=worker.pay_frequency,
		period_from=period_from,
		period_to=payday,
	)
	hourly = list(get_hourly_rows(worker, payday))
	if hourly and not any(row.kind == PAY and flt(row.amount) for row in worker.regular_pay):
		slip.append(
			"lines",
			{
				"item": min(hourly, key=lambda item: item == OVERTIME),
				"kind": PAY,
				"hours": EXAMPLE_HOURS,
				"is_typed": 1,
			},
		)
		for asked in pack.get_asked_amounts(slip, worker):
			slip.append("lines", {"item": asked.item, "kind": WITHHELD, "amount": 0, "is_typed": 1})
	slip.set("lines", pack.get_lines(slip, worker))
	slip.set_totals()
	return slip


def get_report_day(worker: Document) -> str | None:
	"""The day by which the state wants to hear of the new *worker*, if that is on the Payments and Forms list."""
	key = get_pack(worker.employer).get_forms_of_worker(worker)[0].key
	# church-scope: the forms of the employer of a worker whom the caller just added
	return frappe.db.get_value(
		"Cit Payroll Due Item", {"employer": worker.employer, "form_key": key, "docstatus": 0}, "due_date"
	)
