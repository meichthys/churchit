# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Who gets the messages meant for a person.

That is the person, except for a child with an active Pickup Restriction. The restricted person may read that
child's inbox or phone, so the child's messages go to the household Adults whom the restriction leaves.
"""

import frappe

from churchit.cit_communications.doctype.cit_communication_consent.cit_communication_consent import EMAIL, SMS
from churchit.cit_people.doctype.cit_pickup_restriction.cit_pickup_restriction import get_restrictions
from churchit.cit_people.household import ADULT, get_ages, members
from churchit.contacts import (
	EMAIL_DOCTYPE,
	PHONE_DOCTYPE,
	contact_key,
	get_primary_emails,
	get_text_numbers,
)


def get_restricted_people(children: list[str]) -> set[str]:
	"""The people whom the active Pickup Restrictions on *children* name.

	A typed Restricted Name counts as the person of exactly that name in the child's own household.
	"""
	restrictions = get_restrictions(children)
	restricted = {row.restricted_person for row in restrictions if row.restricted_person}
	for row in restrictions:
		family = not row.restricted_person and frappe.db.get_value("Cit Person", row.child, "family")
		if family:
			name = row.restricted_name.strip()
			# church-scope: one household's own people, by name
			restricted.update(
				frappe.get_all(
					"Cit Person",
					filters={"family": family},
					or_filters={"full_name": name, "display_name": name},
					pluck="name",
				)
			)
	return restricted


def keep_unrestricted(people: list[str], children: list[str], channel: str | None = None) -> list[str]:
	"""Those of *people* whom no active Pickup Restriction on *children* names.

	With *channel*, leaves out too anyone whose email address or phone number a restricted person holds as well,
	and so reads.
	"""
	restricted = get_restricted_people(children)
	kept = [person for person in people if person not in restricted]
	if channel == EMAIL:
		doctype, column, addresses = EMAIL_DOCTYPE, "email_address", get_primary_emails("Cit Person", kept)
	elif channel == SMS:
		numbers = get_text_numbers("Cit Person", kept, use_other_numbers=True)
		doctype, column, addresses = PHONE_DOCTYPE, "phone_number", numbers
	else:
		return kept

	# church-scope: the restricted people's own addresses, only compared with the others'
	held = frappe.get_all(
		doctype, filters={"parenttype": "Cit Person", "parent": ("in", list(restricted))}, pluck=column
	)
	closed = {contact_key(doctype, value) for value in held if value}
	return [
		person
		for person in kept
		if person not in addresses or contact_key(doctype, addresses[person]) not in closed
	]


def get_protected_children(people: list[str]) -> set[str]:
	"""Those of *people* with an active Pickup Restriction, whom the church may not message directly.

	Leaves out someone known to be at or over People Settings' adult age.
	"""
	restricted = {row.child for row in get_restrictions(people)}
	adult_age = frappe.db.get_single_value("Cit People Settings", "adult_age")
	ages = get_ages(list(restricted))
	return {child for child in restricted if not adult_age or ages.get(child, 0) < adult_age}


def get_message_readers(people: list[str], channel: str) -> dict[str, list[str]]:
	"""{person: who gets the messages meant for them on *channel*}, for each of *people*.

	A child with an active Pickup Restriction gives way to `get_adult_readers`, and to nobody when there is none.
	"""
	protected = get_protected_children(people)
	return {
		person: get_adult_readers(person, channel) if person in protected else [person] for person in people
	}


def get_adult_readers(child: str, channel: str | None = None) -> list[str]:
	"""The Adults of *child*'s household whom its Pickup Restrictions leave (`keep_unrestricted`), none once it died."""
	values = frappe.db.get_value("Cit Person", child, ["family", "is_deceased"], as_dict=True)
	if values.is_deceased or not values.family:
		return []
	adults = [adult for adult in members(values.family, [ADULT]) if adult != child]
	return keep_unrestricted(adults, [child], channel)


def get_household_members(people: list[str], roles: list[str] | None, channel: str) -> dict[str, list[str]]:
	"""{family: its living members holding one of *roles*} for the households of *people*.

	For a child among *people* with an active Pickup Restriction, leaves out the members of the child's household
	that `keep_unrestricted` leaves out.
	"""
	protected = get_protected_children(people)
	children: dict[str, list[str]] = {}
	# church-scope: only the people named, by name
	for person in frappe.get_all(
		"Cit Person", filters={"name": ("in", people), "family": ("is", "set")}, fields=["name", "family"]
	):
		children.setdefault(person.family, []).extend({person.name} & protected)
	return {
		family: keep_unrestricted(members(family, roles), found, channel) if found else members(family, roles)
		for family, found in children.items()
	}


def get_message_emails(people: list[str]) -> dict[str, list[str]]:
	"""{person: where the emails meant for them go} for those of *people* with an address (`get_message_readers`)."""
	readers = get_message_readers(people, EMAIL)
	emails = get_primary_emails(
		"Cit Person", list({reader for found in readers.values() for reader in found})
	)
	return {
		person: list(dict.fromkeys(emails[reader] for reader in found if reader in emails))
		for person, found in readers.items()
		if any(reader in emails for reader in found)
	}


def get_message_email(person: str) -> str | None:
	"""The first address of `get_message_emails` for *person*, for a record that keeps one."""
	return next(iter(get_message_emails([person]).get(person, [])), None)
