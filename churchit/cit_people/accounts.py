# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Portal accounts and the people they belong to.

A Website User who signs in proves they hold their email address, because Frappe
sends a new account a link to set its password; there is no other proof to wait for.
"""

import frappe
from frappe import _
from frappe.permissions import is_system_user
from frappe.query_builder.functions import Coalesce

from churchit.church_scope import scoped, session_person
from churchit.cit_ministries.kiosk import KIOSK_ROLE
from churchit.cit_people.doctype.cit_people_settings.cit_people_settings import SHARE_DEFAULTS
from churchit.cit_people.doctype.cit_pickup_restriction.cit_pickup_restriction import get_restrictions
from churchit.cit_people.matching import (
	Profile,
	compare,
	find_matches,
	get_people,
	record_possible_duplicates,
)
from churchit.cit_people.membership import VISITOR, living_people_filter
from churchit.cit_people.position_profiles import get_open_profile_positions
from churchit.contacts import EMAIL_DOCTYPE, EMAIL_FIELD, get_other_holder

# The Person source of the people added for a portal login.
PORTAL = "Portal"

# ERPNext gives these roles to the portal logins of its customers and suppliers, who did not come to church.
ERPNEXT_PARTY_ROLES = {"Customer", "Supplier"}


def link_portal_user(login_manager=None):
	"""on_session_creation: give a Website User who signs in with no Person one.

	The one person of the user's churches who holds the address as their own primary
	email and has no login is linked, unless a position of theirs gives a role profile.
	With none, or only a child with an active Pickup Restriction, a Visitor is added
	and the people who may be them are left for the office; an ERPNext customer or
	supplier gets none.
	With several, nobody is linked and the office sorts them out. A linked user costs
	one query on every later sign-in. A self check-in kiosk is a device, not a person,
	so it gets none.
	"""
	user = frappe.session.user
	# A desk login, even a volunteer's, may be a shared check-in station.
	if user == "Guest" or is_system_user(user) or session_person() or KIOSK_ROLE in frappe.get_roles(user):
		return

	# A failed link must not stop the sign-in; the next sign-in tries again.
	frappe.db.savepoint("link_portal_user")
	try:
		find_or_add_person(user)
	except Exception as error:
		if isinstance(error, frappe.QueryDeadlockError):
			# The database has rolled back the whole transaction, and the savepoint with it.
			frappe.db.rollback()
		else:
			frappe.db.rollback(save_point="link_portal_user")
		frappe.log_error(_("Could not link the portal login {0} to a Person").format(user))


def find_or_add_person(user: str) -> None:
	"""Link *user* to the person who holds their address, add one, or leave the several who hold it for the office.

	A child with an active Pickup Restriction is never linked: the address may be the restricted person's.
	"""
	details = frappe.db.get_value("User", user, ["email", "first_name", "last_name"], as_dict=True)
	holders = get_unlinked_holders(details.email)
	if len(holders) > 1:
		record_holders_as_duplicates(holders)
	elif holders and not get_restrictions(holders):
		# A System Manager links a person whose position would give the login a role profile.
		if not get_open_profile_positions(frappe.get_doc("Cit Person", holders[0])):
			link_person(holders[0], user)
	elif ERPNEXT_PARTY_ROLES.isdisjoint(frappe.get_roles(user)):
		add_person(user, details)


def get_unlinked_holders(email: str) -> list[str]:
	"""Living people of the session user's churches with *email* as their own primary address and no login."""
	Person = frappe.qb.DocType("Cit Person")
	Email = frappe.qb.DocType(EMAIL_DOCTYPE)
	query = (
		frappe.qb.from_(Person)
		.join(Email)
		.on(
			(Email.parent == Person.name)
			& (Email.parenttype == "Cit Person")
			& (Email.parentfield == EMAIL_FIELD)
		)
		.select(Person.name)
		.distinct()
		.where((Email.email_address == email) & (Email.is_primary == 1))
		.where(Coalesce(Email.shared_from, "") == "")
		.where(Coalesce(Person.user, "") == "")
		.where(living_people_filter(Person))
		.orderby(Person.name)
	)
	return scoped(query, Person, {}).run(pluck=True)


def link_person(person: str, user: str) -> None:
	"""Set *user* as the portal login of *person*, and point the user's church at the person's.

	The user is the session's portal member, who may not change their own Portal User
	through a save, so the field is set directly.
	"""
	doc = frappe.get_doc("Cit Person", person)
	doc.db_set("user", user)
	doc.sync_church_permission()


def add_person(user: str, details: frappe._dict) -> str:
	"""Add a Visitor for *user*, in the church the user signed up at, and record who they may duplicate.

	An address another person holds is shared from them, as on a Connection Card.
	"""
	person = frappe.get_doc(
		{
			"doctype": "Cit Person",
			"first_name": details.first_name,
			"last_name": details.last_name,
			"membership": VISITOR,
			"source": PORTAL,
			"user": user,
			# They never saw the member directory's choices, so they share nothing in it.
			**dict.fromkeys(SHARE_DEFAULTS, 0),
		}
	)
	person.append(
		EMAIL_FIELD,
		{
			"email_address": details.email,
			"shared_from_type": person.doctype,
			"shared_from": get_other_holder(person, EMAIL_DOCTYPE, "email_address", details.email),
		},
	)
	person.insert(ignore_permissions=True)

	candidate = {"first_name": details.first_name, "last_name": details.last_name, "emails": [details.email]}
	record_possible_duplicates(
		person.name, find_matches(candidate, church=person.church, exclude=person.name)
	)
	return person.name


def record_holders_as_duplicates(holders: list[str]) -> None:
	"""Pair the first of the people who hold one address with each of the others, scored by the matcher."""
	# church-scope: names people get_unlinked_holders found inside the user's churches
	Person = frappe.qb.DocType("Cit Person")
	first, *others = get_people(condition=Person.name.isin(holders))
	profile = Profile.from_record(first)
	record_possible_duplicates(
		first.name, [compare(profile, Profile.from_record(other), other.name) for other in others]
	)
