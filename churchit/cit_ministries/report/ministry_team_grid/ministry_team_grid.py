# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

from datetime import timedelta

import frappe
from frappe import _
from frappe.utils import format_date

from churchit.cit_ministries.doctype.cit_ministry_team_assignment.cit_ministry_team_assignment import (
	ACCEPTED,
	PENDING,
)
from churchit.cit_ministries.report.ministry_team_schedule.ministry_team_schedule import (
	get_assignments,
	get_needs,
)
from churchit.utils import set_report_link_titles

MAX_COLUMNS = 60


def execute(filters=None):
	filters = frappe._dict(filters or {})
	needs, assignments = get_needs(filters), get_assignments(filters)
	events = get_events(needs + assignments)
	message = None
	if len(events) > MAX_COLUMNS:
		message = _("The range has {0} events. The grid shows the first {1}. Choose a shorter range.").format(
			len(events), MAX_COLUMNS
		)
		events = events[:MAX_COLUMNS]

	columns = get_columns(events)
	data = get_data(events, needs, assignments)
	set_report_link_titles(columns, data)
	return columns, data, message


def get_events(rows: list[frappe._dict]) -> list[frappe._dict]:
	"""The events the needs and assignments are at, soonest first."""
	starts = {row.event: (row.start_date, row.start_time or timedelta()) for row in rows}
	names = sorted(starts, key=lambda name: (*starts[name], name))
	# church-scope: names of the events the scoped needs and assignments already chose
	titles = (
		dict(frappe.db.get_values("Cit Event", {"name": ("in", names)}, ["name", "event_name"]))
		if names
		else {}
	)
	return [frappe._dict(name=name, title=titles[name], start_date=starts[name][0]) for name in names]


def get_columns(events: list[frappe._dict]) -> list[dict]:
	columns = [
		{
			"fieldname": "ministry",
			"fieldtype": "Link",
			"label": _("Ministry"),
			"options": "Cit Ministry",
			"width": 160,
		},
		{
			"fieldname": "position",
			"fieldtype": "Link",
			"label": _("Position"),
			"options": "Cit Ministry Team Position",
			"width": 180,
		},
	]
	return columns + [
		{
			"fieldname": frappe.scrub(event.name),
			"fieldtype": "Data",
			"label": f"{format_date(event.start_date)} {event.title}",
			"width": 220,
		}
		for event in events
	]


def get_data(events, needs, assignments) -> list[frappe._dict]:
	"""One row per position, grouped by ministry, with a cell for each event it serves at.

	Each cell's text gives the open places and the people asked. `_cells` holds the same for the formatter.
	"""
	fieldnames = {event.name: frappe.scrub(event.name) for event in events}
	rows = {}
	for need in needs:
		if need.event in fieldnames:
			get_cell(rows, need, fieldnames).needed += need.quantity
	for assignment in assignments:
		if assignment.event in fieldnames:
			cell = get_cell(rows, assignment, fieldnames)
			cell.people.append({"name": assignment.person_name, "status": assignment.status})
			cell.filling += assignment.status in (ACCEPTED, PENDING)

	for row in rows.values():
		for fieldname, cell in row._cells.items():
			cell.open = max(cell.pop("needed") - cell.pop("filling"), 0)
			row[fieldname] = ", ".join(
				([_("{0} open").format(cell.open)] if cell.open else [])
				+ [f"{person['name']} ({_(person['status'])})" for person in cell.people]
			)
	return sorted(rows.values(), key=lambda row: (row.ministry_name, row.position_name, row.position))


def get_cell(rows: dict, source: frappe._dict, fieldnames: dict) -> frappe._dict:
	row = rows.get(source.position)
	if not row:
		ministry, position_name = frappe.get_cached_value(
			"Cit Ministry Team Position", source.position, ["ministry", "position_name"]
		)
		row = rows[source.position] = frappe._dict(
			ministry=ministry,
			ministry_name=frappe.get_cached_value("Cit Ministry", ministry, "ministry_name"),
			position=source.position,
			position_name=position_name,
			_cells={},
		)
	return row._cells.setdefault(
		fieldnames[source.event], frappe._dict(event=source.event, needed=0, filling=0, people=[])
	)
