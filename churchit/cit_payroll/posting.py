# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""What a pay run takes out of the funds: one Expense for each expense type, with no names in it.

An Expense holds the pay and the church's share. The withheld part of the pay leaves the funds with it on
payday, although it is sent later, so a fund never shows money that belongs to a tax office. Paying it later
posts nothing (`due_items`).
"""

from collections.abc import Iterable
from datetime import datetime, time

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt, getdate, now_datetime

from churchit.church_scope import refuse_another_churches_record
from churchit.cit_finances.doctype.cit_fund.cit_fund import warn_of_negative_balance
from churchit.cit_payroll.lines import CHURCH_SHARE, COST_KINDS, round_amount
from churchit.cit_payroll.periods import OPENING, REGULAR
from churchit.utils import get_dated_title

EXPENSE = "Cit Expense"


def refuse_another_churches_funds(doc: Document, expense_types: Iterable[str | None]) -> None:
	"""Refuse *doc* when one of its *expense_types* takes the money from another church's fund."""
	for expense_type in filter(None, set(expense_types)):
		fund = frappe.db.get_value("Cit Expense Type", expense_type, "fund")
		refuse_another_churches_record(doc, "Cit Fund", fund)


def get_expense_type(line: Document, employer: Document) -> str | None:
	"""The expense type that pays for *line*: its own, else the employer's one for its kind."""
	if line.kind not in COST_KINDS:
		return None
	default = employer.share_expense_type if line.kind == CHURCH_SHARE else employer.pay_expense_type
	return line.expense_type or default


def get_costs(slips: list[Document], employer: Document) -> dict[str, float]:
	"""{expense type: what the *slips* cost}, in the order of the slips. A type that comes to zero is left out."""
	costs = {}
	for line in (line for slip in slips for line in slip.lines if line.kind in COST_KINDS):
		expense_type = get_expense_type(line, employer)
		costs[expense_type] = costs.get(expense_type, 0) + flt(line.amount)
	return {expense_type: round_amount(cost) for expense_type, cost in costs.items() if round_amount(cost)}


def get_total_cost(slips: list[Document]) -> float:
	"""What the *slips* take out of the funds: all pay and the church's share."""
	return round_amount(sum(flt(slip.gross_pay) + flt(slip.church_share) for slip in slips))


def post_expenses(run: Document, slips: list[Document], employer: Document) -> None:
	"""Take the cost of *run* out of the funds, in fund name order, so that two runs cannot block each other.
	Warn once for each fund that is below zero after it."""
	if run.run_type == OPENING:
		return
	expenses = [new_expense(run, *cost) for cost in get_costs(slips, employer).items()]
	for expense in sorted(expenses, key=lambda expense: (expense.associated_fund or "", expense.type)):
		expense.insert(ignore_permissions=True)
		expense.submit()

	for fund in dict.fromkeys(expense.associated_fund for expense in expenses):
		warn_of_negative_balance(fund, _("The {0} fund balance is now {1}."))


def new_expense(run: Document, expense_type: str, amount: float) -> Document:
	"""The unsaved Expense of *run* for one expense type. The Expenses form shows it to people who may not see
	pay, so it names nobody."""
	expense = frappe.new_doc(EXPENSE)
	what = _("Payroll") if run.run_type == REGULAR else _("Payroll Correction")
	expense.update(
		{
			"title": get_dated_title(what, run.payday),
			"date": get_posting_time(run),
			"type": expense_type,
			"associated_fund": frappe.db.get_value("Cit Expense Type", expense_type, "fund"),
			"amount": amount,
			"church": run.church,
			"pay_run": run.name,
		}
	)
	expense.flags.from_pay_run = True
	return expense


def get_posting_time(run: Document) -> datetime:
	"""Noon of the payday, so that it is the same day in every time zone nearby. A Correction run counts on an
	earlier payday, but its money moves today."""
	return datetime.combine(getdate(run.payday), time(12)) if run.run_type == REGULAR else now_datetime()


def cancel_expenses(run: Document) -> None:
	"""Put the money of *run* back into the funds, in fund name order."""
	# church-scope: the expenses that this run made; the caller has checked the right to cancel the run
	names = frappe.get_all(
		EXPENSE, filters={"pay_run": run.name, "docstatus": 1}, order_by="associated_fund, type", pluck="name"
	)
	for name in names:
		expense = frappe.get_doc(EXPENSE, name)
		expense.flags.from_pay_run = True
		expense.flags.ignore_permissions = True
		expense.cancel()


def get_expenses(run: Document, slips: list[Document], employer: Document) -> list[dict]:
	"""The rows of the funds table of *run*: expense type, the fund's name and amount. A submitted or canceled run
	shows the Expenses that it made, a draft the ones it would make."""
	if run.run_type == OPENING:
		return []
	if run.docstatus:
		# church-scope: the expenses that this run made; the caller has checked the right to read the run
		rows = frappe.get_all(
			EXPENSE,
			filters={"pay_run": run.name, "docstatus": run.docstatus},
			fields=["type", "associated_fund", "amount"],
		)
	else:
		rows = [
			frappe._dict(
				type=expense_type,
				associated_fund=frappe.db.get_value("Cit Expense Type", expense_type, "fund"),
				amount=amount,
			)
			for expense_type, amount in get_costs(slips, employer).items()
		]
	return [
		{
			"expense_type": row.type,
			"fund": frappe.db.get_value("Cit Fund", row.associated_fund, "fund"),
			"amount": row.amount,
		}
		# the largest first, so that a draft and the run that it becomes list them alike
		for row in sorted(rows, key=lambda row: (-abs(row.amount), row.type))
	]
