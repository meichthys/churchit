# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Serving: when a person last served on a ministry team, how often in 90 days, and the positions that list them."""

import frappe
from frappe.query_builder.functions import Coalesce, Count, Max
from frappe.utils import add_days, getdate, nowdate
from pypika import Case

from churchit.cit_ministries.doctype.cit_ministry_team_assignment.cit_ministry_team_assignment import ACCEPTED
from churchit.cit_people.summaries import same_church

FIELDS = ("last_served_on", "times_served_90d", "ministry_teams", "team_positions")
WINDOW_DAYS = 90
INACTIVE = "Inactive"


def assignment_people(doc) -> set[str]:
	before = doc.get_doc_before_save()
	return {doc.person, before.person} if before else {doc.person}


def event_assignees(doc) -> set[str]:
	"""Everyone assigned to the event, whose serving dates move with its date and church."""
	if doc.get_doc_before_save() and not any(
		doc.has_value_changed(field) for field in ("start_date", "church", "is_shared")
	):
		return set()
	# church-scope: names the people to refresh and shows nobody anything
	return set(frappe.get_all("Cit Ministry Team Assignment", filters={"event": doc.name}, pluck="person"))


def position_people(doc) -> set[str]:
	before = doc.get_doc_before_save()
	rows = [*(doc.get("people") or []), *(before.get("people") or [] if before else [])]
	return {row.person for row in rows}


def ministry_people(doc) -> set[str]:
	"""Everyone on the ministry's positions, when its status or church changes."""
	if not (doc.has_value_changed("status") or doc.has_value_changed("church")):
		return set()
	# church-scope: names the people to refresh and shows nobody anything
	return set(
		frappe.get_all(
			"Cit Ministry Team Position",
			filters={"ministry": doc.name},
			fields=["people.person"],
			pluck="person",
		)
	)


SOURCES = {
	"Cit Ministry Team Assignment": assignment_people,
	"Cit Event": event_assignees,
	"Cit Ministry Team Position": position_people,
	"Cit Ministry": ministry_people,
}


def compute(people: list[str]) -> dict[str, dict]:
	summaries = get_times_served(people)
	for row in get_positions(people):
		summary = summaries.setdefault(row.person, {})
		summary.setdefault("team_positions", []).append(row.position)
		teams = summary.setdefault("ministry_teams", [])
		if row.ministry not in teams:
			teams.append(row.ministry)
	return summaries


def get_times_served(people: list[str]) -> dict[str, dict]:
	"""Each person's last accepted event up to today, and the accepted events in the window.

	The event's church is compared, not the assignment's: the assignment copies it when saved and keeps the
	old one when the event is shared later.
	"""
	# church-scope: stored on the person; same_church keeps it to their own church's and shared events
	Assignment = frappe.qb.DocType("Cit Ministry Team Assignment")
	Event = frappe.qb.DocType("Cit Event")
	Person = frappe.qb.DocType("Cit Person")
	today = getdate(nowdate())
	since = add_days(today, -WINDOW_DAYS)
	rows = (
		frappe.qb.from_(Assignment)
		.join(Event)
		.on(Event.name == Assignment.event)
		.join(Person)
		.on(Person.name == Assignment.person)
		.select(
			Assignment.person,
			Max(Event.start_date).as_("last"),
			Count(Case().when(Event.start_date >= since, Event.name)).distinct().as_("recent"),
		)
		.where(Assignment.person.isin(people) & (Assignment.status == ACCEPTED))
		.where(Event.start_date <= today)
		.where(same_church(Event, Person))
		.groupby(Assignment.person)
		.run(as_dict=True)
	)
	return {row.person: {"last_served_on": row.last, "times_served_90d": row.recent} for row in rows}


def get_positions(people: list[str]) -> list[dict]:
	"""The positions that list each person, with their ministry if it is not Inactive, by ministry and position name."""
	# church-scope: stored on the person; same_church keeps it to their own church's and shared positions
	Member = frappe.qb.DocType("Cit Ministry Team Position Person")
	Position = frappe.qb.DocType("Cit Ministry Team Position")
	Ministry = frappe.qb.DocType("Cit Ministry")
	Person = frappe.qb.DocType("Cit Person")
	return (
		frappe.qb.from_(Member)
		.join(Position)
		.on((Position.name == Member.parent) & (Member.parenttype == "Cit Ministry Team Position"))
		.join(Ministry)
		.on(Ministry.name == Position.ministry)
		.join(Person)
		.on(Person.name == Member.person)
		.select(Member.person, Position.name.as_("position"), Position.ministry)
		.distinct()
		.where(Member.person.isin(people) & (Coalesce(Ministry.status, "") != INACTIVE))
		.where(same_church(Position, Person))
		.orderby(Ministry.ministry_name)
		.orderby(Position.position_name)
		.run(as_dict=True)
	)
