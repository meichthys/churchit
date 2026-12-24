# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""What the Pay Run form shows: the workers with their sums, what stops the run, the money and the next steps.

The form gets it with the run itself (`onload`), so its permission check is the run's own. The amounts are plain
numbers and the dates plain dates. The form's script writes them in the user's format.
"""

import frappe
from frappe.model.document import Document
from frappe.utils import flt, getdate, sha256_hash
from frappe.utils.pdf import get_wkhtmltopdf_version

from churchit.cit_payroll.due_items import get_items
from churchit.cit_payroll.lines import get_already_paid, get_owed, round_amount
from churchit.cit_payroll.packs import RecordOnly, get_pack
from churchit.cit_payroll.periods import OPENING, REGULAR
from churchit.cit_payroll.posting import get_costs, get_expenses, get_total_cost
from churchit.cit_payroll.roster import Roster, get_stored_slips

SUMS = ("gross_pay", "withheld", "take_home_pay", "church_share")
# Where the lines of a slip come from, for the last column of the workers table.
EVERY_PAYDAY, THIS_PAYDAY, NOT_TYPED, SKIPPED = "every_payday", "this_payday", "not_typed", "skipped"


def get_run_view(run: Document) -> dict:
	"""Everything the form of *run* shows below its fields."""
	employer = frappe.get_doc("Cit Payroll Employer", run.employer)
	roster = Roster(run)
	slips = get_stored_slips(run) if run.docstatus else roster.get_slips()
	problems = [] if run.docstatus else get_problems(slips, get_pack(employer))
	is_paid = any(slip.lines for slip in slips)
	return {
		"calculation": employer.calculation,
		"previous_payday": get_previous_payday(run),
		"workers": [get_worker_row(slip) for slip in slips],
		"totals": {field: round_amount(sum(flt(slip.get(field)) for slip in slips)) for field in SUMS},
		"cost": 0 if run.run_type == OPENING else get_total_cost(slips),
		"fingerprint": None if run.docstatus else get_fingerprint(run, slips),
		"problems": problems,
		"can_submit": is_paid and not any(problem["is_stop"] for problem in problems),
		"not_listed": get_not_listed(roster, slips),
		"expenses": get_expenses(run, slips, employer),
		"owed": [{"owed_to": payee, "amount": amount} for payee, amount in get_owed(slips).items() if amount],
		"already_paid": get_already_paid(slips),
		"due_items": get_items(run) if run.docstatus == 1 else [],
		"can_cancel": run.docstatus == 1 and not run.get_cancel_refusal(),
		# None is Frappe's own choice, which prints an empty file on a server without wkhtmltopdf
		"pdf_generator": "chrome" if get_wkhtmltopdf_version() == "0" else None,
	}


def get_fingerprint(run: Document, slips: list[Document]) -> str:
	"""A short text that changes with the days, the amounts, the funds and the money owed of the draft *slips*."""
	costs = get_costs(slips, frappe.get_doc("Cit Payroll Employer", run.employer))
	funds = [frappe.db.get_value("Cit Expense Type", expense_type, "fund") for expense_type in costs]
	shown = [get_worker_row(slip) for slip in slips], costs, funds, get_owed(slips)
	return sha256_hash(frappe.as_json(shown))


def get_problems(slips: list[Document], pack: RecordOnly) -> list[dict]:
	"""What stops the draft *slips* and what the treasurer should know about them, each with the worker."""
	return [
		{
			"worker": slip.worker,
			"worker_name": slip.worker_name,
			"message": problem.message,
			"is_stop": problem.is_stop,
			"can_mark_as_checked": problem.can_mark_as_checked,
			"needs_tax_table": problem.needs_tax_table,
			"route": problem.route,
			"button": problem.button,
		}
		for slip in slips
		for problem in pack.get_problems(slip, slip.flags.worker)
	]


def get_worker_row(slip: Document) -> dict:
	"""One row of the workers table."""
	fields = ("worker", "worker_name", "period_from", "period_to", "check_number", *SUMS)
	return {
		**{field: slip.get(field) for field in fields},
		"slip": None if slip.is_new() else slip.name,
		"lines_from": get_lines_from(slip),
	}


def get_lines_from(slip: Document) -> str:
	"""Where the lines of *slip* come from: regular pay, this payday only, or nowhere yet."""
	if not slip.lines:
		return SKIPPED if slip.no_regular_pay else NOT_TYPED
	return THIS_PAYDAY if any(line.is_typed for line in slip.lines) else EVERY_PAYDAY


def get_not_listed(roster: Roster, slips: list[Document]) -> list[dict]:
	"""The workers that the treasurer can add to the draft run of *roster*."""
	if roster.run.docstatus:
		return []
	return [
		{"worker": worker.name, "worker_name": worker.legal_name, "pay_frequency": worker.pay_frequency}
		for worker in roster.get_workers_to_offer(slips)
	]


def get_previous_payday(run: Document):
	"""The payday of the employer's submitted Regular run before *run*, or None."""
	# church-scope: the paydays of the run's own employer
	return frappe.db.get_value(
		"Cit Pay Run",
		{
			"employer": run.employer,
			"run_type": REGULAR,
			"docstatus": 1,
			"payday": ("<", getdate(run.payday)),
			"name": ("!=", run.name),
		},
		"payday",
		order_by="payday desc",
	)
