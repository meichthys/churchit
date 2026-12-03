# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The Check-In Station's Team tab: the people who serve at an Event, checked in as volunteers."""

import frappe

from churchit.cit_ministries.doctype.cit_ministry_team_assignment.cit_ministry_team_assignment import ACCEPTED


@frappe.whitelist(methods=["GET"])
def get_team(event: str) -> list[dict]:
	"""The people serving at *event*, their positions, and whether each is checked in. Reads only.

	Serving means an Accepted assignment.
	"""
	frappe.has_permission("Cit Event Check-In", "create", throw=True)
	frappe.has_permission("Cit Event", doc=event, throw=True)
	# church-scope: keyed to one Event the caller may read; Church Check-In has no DocPerm on assignments
	team = frappe.get_all(
		"Cit Ministry Team Assignment",
		filters={"event": event, "status": ACCEPTED},
		fields=["person", "person_name", "position.title as position"],
		order_by="person_name asc",
	)
	if not team:
		return team

	# church-scope: the roster of the same Event
	checked_in = set(
		frappe.get_all(
			"Cit Event Check-In",
			filters={"event": event, "person": ("in", [row.person for row in team])},
			pluck="person",
		)
	)
	for row in team:
		row.is_checked_in = row.person in checked_in
	return team


def get_position(person: str, event: str) -> str | None:
	"""The title of each position *person* accepted at *event*, for their volunteer name tag."""
	# church-scope: the check-in being printed names both, and the caller may read it
	rows = frappe.get_all(
		"Cit Ministry Team Assignment",
		filters={"event": event, "person": person, "status": ACCEPTED},
		fields=["position.title as title"],
		order_by="creation asc",
	)
	return ", ".join(row.title for row in rows) or None
