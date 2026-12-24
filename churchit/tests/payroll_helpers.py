# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Employers, workers and pay runs for the payroll tests.

A line is a tuple of (item, kind, amount) or (item, kind, amount, owed to). Nothing here turns payroll on: the
box decides who gets a payroll role and what the dock shows, never whether a pay run works.
"""

import frappe
from frappe.model.document import Document

from churchit.cit_payroll.run_view import get_run_view
from churchit.cit_payroll.slip_window import get_pay_slip, save_pay_slip
from churchit.tests.helpers import ensure

WAGES = ("Wages", "Pay", 1000)
INCOME_TAX = ("Income Tax", "Withheld", 200, "Tax Office")
PENSION = ("Pension", "Church's Share", 50, "Pension Fund")


def make_employer(legal_name: str = "_Test Payroll Church", church: str | None = None, **values) -> Document:
	"""An employer whose pay and church's share come from one fund, with an expense type for each."""
	fund = ensure(
		"Cit Fund",
		{"fund": f"{legal_name} Fund"},
		{"fund": f"{legal_name} Fund", "church": church, "is_shared": 0 if church else 1},
	)
	pay_type, share_type = (
		ensure("Cit Expense Type", {"type": name}, {"type": name, "fund": fund})
		for name in (f"{legal_name} Wages", f"{legal_name} Payroll Taxes")
	)
	return frappe.get_doc(
		{
			"doctype": "Cit Payroll Employer",
			"legal_name": legal_name,
			"church": church,
			"country": "New Zealand",
			"pay_expense_type": pay_type,
			"share_expense_type": share_type,
			**values,
		}
	).insert(ignore_permissions=True)


def make_worker(
	employer: Document, legal_name: str = "_Test Worker", *regular_pay: tuple, **values
) -> Document:
	"""A monthly worker of *employer* since 2025, whose *regular_pay* lines count from their first day."""
	worker = frappe.get_doc(
		{
			"doctype": "Cit Payroll Worker",
			"legal_name": legal_name,
			"employer": employer.name,
			"pay_frequency": "Monthly",
			"start_date": "2025-01-01",
			**values,
		}
	)
	for line in regular_pay:
		worker.append("regular_pay", {**as_line(line), "from_date": worker.start_date})
	return worker.insert(ignore_permissions=True)


def make_run(employer: Document, payday: str, run_type: str = "Regular") -> Document:
	"""A draft pay run of *employer*."""
	return frappe.get_doc(
		{"doctype": "Cit Pay Run", "employer": employer.name, "payday": payday, "run_type": run_type}
	).insert(ignore_permissions=True)


def type_amounts(run: Document, worker: Document, *lines: tuple, **values) -> None:
	"""Type *lines* on the slip of *worker* in the draft *run*, the way its window does. *values* changes what
	else the window sends, such as `use_every_payday`."""
	window = get_pay_slip(run.name, worker.name)
	sent = {field: window[field] for field in ("period_from", "period_to", "no_regular_pay", "version")}
	save_pay_slip(run.name, worker.name, {**sent, "lines": [as_line(line) for line in lines], **values})


def submit_run(run: Document) -> Document:
	"""Submit *run* the way its form does: as it is now, with the amounts that the form shows."""
	run = frappe.get_doc("Cit Pay Run", run.name)
	run.fingerprint = get_run_view(run)["fingerprint"]
	run.submit()
	return run


def pay(worker: Document, payday: str, *lines: tuple, run_type: str = "Regular", **values) -> Document:
	"""A submitted run that pays *worker* these typed *lines*, or their regular pay when there are none. *values*
	changes what else the window sends."""
	run = make_run(frappe.get_doc("Cit Payroll Employer", worker.employer), payday, run_type)
	if lines or values:
		type_amounts(run, worker, *lines, **values)
	return submit_run(run)


def get_slip(run: Document, worker: Document) -> Document:
	"""The stored pay slip of *worker* on *run*."""
	return frappe.get_doc("Cit Pay Slip", {"pay_run": run.name, "worker": worker.name})


def get_balance(employer: Document) -> float:
	"""The balance of the fund that `make_employer` made for *employer*."""
	return frappe.db.get_value("Cit Fund", {"fund": f"{employer.legal_name} Fund"}, "balance")


def as_line(line: tuple) -> dict:
	return dict(zip(("item", "kind", "amount", "owed_to"), line, strict=False))


def make_answers(worker: Document, from_date: str | None = None, **values) -> Document:
	"""The US tax answers of *worker*, a married pastor who asked for the withholding of $850 more each payday."""
	return frappe.get_doc(
		{
			"doctype": "Cit US Tax Answers",
			"worker": worker.name,
			"from_date": from_date or worker.start_date,
			"kind": "Pastor or Other Minister",
			"decided_by": "Elders' meeting",
			"decided_on": "2024-12-14",
			"withhold_federal_tax": 1,
			"no_state_tax": 1,
			"w4_signed_on": "2024-12-28",
			"filing_status": "Married Filing Jointly or Qualifying Surviving Spouse",
			"extra_withholding": 850,
			**values,
		}
	).insert(ignore_permissions=True)
