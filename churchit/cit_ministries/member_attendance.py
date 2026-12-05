# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""A portal member's own attendance: what they see, and what they may change."""

import frappe
from frappe import _
from frappe.utils import getdate

from churchit.church_scope import session_person
from churchit.cit_ministries.attendance import record
from churchit.cit_ministries.doctype.cit_event_sign_up.cit_event_sign_up import (
	CONFIRMED,
	PENDING,
	WAITLISTED,
)
from churchit.portal.realtime import notify

CHECKED_IN = "Checked-In"
# "I was there" and "I was not there". Both ship as fixtures, so they always exist.
MEMBER_CHOICES = ("Confirmed", "Absent")


def get_own_attendance(person):
	"""Events up to today that list *person* in their attendance, newest first.

	A recurring event copies its attendance roster onto the next occurrence
	before it happens, so a future row is a guess, not a record.
	"""
	rows = frappe.get_all(
		"Cit Event Attendance",
		filters={"person": person, "parenttype": "Cit Event"},
		fields=["parent", "attendance_type"],
	)
	status = {row.parent: row.attendance_type for row in rows}
	if not status:
		return []

	# church-scope: the signed-in member's own attendance, by their person
	events = frappe.get_all(
		"Cit Event",
		filters={"name": ("in", list(status)), "start_date": ("<=", getdate()), "auto_repeat": 0},
		fields=["name", "event_name", "start_date"],
		order_by="start_date desc, start_time desc",
	)
	for event in events:
		event.attendance_type = status[event.name]
	return events


def get_upcoming_sign_ups(person, include_today=False):
	"""Events after today (from today with *include_today*) that *person* attends on a live Event
	Sign-Up, soonest first, each with the sign-up's `status`: Confirmed, or Pending or Waitlisted while it waits.

	Each also has `sign_up`, the sign-up the member may open: one they made or that names their Person,
	the rule of `member_access.has_own_record_permission`. A sign-up that another household member made
	for them gives None.

	Not their Signed-Up attendance rows: a recurring event copies those from its template.
	"""
	# church-scope: the signed-in member's own sign-ups, by their person
	sign_ups = frappe.get_all(
		"Cit Event Sign-Up",
		filters=[
			["Cit Event Sign-Up Attendee", "person", "=", person],
			["status", "in", (CONFIRMED, PENDING, WAITLISTED)],
		],
		fields=["name", "event", "status", "owner", "person"],
	)
	status = {row.event: row.status for row in sign_ups}
	if not status:
		return []

	user = frappe.session.user
	own = {row.event: row.name for row in sign_ups if row.owner == user or row.person == person}
	events = frappe.get_all(
		"Cit Event",
		filters={"name": ("in", list(status)), "start_date": (">=" if include_today else ">", getdate())},
		fields=["name", "event_name", "start_date"],
		order_by="start_date asc, start_time asc",
	)
	for event in events:
		event.status = status[event.name]
		event.sign_up = own.get(event.name)
	return events


def get_member_choices():
	"""Attendance types a member may pick, or none when Portal Settings does not allow it."""
	if frappe.db.get_single_value("Portal Settings", "members_can_change_attendance"):
		return MEMBER_CHOICES
	return ()


@frappe.whitelist(methods=["POST"])
def change_own_attendance(event: str, attendance_type: str) -> None:
	"""Set the signed-in member's attendance type on one event their Attendance page lists. Changes data."""
	if attendance_type not in get_member_choices():
		frappe.throw(_("You cannot choose {0}.").format(attendance_type), frappe.PermissionError)

	person = session_person()
	listed = {row.name: row.attendance_type for row in get_own_attendance(person)} if person else {}
	if event not in listed:
		frappe.throw(_("Your attendance at this event cannot be changed."), frappe.PermissionError)
	if listed[event] == CHECKED_IN:
		frappe.throw(_("You were checked in at this event."), frappe.PermissionError)

	# Members cannot write an Event. The checks above confine this save to their own row.
	record(person, event, attendance_type)
	notify(frappe.session.user, "attendance", event)
