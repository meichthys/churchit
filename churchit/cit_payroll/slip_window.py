# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The windows of the Pay Run form: one worker's pay slip, the check numbers and what a new run starts with.

Nobody may change a pay slip on its own. Each method here checks the right to the run, and the run then saves
the slip. Saving a slip also saves the run, so a run that somebody else still has open can't be submitted there
without the change.
"""

from dataclasses import asdict

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint, flt, getdate

from churchit.cit_payroll.doctype.cit_pay_run.cit_pay_run import refuse_old_reads, save_from_run
from churchit.cit_payroll.lines import COST_KINDS, KINDS, PAY, WITHHELD, clean_text
from churchit.cit_payroll.packs import RecordOnly
from churchit.cit_payroll.periods import REGULAR
from churchit.cit_payroll.regular_pay import (
	get_hourly_rows,
	get_key,
	get_newest_rows,
	is_regular_pay,
	keep_lines,
	mark_rows_as_checked,
)
from churchit.cit_payroll.roster import Roster
from churchit.cit_payroll.run_view import EVERY_PAYDAY, SUMS, get_lines_from
from churchit.cit_payroll.turns import get_suggested_payday

# The window that types every line has no column for the last three. It gives them back.
WINDOW_LINE_FIELDS = ("item", "amount", "kind", "owed_to", "approved_on", "note", "expense_type")
SHOWN_LINE_FIELDS = (*WINDOW_LINE_FIELDS, "hours", "rate")


@frappe.whitelist(methods=["GET"])
def get_new_run_values(employer: str | None = None) -> dict:
	"""The employer and the payday that a new pay run starts with. Reads only."""
	frappe.has_permission("Cit Pay Run", "create", throw=True)
	if employer:
		frappe.has_permission("Cit Payroll Employer", "read", employer, throw=True)
	else:
		employers = frappe.get_list("Cit Payroll Employer", limit=2, pluck="name")
		employer = employers[0] if len(employers) == 1 else None
	return {"employer": employer, "payday": get_suggested_payday(employer) if employer else None}


@frappe.whitelist(methods=["GET"])
def get_pay_slip(pay_run: str, worker: str) -> dict:
	"""What the window of one worker's pay slip on a run shows. Reads only."""
	run = frappe.get_doc("Cit Pay Run", pay_run)
	run.check_permission("read")
	worker_doc = get_worker(run, worker)
	roster = Roster(run)
	slip = roster.get_slip(worker_doc)
	if run.docstatus and slip.is_new():
		frappe.throw(_("{0} is not on this pay run.").format(worker_doc.legal_name), frappe.DoesNotExistError)

	can_edit = run.docstatus == 0 and frappe.has_permission("Cit Pay Run", "write", run)
	filled = slip
	if can_edit and slip.no_regular_pay:
		# The table is hidden until somebody unticks No Regular Pay This Time, and then it has the usual lines.
		filled = roster.new_slip(worker_doc)
		filled.update({field: slip.get(field) for field in ("period_from", "period_to", "is_period_typed")})
		roster.fill_slip(filled, worker_doc)

	fields = (
		"worker",
		"worker_name",
		"payday",
		"run_type",
		"period_from",
		"period_to",
		"check_number",
		*SUMS,
	)
	return {
		**{field: slip.get(field) for field in fields},
		"slip": None if slip.is_new() else slip.name,
		"version": get_version(slip, worker_doc),
		"pay_frequency": worker_doc.pay_frequency,
		"no_regular_pay": slip.no_regular_pay,
		"lines": [{field: line.get(field) for field in SHOWN_LINE_FIELDS} for line in filled.lines],
		"use_every_payday": get_lines_from(filled) == EVERY_PAYDAY,
		"can_keep_lines": run.run_type == REGULAR,
		"can_edit": can_edit,
		"items": roster.pack.get_items(worker_doc, slip.payday),
		"kind_of_worker": roster.pack.get_kind_of_worker(slip, worker_doc),
		**(
			get_calculated_part(roster.pack, slip, worker_doc)
			if roster.pack.is_calculated(slip, worker_doc)
			else {}
		),
	}


@frappe.whitelist(methods=["POST"])
def save_pay_slip(pay_run: str, worker: str, values: str | dict) -> None:
	"""Save what somebody typed in the window of one worker's pay slip. Changes data.

	*values* holds the window's `period_from`, `period_to`, `no_regular_pay`, `lines`, `use_every_payday`, and
	the `version` that `get_pay_slip` gave it.
	"""
	run = get_draft(pay_run)
	worker_doc = get_worker(run, worker)
	values = frappe._dict(frappe.parse_json(values))
	roster = Roster(run)
	slip = roster.get_slip(worker_doc)
	refuse_an_old_window(slip, worker_doc, values.version)
	if roster.pack.is_calculated(slip, worker_doc):
		take_calculated_values(roster, slip, worker_doc, values)
		save_from_run(slip)
		run.save()
		return

	# The window's lines are those of the days that it opened with.
	lines = [] if cint(values.no_regular_pay) else clean_lines(values.lines or [], slip, worker_doc)
	is_unchanged = is_regular_pay(worker_doc, lines, getdate(slip.period_to))
	take_days(roster, slip, worker_doc, values)

	if lines and cint(values.use_every_payday) and run.run_type == REGULAR:
		if is_unchanged:
			mark_rows_as_checked(worker_doc, slip)
		else:
			keep_lines(worker_doc, lines, slip)
		worker_doc.save()
		lines = []  # the run reads them from the worker again
	slip.set("lines", lines)
	save_from_run(slip)
	run.save()


@frappe.whitelist(methods=["GET"])
def preview_pay_slip(pay_run: str, worker: str, values: str | dict) -> dict:
	"""What a calculated pay slip would be with the *values* that somebody is typing. Reads only."""
	run = frappe.get_doc("Cit Pay Run", pay_run)
	run.check_permission("write")
	worker_doc = get_worker(run, worker)
	roster = Roster(run)
	slip = roster.get_slip(worker_doc)
	if run.docstatus or not roster.pack.is_calculated(slip, worker_doc):
		frappe.throw(_("The amounts of this pay run are final."))
	take_calculated_values(roster, slip, worker_doc, frappe._dict(frappe.parse_json(values)))
	roster.fill_slip(slip, worker_doc)
	return get_calculated_part(roster.pack, slip, worker_doc)


@frappe.whitelist(methods=["POST"])
def add_worker(pay_run: str, worker: str) -> None:
	"""Put a worker who is not due on a draft run. Changes data."""
	run = get_draft(pay_run)
	slip = Roster(run).get_slip(get_worker(run, worker))
	if not slip.is_added:
		slip.is_added = 1
		slip.set("lines", [line for line in slip.lines if line.is_typed])
		save_from_run(slip)
		run.save()


@frappe.whitelist(methods=["POST"])
def mark_as_checked(pay_run: str, worker: str) -> None:
	"""Note that somebody checked the regular pay of a worker for this payday. Changes data."""
	run = get_draft(pay_run)
	worker_doc = get_worker(run, worker)
	mark_rows_as_checked(worker_doc, Roster(run).get_slip(worker_doc))
	worker_doc.save()


@frappe.whitelist(methods=["POST"])
def set_check_numbers(pay_run: str, numbers: str | dict) -> None:
	"""Write the check number on the pay slips of a submitted run: {pay slip: number}. Changes data."""
	run = frappe.get_doc("Cit Pay Run", pay_run)
	run.check_permission("write")
	if run.docstatus != 1:
		frappe.throw(_("Submit the pay run before you type its check numbers."))
	for name, number in frappe.parse_json(numbers).items():
		slip = frappe.get_doc("Cit Pay Slip", {"name": name, "pay_run": run.name})
		if (slip.check_number or "") != clean_text(number):
			slip.check_number = clean_text(number)
			save_from_run(slip)


def take_days(roster: Roster, slip: Document, worker: Document, values: frappe._dict) -> None:
	"""Give the draft *slip* the days of the window, and note what somebody decided there."""
	days = getdate(values.period_from), getdate(values.period_to)
	slip.period_from, slip.period_to = days
	slip.is_period_typed = int(days != roster.get_usual_days(worker))
	slip.is_added = int(bool(slip.is_added) or not roster.is_expected(worker))
	slip.no_regular_pay = cint(values.no_regular_pay)


def take_calculated_values(roster: Roster, slip: Document, worker: Document, values: frappe._dict) -> None:
	"""Give *slip* what somebody typed in the window of a calculated one: the days, the `hours`, {item: hours}, the
	`one_time` lines and the `asked` amounts, {item: {`amount`, `is_none`}}. The pack works out the rest from them."""
	take_days(roster, slip, worker, values)
	items = roster.pack.get_items(worker, slip.payday)
	rows = [{**row, "kind": items.get(row.get("item"), ("",))[0]} for row in values.one_time or []]
	lines = [*get_typed_hours(slip, worker, values.hours or {}), *clean_lines(rows, slip, worker)]
	answers = values.asked or {}
	for asked in roster.pack.get_asked_amounts(slip, worker):
		answer = answers.get(asked.item) or {}
		if cint(answer.get("is_none")) or flt(answer.get("amount")):
			amount = 0 if cint(answer.get("is_none")) else flt(answer["amount"])
			line = {"item": asked.item, "kind": WITHHELD, "amount": amount, "owed_to": asked.owed_to}
			lines.append({**line, "is_typed": 1})
	slip.set("lines", lines)


def get_typed_hours(slip: Document, worker: Document, hours: dict) -> list[dict]:
	"""A line for each item that *worker* gets by the hour, with the *hours* that somebody typed for it."""
	if slip.no_regular_pay:
		return []
	items = [item for item in get_hourly_rows(worker, getdate(slip.period_to)) if flt(hours.get(item))]
	if any(flt(hours[item]) < 0 for item in items):
		frappe.throw(_("The hours can't be less than 0."))
	return [{"item": item, "kind": PAY, "hours": flt(hours[item]), "is_typed": 1} for item in items]


def get_calculated_part(pack: RecordOnly, slip: Document, worker: Document) -> dict:
	"""What the window of a calculated *slip* shows: what somebody typed, and what the pack made of it."""
	asked = {row.item: row for row in pack.get_asked_amounts(slip, worker)}
	typed = [line for line in slip.lines if line.is_typed]
	answers = {line.item: line.amount for line in typed if line.item in asked}
	hours = {line.item: line.hours for line in typed if line.hours}
	return {
		"is_calculated": True,
		"one_time": [
			{field: line.get(field) for field in WINDOW_LINE_FIELDS}
			for line in typed
			if line.item not in asked and not line.hours
		],
		"hours": [
			{"item": item, "rate": row.rate, "hours": hours.get(item)}
			for item, row in get_hourly_rows(worker, getdate(slip.period_to)).items()
		],
		"asked": [
			{**asdict(row), "amount": answers.get(item) or None, "is_none": int(answers.get(item) == 0)}
			for item, row in asked.items()
		],
		"lines": [{field: line.get(field) for field in SHOWN_LINE_FIELDS} for line in slip.lines],
		"take_home_pay": slip.take_home_pay,
		"reasons": pack.get_reasons(slip, worker) if slip.lines else [],
	}


def get_draft(pay_run: str) -> Document:
	"""The draft run *pay_run*, locked, for someone who may change it. A final run is refused."""
	run = frappe.get_doc("Cit Pay Run", pay_run, for_update=True)
	run.check_permission("write")
	if run.docstatus != 0:
		frappe.throw(_("The amounts of this pay run are final."))
	refuse_old_reads({"name": run.name})
	return run


def get_worker(run: Document, worker: str) -> Document:
	"""The record of *worker*, who has to work for the employer of *run*."""
	doc = frappe.get_doc("Cit Payroll Worker", worker)
	doc.check_permission("read")
	if doc.employer != run.employer:
		frappe.throw(_("{0} works for another employer.").format(frappe.bold(doc.legal_name)))
	return doc


def get_version(slip: Document, worker: Document) -> str:
	"""When the *slip* and the *worker*'s record were saved, because the window can change both, and the days that the
	slip has now, which another payday or another run can change."""
	saved = "" if slip.is_new() else slip.modified
	return ", ".join(
		map(str, (saved, worker.modified, getdate(slip.payday), slip.period_from, slip.period_to))
	)


def refuse_an_old_window(slip: Document, worker: Document, version: str | None) -> None:
	"""Refuse to save over what somebody saved on *slip* or on *worker*'s record since the window opened."""
	if version != get_version(slip, worker):
		frappe.throw(
			_("Someone else changed this pay slip. Close the window and open it again."),
			frappe.TimestampMismatchError,
		)


def clean_lines(rows: list[dict], slip: Document, worker: Document) -> list[dict]:
	"""The typed *rows* as lines for this payday. A new row takes the expense type that the line has in the regular
	pay of *worker*, so that a Correction goes to the same fund."""
	regular_rows = get_newest_rows(worker, getdate(slip.period_to))
	lines = []
	for row in rows:
		line = frappe._dict(
			item=clean_text(row.get("item")),
			kind=row.get("kind"),
			amount=flt(row.get("amount")),
			owed_to=clean_text(row.get("owed_to")),
			approved_on=getdate(row["approved_on"]) if row.get("approved_on") else None,
			note=clean_text(row.get("note")),
			is_typed=1,
		)
		if not line.item or line.kind not in KINDS or not line.amount:
			frappe.throw(_("Each line needs an item, an amount and a kind."))
		if line.kind in COST_KINDS:
			regular = regular_rows.get(get_key(line))
			line.expense_type = row.get("expense_type") or (regular and regular.expense_type)
		lines.append(line)
	return lines
