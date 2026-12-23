# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The role profiles that positions give: the Role Profiles of a Position Type go to the login of each
person who holds the position today, and leave the login when they hold no position that gives them.

New sites give Pastor, Elder and Deacon the Church Discipline profile (`STARTER_PROFILES`). A Person save
syncs its login (`sync_role_profiles`). The daily job and each migrate sync every holder, for positions
that start or end by date (`sync_all_role_profiles`). A change to the Role Profiles of a Position Type
syncs its holders (`sync_holders`). A profile that no position of the person gives stays as it is, so a
System Manager can still give one by hand. The payroll profiles wait for the Payroll box in Churchit Features
(`SWITCHED_PROFILES`): while it is off, no position gives them.

Only a System Manager changes a User's roles, so only a System Manager may start such a position for a
person with a login (`refuse_giving_a_role_profile`), or give a login to a person who holds one: a link,
an invitation or a merge (`refuse_linking_a_holder`). A sign-in does not link a Website User to such a
person, because the office can change the person's email address first.
"""

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.query_builder.functions import Coalesce
from frappe.utils import comma_and, getdate, today

from churchit.church_scope import is_feature_enabled

SYSTEM_MANAGER = "System Manager"
DISCIPLINE = "Church Discipline"
# The Role Profile of each starter Position Type: the pastor, the elders and the deacons open Discipline Cases.
STARTER_PROFILES = {"Pastor": DISCIPLINE, "Elder": DISCIPLINE, "Deacon": DISCIPLINE}
# A role profile that positions give only while its area is on -> the Churchit Features box of the area.
SWITCHED_PROFILES = {"Church Payroll": "enable_payroll", "Church Payroll Editor": "enable_payroll"}


def get_position_profiles(position_types: set[str]) -> dict[str, set[str]]:
	"""{position type: role profiles} of the *position_types* that give any, without those of an area that
	is off."""
	if not position_types:
		return {}
	profiles = {}
	for row in get_profile_rows({"parent": ("in", list(position_types))}):
		feature = SWITCHED_PROFILES.get(row.role_profile)
		if not feature or is_feature_enabled(feature):
			profiles.setdefault(row.parent, set()).add(row.role_profile)
	return profiles


def get_profile_rows(filters: dict) -> list[frappe._dict]:
	"""The Role Profiles rows of the Position Types that match *filters*, each with its type as `parent`."""
	return frappe.get_all(
		"Cit Position Role Profile",
		filters={"parenttype": "Cit Position Type", **filters},
		fields=["parent", "role_profile"],
	)


def give_starter_profile(position_type: str, profile: str) -> None:
	"""A patch gives *position_type* its *profile*, unless it already gives one.

	The row goes in without a link check, because migrate imports the role profiles after the patches. The
	holders get the profile after the migrate (`sync_all_role_profiles`).
	"""
	doc = frappe.get_doc("Cit Position Type", position_type)
	if not doc.role_profiles:
		doc.append("role_profiles", {"role_profile": profile}).db_insert()
		doc.clear_cache()


def list_profiles(profiles: set[str]) -> str:
	"""The names of *profiles* in one sentence part, for a message."""
	return comma_and([frappe.bold(profile) for profile in sorted(profiles)], add_quotes=False)


def is_held_today(row) -> bool:
	"""True when the position *row* has started and has not ended."""
	date = getdate(today())
	return (not row.start_date or getdate(row.start_date) <= date) and not has_ended(row)


def has_ended(row) -> bool:
	"""True when the position *row* ends today or ended before, as an end date set today means."""
	return bool(row.end_date) and getdate(row.end_date) <= getdate(today())


def gives_more_days(row, earlier) -> bool:
	"""True when the position *row* is held on a day, from today on, on which its *earlier* self was not."""
	date = getdate(today())
	start, earlier_start = (max(getdate(each.start_date or date), date) for each in (row, earlier))
	end, earlier_end = (getdate(each.end_date or date.max) for each in (row, earlier))
	return start < earlier_start or end > earlier_end


def get_open_profile_positions(person: Document) -> dict[str, set[str]]:
	"""{position type: role profiles} of *person*'s positions that give any and have not ended."""
	profiles = get_position_profiles({row.position for row in person.positions})
	return {
		row.position: profiles[row.position]
		for row in person.positions
		if row.position in profiles and not has_ended(row)
	}


def refuse_linking_a_holder(person: Document) -> None:
	"""Refuse a user who is not a System Manager a login for *person* while a position of theirs gives a role
	profile: a link, an invitation or a merge with a person who has a login."""
	if SYSTEM_MANAGER in frappe.get_roles():
		return
	for position, profiles in get_open_profile_positions(person).items():
		frappe.throw(
			_(
				"Only a System Manager can link a login to a person who holds the position {0}, because the "
				"position gives the login the role profile {1}."
			).format(frappe.bold(position), list_profiles(profiles)),
			frappe.PermissionError,
		)


def refuse_giving_a_role_profile(person: Document) -> None:
	"""Person validate: refuse a user who is not a System Manager a save that gives *person*'s login a role
	profile: a login link while they hold such a position, or such a position that this save starts, or gives
	for longer than before, while they have a login. The app's own saves pass, but not a web form, whose maker
	picks the fields."""
	is_own_save = person.flags.ignore_permissions and not frappe.flags.in_web_form
	if not person.user or is_own_save:
		return
	before = person.get_doc_before_save()
	if not before or before.user != person.user:
		refuse_linking_a_holder(person)
		return
	if SYSTEM_MANAGER in frappe.get_roles():
		return

	earlier = {row.name: row for row in before.positions}
	profiles = get_open_profile_positions(person)
	for row in person.positions:
		old = earlier.get(row.name)
		was_given = old and old.position == row.position and not gives_more_days(row, old)
		if row.position in profiles and not has_ended(row) and not was_given:
			frappe.throw(
				_(
					"Only a System Manager can give the position {0} to a person who has a login, because the "
					"position gives the login the role profile {1}."
				).format(frappe.bold(row.position), list_profiles(profiles[row.position])),
				frappe.PermissionError,
			)


def sync_role_profiles(person: Document, also_take: frozenset[str] = frozenset()) -> None:
	"""Person on_update: give the login the profiles of the positions held today, and take the profiles of
	the other positions the person has or had, and *also_take*. A login that this save unlinks loses them all."""
	before = person.get_doc_before_save()
	rows = [*person.positions, *(before.positions if before else [])]
	profiles = get_position_profiles({row.position for row in rows})
	had = set(also_take).union(*profiles.values())
	if not had:
		return
	if before and before.user and before.user != person.user:
		set_role_profiles(before.user, give=set(), take=had)
	if person.user:
		held = [row for row in person.positions if is_held_today(row)]
		give = set().union(*(profiles.get(row.position, ()) for row in held))
		set_role_profiles(person.user, give=give, take=had - give)


def take_role_profiles(person: Document) -> None:
	"""Person on_trash: take from the login the profiles that the person's positions gave."""
	if person.user:
		profiles = get_position_profiles({row.position for row in person.positions})
		set_role_profiles(person.user, give=set(), take=set().union(*profiles.values()))


def sync_holders(position_type: str, also_take: set[str]) -> None:
	"""Position Type on_update: after its Role Profiles changed, sync each holder's login and take
	*also_take* from those who hold no other position that gives it."""
	people = frappe.get_all(
		"Cit Position",
		filters={"parenttype": "Cit Person", "position": position_type},
		pluck="parent",
		distinct=True,
	)
	for name in people:
		sync_role_profiles(frappe.get_doc("Cit Person", name), also_take=frozenset(also_take))


def sync_switched_profiles(feature: str) -> None:
	"""Churchit Features on_update: after the box *feature* changed, give the holders the profiles that wait for
	it, or take the ones that their positions gave."""
	switched = [profile for profile, field in SWITCHED_PROFILES.items() if field == feature]
	by_type = {}
	for row in get_profile_rows({"role_profile": ("in", switched)}):
		by_type.setdefault(row.parent, set()).add(row.role_profile)
	for position_type, profiles in by_type.items():
		sync_holders(position_type, profiles)


def sync_all_role_profiles() -> None:
	"""Daily and after each migrate: sync the login of each person who has a position that gives a profile,
	for the positions that started or ended by date since the last sync."""
	# church-scope: a scheduled job over every church; each login gets only its own person's positions
	Position = frappe.qb.DocType("Cit Position")
	Person = frappe.qb.DocType("Cit Person")
	Given = frappe.qb.DocType("Cit Position Role Profile")
	people = (
		frappe.qb.from_(Position)
		.join(Person)
		.on(Person.name == Position.parent)
		.join(Given)
		.on((Given.parent == Position.position) & (Given.parenttype == "Cit Position Type"))
		.select(Person.name)
		.distinct()
		.where(Position.parenttype == "Cit Person")
		.where(Coalesce(Person.user, "") != "")
		.run(pluck=True)
	)
	for name in people:
		sync_role_profiles(frappe.get_doc("Cit Person", name))


def set_role_profiles(user: str, give: set[str], take: set[str]) -> None:
	"""Give *user* each profile in *give* and take each in *take*, saving the User only when that changes it.

	A user whose roles come from profiles gets the profile. A user whose roles were given by hand, such as a
	member who signed up or the setup wizard's first user, gets the profile's roles instead, because Frappe
	drops every role outside the profiles when a user gets a first profile. Frappe also keeps the roles of a
	user left with no profile, so those of the taken profiles go by hand.
	"""
	if user in ("Administrator", "Guest") or not frappe.db.exists("User", user):
		return
	doc = frappe.get_doc("User", user)
	held = {row.role_profile for row in doc.role_profiles}
	roles = {row.role for row in doc.roles}
	if held:
		doc.role_profiles = [row for row in doc.role_profiles if row.role_profile not in take]
		for profile in sorted(give - held):
			doc.append("role_profiles", {"role_profile": profile})
	else:
		doc.append_roles(*get_profile_roles(give))
	if not doc.role_profiles:
		taken_roles = get_profile_roles(take) - get_profile_roles(give)
		doc.roles = [row for row in doc.roles if row.role not in taken_roles]

	if {row.role_profile for row in doc.role_profiles} != held or {row.role for row in doc.roles} != roles:
		doc.save(ignore_permissions=True)


def get_profile_roles(profiles: set[str]) -> set[str]:
	"""The roles of the role *profiles*."""
	if not profiles:
		return set()
	return set(
		frappe.get_all(
			"Has Role", filters={"parenttype": "Role Profile", "parent": ("in", list(profiles))}, pluck="role"
		)
	)
