# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Attendance: when a person first and last attended an event, and how often in the last 90 days.

A recurring template is a rule, so its roster counts here only through its occurrences."""

import frappe
from frappe.query_builder.functions import Count, Max, Min
from frappe.utils import add_days, getdate, nowdate
from pypika import Case

from churchit.cit_ministries.attendance import COUNTED_TYPES
from churchit.cit_people.summaries import same_church

FIELDS = ("first_attended_on", "last_attended_on", "times_attended_90d")
WINDOW_DAYS = 90


def event_attendees(doc) -> set[str]:
	"""The people whose attendance rows the save added, removed or changed.

	Everyone the Event had or has when its date, church or Automatically Recreate changes, or when it
	is new or deleted.
	"""
	before = doc.get_doc_before_save()
	rows = get_rows(doc)
	rows_before = get_rows(before) if before else set()
	if not before or any(
		doc.has_value_changed(field) for field in ("start_date", "church", "is_shared", "auto_repeat")
	):
		changed = rows | rows_before
	else:
		changed = rows ^ rows_before
	return {person for person, _attendance_type in changed}


def get_rows(doc) -> set[tuple[str, str]]:
	return {(row.person, row.attendance_type) for row in doc.get("attendance") or []}


SOURCES = {"Cit Event": event_attendees}


def compute(people: list[str]) -> dict[str, dict]:
	"""Each person's first and last attended event up to today, and the events attended in the window."""
	# church-scope: stored on the person; same_church keeps it to their own church's and shared events
	Attendance = frappe.qb.DocType("Cit Event Attendance")
	Event = frappe.qb.DocType("Cit Event")
	Person = frappe.qb.DocType("Cit Person")
	today = getdate(nowdate())
	since = add_days(today, -WINDOW_DAYS)
	rows = (
		frappe.qb.from_(Attendance)
		.join(Event)
		.on((Event.name == Attendance.parent) & (Attendance.parenttype == "Cit Event"))
		.join(Person)
		.on(Person.name == Attendance.person)
		.select(
			Attendance.person,
			Min(Event.start_date).as_("first"),
			Max(Event.start_date).as_("last"),
			Count(Case().when(Event.start_date >= since, Event.name)).distinct().as_("recent"),
		)
		.where(Attendance.person.isin(people) & Attendance.attendance_type.isin(COUNTED_TYPES))
		.where((Event.start_date <= today) & (Event.auto_repeat == 0))
		.where(same_church(Event, Person))
		.groupby(Attendance.person)
		.run(as_dict=True)
	)
	return {
		row.person: {
			"first_attended_on": row.first,
			"last_attended_on": row.last,
			"times_attended_90d": row.recent,
		}
		for row in rows
	}
