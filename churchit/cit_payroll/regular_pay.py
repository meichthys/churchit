# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The Regular Pay rows of a worker, each valid from its date on.

A pay slip takes the newest row for each item, kind and Owed To that starts by the end of its pay period, whatever
day the payday is. So a raise can be typed ahead, and pay for an earlier period still has the amounts of its time. A
row of 0 ends the line from its date on.

A row of pay can hold an hourly rate instead of an amount. The hours are typed on each payday.
"""

from datetime import date

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt, getdate

from churchit.cit_payroll.lines import COST_KINDS, OWED_KINDS, clean_text, round_amount

LINE_FIELDS = ("item", "kind", "amount", "rate", "owed_to", "approved_on", "expense_type")


def get_key(row) -> tuple[str, str, str]:
	"""What makes *row* the same line as another: its item, kind and Owed To, whatever the capitals."""
	return clean_text(row.item).casefold(), row.kind, clean_text(row.owed_to).casefold()


def get_newest_rows(worker: Document, day: date) -> dict[tuple[str, str, str], Document]:
	"""{key: row} of the Regular Pay rows of *worker* that count on *day*, rows of 0 included. A newer row
	keeps the place of the one that it replaces."""
	newest = {}
	for row in worker.regular_pay:
		held = newest.get(get_key(row))
		if getdate(row.from_date) <= day and (not held or getdate(row.from_date) >= getdate(held.from_date)):
			newest[get_key(row)] = row
	return newest


def get_regular_lines(worker: Document, period_to: date) -> list[dict]:
	"""The lines that *worker*'s regular pay gives for a pay period up to *period_to*."""
	rows = [row for row in get_newest_rows(worker, period_to).values() if flt(row.amount)]
	return [{field: row.get(field) for field in LINE_FIELDS} for row in rows]


def get_hourly_rows(worker: Document, period_to: date) -> dict[str, Document]:
	"""{item: row} of the pay that *worker* gets by the hour in a pay period up to *period_to*."""
	return {row.item: row for row in get_newest_rows(worker, period_to).values() if flt(row.rate)}


def get_lines_of_hours(lines: list[dict], worker: Document, period_to: date) -> list[dict]:
	"""*lines* with each typed number of hours paid at the newest rate of *worker*. Hours of an item that is no longer
	paid by the hour are left out."""
	rows = get_hourly_rows(worker, period_to)
	paid = []
	for line in lines:
		if not flt(line.get("hours")):
			paid.append(line)
		elif row := rows.get(line["item"]):
			amount = round_amount(flt(line["hours"]) * flt(row.rate))
			values = {"rate": row.rate, "amount": amount, "expense_type": row.expense_type}
			paid.append(frappe._dict(line, **values))
	return paid


def get_unchecked_lines(worker: Document, slip: Document, year_start: date) -> list[Document]:
	"""The withheld amounts and the church's share on *slip* that nobody typed or checked since *year_start*."""
	return [
		row
		for row in get_newest_rows(worker, getdate(slip.period_to)).values()
		if row.kind in OWED_KINDS
		and flt(row.amount)
		and getdate(row.checked_on or row.from_date) < year_start
	]


def is_regular_pay(worker: Document, lines: list[dict], period_to: date) -> bool:
	"""True when *lines* are what *worker*'s regular pay gives for a pay period up to *period_to*."""

	def get_values(lines):
		# Only a line that costs the church money has an expense type in the window.
		return sorted(
			(
				*(clean_text(line.get(field)) for field in ("item", "kind", "owed_to")),
				flt(line.get("amount")),
				(line.get("expense_type") or "") if line.get("kind") in COST_KINDS else "",
			)
			for line in lines
		)

	return get_values(lines) == get_values(get_regular_lines(worker, period_to))


def mark_rows_as_checked(worker: Document, slip: Document) -> None:
	"""Note on the rows that count on *slip* that somebody checked them, for the caller to save."""
	for row in get_newest_rows(worker, getdate(slip.period_to)).values():
		row.checked_on = get_checked_on(getdate(slip.payday))


def keep_lines(worker: Document, lines: list[dict], slip: Document) -> None:
	"""Make *lines* the regular pay of *worker* from *slip* on, for the caller to save.

	A line that stays the same is only marked as checked. A changed one gets a new row, so an earlier payday
	keeps its own. A line that is gone ends with a row of 0.
	"""
	refuse_a_line_twice(lines)
	move_kept_rows(worker, slip.pay_run, slip)
	mark_rows_as_checked(worker, slip)
	origin = {
		"from_date": get_start(slip),
		"checked_on": get_checked_on(getdate(slip.payday)),
		"typed_on_run": slip.pay_run,
	}
	held = get_newest_rows(worker, getdate(slip.period_to))
	for line in lines:
		row = held.pop(get_key(line), None)
		if not row or any((row.get(field) or None) != (line.get(field) or None) for field in LINE_FIELDS):
			set_from(worker, row, line, origin)

	for row in held.values():
		end_line(worker, row, origin)
	worker.flags.from_pay_run = True


def get_start(slip: Document) -> date:
	"""The day from which regular pay that is typed on *slip* counts: its payday, or the end of its pay period when that
	comes first."""
	return min(getdate(slip.payday), getdate(slip.period_to))


def set_from(worker: Document, row: Document | None, line: dict, origin: dict) -> None:
	"""Give *worker* the amounts of *line* from the `from_date` of *origin* on: in *row* when it does not start earlier,
	else in a new row."""
	values = {**{field: line.get(field) for field in LINE_FIELDS}, **origin}
	if row and getdate(row.from_date) >= origin["from_date"]:
		row.update(values)
	else:
		worker.append("regular_pay", values)


def end_line(worker: Document, row: Document, origin: dict) -> None:
	"""End the line of *row* on the `from_date` of *origin* with a row of 0."""
	if flt(row.amount) or flt(row.rate):
		set_from(worker, row, {**row.as_dict(), "amount": 0, "rate": 0}, origin)


def move_kept_rows(worker: Document, old_run: str, slip: Document) -> bool:
	"""Let the regular pay of *worker* that somebody typed on *old_run* start with *slip*, for the caller to save. True
	when there is some."""
	start = get_start(slip)
	moved = {get_key(row): row for row in worker.regular_pay if row.typed_on_run == old_run}
	for row in list(worker.regular_pay):
		if getdate(row.from_date) == start and row is not moved.get(get_key(row), row):
			worker.remove(row)
	for row in moved.values():
		row.update({"from_date": start, "typed_on_run": slip.pay_run})
	worker.flags.from_pay_run = True
	return bool(moved)


def part_renamed_rows(worker: Document, old_keys: dict[str, tuple]) -> None:
	"""Keep a row of *worker* that got another item, kind or Owed To from counting beside its old line, for the
	caller to save. The old line ends where the row starts, and the row ends where the old line goes on.

	*old_keys* is {name of a saved row: its key before the change}.
	"""
	for row in list(worker.regular_pay):
		old_key = old_keys.get(row.name)
		if not old_key or old_key == get_key(row):
			continue
		stayed = [
			other for other in worker.regular_pay if get_key(other) == old_key == old_keys.get(other.name)
		]
		start = getdate(row.from_date)
		older = get_newest_rows(worker, start).get(old_key)
		if older in stayed and getdate(older.from_date) < start:
			end_line(worker, older, get_origin(start))
		later = min((day for other in stayed if (day := getdate(other.from_date)) > start), default=None)
		if later and get_newest_rows(worker, later).get(get_key(row)) is row:
			end_line(worker, row, get_origin(later))


def get_origin(start: date) -> dict:
	"""What a row from *start* on holds beside its line when no pay run wrote it."""
	return {"from_date": start, "checked_on": get_checked_on(start), "typed_on_run": None}


def get_checked_on(payday: date) -> date:
	"""The day to write on a row that somebody checks today for *payday*. A January payday can be prepared in
	December with the new tax tables, so the later of the two days counts."""
	return max(getdate(), payday)


def refuse_a_line_twice(lines: list) -> None:
	"""Refuse *lines* that hold one item twice, because regular pay keeps one amount for each."""
	seen = set()
	for line in lines:
		if get_key(line) in seen:
			frappe.throw(
				_("{0} is there twice. Give one of the two lines another name, or add them up.").format(
					frappe.bold(line.item)
				)
			)
		seen.add(get_key(line))
