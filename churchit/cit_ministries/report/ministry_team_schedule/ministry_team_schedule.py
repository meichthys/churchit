# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

from datetime import timedelta

import frappe
from frappe import _

from churchit.church_scope import get_church_columns, scoped
from churchit.utils import set_report_link_titles


def execute(filters=None):
	filters = frappe._dict(filters or {})
	columns = [*get_columns(), *get_church_columns(filters)]
	data = get_data(filters)
	set_report_link_titles(columns, data)
	return columns, data


def get_columns():
	return [
		{"fieldname": "start_date", "fieldtype": "Date", "label": _("Date"), "width": 110},
		{
			"fieldname": "event",
			"fieldtype": "Link",
			"label": _("Event"),
			"options": "Cit Event",
			"width": 220,
		},
		{
			"fieldname": "position",
			"fieldtype": "Link",
			"label": _("Position"),
			"options": "Cit Ministry Team Position",
			"width": 220,
		},
		{"fieldname": "needed", "fieldtype": "Int", "label": _("Needed"), "width": 90},
		{"fieldname": "accepted", "fieldtype": "Int", "label": _("Accepted"), "width": 90},
		{"fieldname": "pending", "fieldtype": "Int", "label": _("Pending"), "width": 90},
		{"fieldname": "open", "fieldtype": "Int", "label": _("Open"), "width": 80},
		{"fieldname": "people", "fieldtype": "Data", "label": _("People"), "width": 360},
	]


def get_data(filters):
	"""One row per event and position: what it needs, who is asked, and how many places are open."""
	rows = {}
	for need in get_needs(filters):
		row = rows.setdefault((need.event, need.position), new_row(need))
		row.needed += need.quantity

	for assignment in get_assignments(filters):
		row = rows.setdefault((assignment.event, assignment.position), new_row(assignment))
		row.people.append(f"{assignment.person_name} ({_(assignment.status)})")
		if assignment.status == "Accepted":
			row.accepted += 1
		elif assignment.status == "Pending":
			row.pending += 1

	data = sorted(rows.values(), key=lambda row: (row.start_date, row.start_time, row.event, row.position))
	for row in data:
		row.open = max(row.needed - row.accepted - row.pending, 0)
		row.people = ", ".join(row.people)
	return [row for row in data if row.open or not filters.only_open]


def new_row(source):
	return frappe._dict(
		church=source.church,
		start_date=source.start_date,
		start_time=source.start_time or timedelta(),
		event=source.event,
		position=source.position,
		needed=0,
		accepted=0,
		pending=0,
		people=[],
	)


def get_needs(filters):
	Need = frappe.qb.DocType("Cit Event Team Need")
	query = frappe.qb.from_(Need).select(Need.parent.as_("event"), Need.position, Need.quantity)
	return run_for_events(query, Need, Need.parent, filters)


def get_assignments(filters):
	Assignment = frappe.qb.DocType("Cit Ministry Team Assignment")
	query = (
		frappe.qb.from_(Assignment)
		.select(Assignment.event, Assignment.position, Assignment.person_name, Assignment.status)
		.orderby(Assignment.person_name)
	)
	return run_for_events(query, Assignment, Assignment.event, filters)


def run_for_events(query, table, event_field, filters):
	"""Run *query* over the events and positions *filters* pick, joined to their Event."""
	Event = frappe.qb.DocType("Cit Event")
	Position = frappe.qb.DocType("Cit Ministry Team Position")
	query = (
		query.join(Event)
		.on(event_field == Event.name)
		.join(Position)
		.on(table.position == Position.name)
		.select(Event.start_date, Event.start_time, Event.church)
	)
	if filters.event:
		query = query.where(Event.name == filters.event)
	else:
		query = query.where(Event.start_date[filters.from_date : filters.to_date])
	if filters.ministry:
		query = query.where(Position.ministry == filters.ministry)
	return scoped(query, Event, filters).run(as_dict=True)
