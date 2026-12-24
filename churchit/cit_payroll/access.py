# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Who can see pay, and the window in Churchit Features that turns payroll on.

Church Payroll reads pay. Church Payroll Editor also changes it and runs payroll. Positions give both
(`cit_people/position_profiles.py`) while the Payroll box is on. Turning it on gives people access to pay, so
only a System Manager who works across every church does it, in a window that first names those people.
"""

import frappe
from frappe import _
from frappe.utils import formatdate, get_fullname

from churchit.church_scope import is_feature_enabled, is_multi_church
from churchit.cit_foundations.church_access import has_every_church
from churchit.cit_people.position_profiles import (
	SYSTEM_MANAGER,
	get_profile_rows,
	has_ended,
	is_held_today,
)
from churchit.utils import LONG_DATE_FORMAT

READER = "Church Payroll"
EDITOR = "Church Payroll Editor"
PROFILES = (EDITOR, READER)
FEATURE = "enable_payroll"
TRUSTEE = "Trustee"
# The positions that the window ticks before anybody chose, with the role profile that each gives.
STARTER_POSITIONS = {
	"Treasurer": EDITOR,
	"Pastor": READER,
	"Elder": READER,
	"Deacon": READER,
	"Secretary": READER,
	TRUSTEE: READER,
}


@frappe.whitelist(methods=["GET"])
def get_access() -> dict:
	"""The positions offered for access to pay, their holders, and users with a role by hand. Reads only."""
	refuse_unless_in_charge()
	given = get_given_profiles()
	is_on = is_feature_enabled(FEATURE)
	positions = [
		{
			"position": position,
			"is_editor": profile == EDITOR,
			"is_ticked": position in given or not (given or is_on),
			"holders": get_holders(position),
		}
		for position, profile in get_offered_positions(given).items()
	]
	return {
		"positions": positions,
		"by_hand": get_users_by_hand([row for row in positions if is_on and row["position"] in given]),
	}


@frappe.whitelist(methods=["POST"])
def save_access(positions: str | list[str]) -> None:
	"""Turn payroll on, and let exactly these positions give access to pay. Changes data."""
	refuse_unless_in_charge()
	chosen = frappe.parse_json(positions)
	for position, profile in get_offered_positions(get_given_profiles()).items():
		set_position_profile(position, profile if position in chosen else None)

	if not is_feature_enabled(FEATURE):
		features = frappe.get_single("Cit Features")
		features.set(FEATURE, 1)
		features.save()


def refuse_unless_in_charge() -> None:
	"""Refuse everyone but a System Manager who works across every church."""
	frappe.only_for(SYSTEM_MANAGER, message=True)
	if not has_every_church(frappe.session.user):
		frappe.throw(
			_(
				"{0} apply to every church. Only someone who works across every church can change them."
			).format(_("Cit Features")),
			frappe.PermissionError,
		)


def get_given_profiles() -> dict[str, str]:
	"""{position type: payroll role profile} as they are stored now, whether payroll is on or off."""
	rows = get_profile_rows({"role_profile": ("in", PROFILES)})
	given = {row.parent: READER for row in rows}
	return given | {row.parent: EDITOR for row in rows if row.role_profile == EDITOR}


def get_offered_positions(given: dict[str, str]) -> dict[str, str]:
	"""{position type: payroll role profile} for the window: the starter positions that the site has, with
	Trustee, which `save_access` makes, and each other position that already gives one."""
	existing = {*frappe.get_all("Cit Position Type", pluck="name"), TRUSTEE}
	starters = {name: profile for name, profile in STARTER_POSITIONS.items() if name in existing}
	return starters | given


def get_holders(position: str) -> list[dict]:
	"""The people who hold *position* today, with the login that each would see pay with, and the people with a
	login who hold it from a later day, with that day in `starts_on`."""
	# church-scope: a System Manager across every church decides who can see pay in every church
	rows = frappe.get_all(
		"Cit Position",
		filters={"parenttype": "Cit Person", "position": position},
		fields=["parent", "start_date", "end_date"],
		order_by="start_date desc",  # the earliest start of a person stays in the dict
	)
	starts_on = {row.parent: row.start_date for row in rows if not has_ended(row)}
	starts_on |= {row.parent: None for row in rows if is_held_today(row)}
	people = frappe.get_all(
		"Cit Person",
		filters={"name": ("in", list(starts_on))},
		fields=["name", "full_name", "user", "church"],
		order_by="full_name",
	)
	holders = [
		{
			"person_name": person.full_name,
			"church": get_church_label(person.church),
			"user": user,
			"is_member_only": bool(user) and frappe.db.get_value("User", user, "user_type") == "Website User",
			"starts_on": starts_on[person.name] and formatdate(starts_on[person.name], LONG_DATE_FORMAT),
		}
		for person in people
		for user in [person.user if person.user and is_enabled(person.user) else None]
	]
	return [holder for holder in holders if holder["user"] or not holder["starts_on"]]


def get_users_by_hand(given_positions: list[dict]) -> list[dict]:
	"""The users with a payroll role that none of the *given_positions* gives them. They keep it until a System
	Manager takes it from their User record."""
	given = [
		(holder["user"], row["is_editor"])
		for row in given_positions
		for holder in row["holders"]
		if not holder["starts_on"]
	]
	by_position = {user for user, _is_editor in given}
	editors_by_position = {user for user, is_editor in given if is_editor}
	rows = frappe.get_all(
		"Has Role",
		filters={
			"parenttype": "User",
			"role": ("in", PROFILES),
			"parent": ("not in", ["Administrator", "Guest"]),
		},
		fields=["parent", "role"],
	)
	editors = {row.parent for row in rows if row.role == EDITOR}
	return [
		{"user": user, "full_name": get_fullname(user), "is_editor": user in editors}
		for user in sorted({row.parent for row in rows})
		if is_enabled(user) and user not in (editors_by_position if user in editors else by_position)
	]


def is_enabled(user: str) -> bool:
	return bool(frappe.db.get_value("User", user, "enabled"))


def get_church_label(church: str | None) -> str | None:
	"""The name of *church* on a site with several, else None."""
	return (church and is_multi_church() and frappe.db.get_value("Cit Church", church, "church_name")) or None


def set_position_profile(position: str, profile: str | None) -> None:
	"""Let *position* give the payroll role profile *profile*, or none, and keep its other role profiles."""
	if frappe.db.exists("Cit Position Type", position):
		doc = frappe.get_doc("Cit Position Type", position)
	elif profile:
		doc = frappe.new_doc("Cit Position Type", position=position)
	else:
		return
	before = [row.role_profile for row in doc.role_profiles]
	after = [name for name in before if name not in PROFILES] + ([profile] if profile else [])
	if doc.is_new() or set(before) != set(after):
		doc.set("role_profiles", [{"role_profile": name} for name in after])
		doc.save()
