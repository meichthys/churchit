# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Who may check in to an Event, and when: age and grade bounds, room capacity and the self check-in window."""

from datetime import timedelta

import frappe
from frappe import _
from frappe.utils import cint, now_datetime

from churchit.cit_ministries.doctype.cit_event.cit_event import get_time_window
from churchit.cit_people.derived import (
	FINAL_GRADE,
	KINDERGARTEN,
	get_grade,
	get_grade_number,
	years_between,
)
from churchit.cit_people.list_actions import parse_names

# The Event grade bounds, at the index of their grade number.
GRADES = [KINDERGARTEN, *(f"Grade {grade}" for grade in range(1, FINAL_GRADE + 1))]
BLOCK = "Block"
WARN = "Warn"


class RoomFullError(frappe.ValidationError):
	pass


def get_bound_problem(event: str, person: str) -> str | None:
	"""Why *person* is outside *event*'s age or grade bounds on its start date, or None.

	An unknown age or grade does not pass a set bound.
	"""
	bounds = frappe.db.get_value(
		"Cit Event", event, ["start_date", "min_age", "max_age", "min_grade", "max_grade"], as_dict=True
	)
	person = frappe.db.get_value("Cit Person", person, ["birth_date", "graduation_year"], as_dict=True)
	return get_age_problem(bounds, person) or get_grade_problem(bounds, person)


def get_capacity(event: str, for_update: bool = False) -> tuple[int, int]:
	"""(present, capacity) of *event*; a capacity of 0 means no limit.

	Present counts the check-ins not collected yet, Volunteers left out. Capacity sums the rooms of the
	Approved Room Bookings. *for_update* locks the counted rows, so a count under the Event row lock
	sees what another station committed: a plain read answers from the request's older snapshot. It takes
	the code lock first, the order get_security_code locks check-ins in, so two stations cannot deadlock.
	"""
	from churchit.cit_ministries.doctype.cit_event_check_in.cit_event_check_in import (
		VOLUNTEER,  # cit_event_check_in imports this module
	)

	# church-scope: Church Check-In has no Room Booking permission, and an Event's bookings follow it
	rooms = frappe.get_all("Cit Room Booking", filters={"event": event, "status": "Approved"}, pluck="room")
	# church-scope: the booked rooms, which may be another church's shared rooms
	capacity = (
		sum(frappe.get_all("Cit Room", filters={"name": ("in", rooms)}, pluck="capacity")) if rooms else 0
	)
	for_update = for_update and bool(capacity)
	if for_update:
		frappe.db.get_single_value("Cit Check-In Settings", "security_codes", for_update=True)
	# church-scope: the check-ins of one Event, counted and never shown
	present = frappe.db.get_values(
		"Cit Event Check-In",
		{"event": event, "collected_at": ("is", "not set"), "check_in_kind": ("!=", VOLUNTEER)},
		"name",
		for_update=for_update,
	)
	return len(present), capacity


def is_check_in_open(event: str) -> bool:
	"""Whether self check-in to *event* is open now: its time window, opened check_in_opens_minutes early."""
	fields = ["start_date", "end_date", "start_time", "end_time", "all_day"]
	start, end = get_time_window(frappe.db.get_value("Cit Event", event, fields, as_dict=True))
	opens = cint(frappe.get_cached_doc("Cit Check-In Settings").check_in_opens_minutes)
	return start - timedelta(minutes=opens) <= now_datetime() <= end


def get_age_problem(bounds, person) -> str | None:
	if not (bounds.min_age or bounds.max_age):
		return None
	if not person.birth_date:
		return _("No birth date, and this event has an age limit.")

	age = years_between(person.birth_date, bounds.start_date)
	if bounds.min_age and age < bounds.min_age:
		return _("Age {0}, under the youngest age of {1}.").format(age, bounds.min_age)
	if bounds.max_age and age > bounds.max_age:
		return _("Age {0}, over the oldest age of {1}.").format(age, bounds.max_age)
	return None


def get_grade_problem(bounds, person) -> str | None:
	if not (bounds.min_grade or bounds.max_grade):
		return None
	grade = get_grade_number(person.graduation_year, bounds.start_date)
	if grade is None:
		return _("No graduation year, and this event has a grade limit.")

	label = get_grade(person.graduation_year, bounds.start_date)
	label = _(label) if label else _("Not in school yet")
	if bounds.min_grade and grade < GRADES.index(bounds.min_grade):
		return _("{0}, below the lowest grade of {1}.").format(label, _(bounds.min_grade))
	if bounds.max_grade and grade > GRADES.index(bounds.max_grade):
		return _("{0}, above the highest grade of {1}.").format(label, _(bounds.max_grade))
	return None


@frappe.whitelist(methods=["GET"])
def get_bound_problems(event: str, persons: str | list[str]) -> dict[str, dict]:
	"""{person: {full_name, problem}} for each of *persons* outside *event*'s age or grade bounds. Reads only.

	The Check-In Station asks before it checks them in.
	"""
	from churchit.cit_ministries.doctype.cit_event_check_in.cit_event_check_in import (
		is_shared_event,  # cit_event_check_in imports this module
	)

	frappe.has_permission("Cit Event Check-In", "create", throw=True)
	frappe.has_permission("Cit Event", doc=event, throw=True)
	persons = parse_names(persons)
	# The same rule as check_in_persons: a shared event takes any church's people.
	if not is_shared_event(event):
		for person in persons:
			frappe.has_permission("Cit Person", doc=person, throw=True)

	problems = {person: get_bound_problem(event, person) for person in persons}
	return {
		person: {"full_name": frappe.db.get_value("Cit Person", person, "full_name"), "problem": problem}
		for person, problem in problems.items()
		if problem
	}


def refuse_a_full_room(event: str, adding: int) -> None:
	"""In Block mode, refuse *adding* people when *event*'s rooms cannot hold them. Call it under the Event row lock."""
	if not adding or frappe.get_cached_doc("Cit Check-In Settings").capacity_mode != BLOCK:
		return
	present, capacity = get_capacity(event, for_update=True)
	if capacity and present + adding > capacity:
		frappe.throw(
			_("The room is full: {0} of {1} places are taken.").format(present, capacity),
			RoomFullError,
			title=_("Room Full"),
		)


def get_capacity_warning(event: str) -> str | None:
	"""In Warn mode, the warning a station shows when *event*'s rooms hold more people than they fit."""
	if frappe.get_cached_doc("Cit Check-In Settings").capacity_mode != WARN:
		return None
	present, capacity = get_capacity(event)
	if capacity and present > capacity:
		return _("The room is over capacity: {0} people for {1} places.").format(present, capacity)
	return None


@frappe.whitelist(methods=["GET"])
def get_rooms(event: str) -> list[str]:
	"""The rooms of *event*'s Approved Room Bookings, which the station shows above its roster. Reads only."""
	frappe.has_permission("Cit Event", doc=event, throw=True)
	# church-scope: Church Check-In has no Room Booking permission, and an Event's bookings follow it
	rooms = frappe.get_all("Cit Room Booking", filters={"event": event, "status": "Approved"}, pluck="room")
	# church-scope: the booked rooms, which may be another church's shared rooms
	return (
		sorted(frappe.get_all("Cit Room", filters={"name": ("in", rooms)}, pluck="room_name"))
		if rooms
		else []
	)
