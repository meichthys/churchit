# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Server side of the Rolodex page: the people directory as cards."""

import json

import frappe
from frappe.utils import getdate, sbool

from churchit.church_scope import allowed_churches, is_multi_church, is_people_directory_private
from churchit.cit_foundations.doctype.cit_church.cit_church import ADDRESS_FIELDS, address_line
from churchit.cit_people.membership import living_people_filter
from churchit.cit_website.footer import map_url
from churchit.contacts import ADDRESS_DOCTYPE, EMAIL_DOCTYPE, PHONE_DOCTYPE, get_primary_values

PERSON_FIELDS = [
	"name",
	"first_name",
	"last_name",
	"full_name",
	"photo",
	"family",
	"membership",
	"membership_status",
	"age",
	"birth_date",
	"birth_month",
	"birth_day",
	"anniversary",
	"anniversary_year_unknown",
	"church",
]
# A user default rather than Frappe's user settings, which wait in the cache for an
# hourly sync and are lost to any cache clear before it.
SETTINGS_DEFAULT = "rolodex_settings"


@frappe.whitelist(methods=["GET"])
def get_directory() -> dict:
	"""The Rolodex: every living person and family the caller may see, their cards and the filter choices. Reads only.

	`frappe.get_list` applies the reader's churches and the directory privacy
	setting. Child tables carry no church, so they are read only for those people.
	"""
	people = frappe.get_list(
		"Cit Person",
		filters=[living_people_filter()],
		fields=PERSON_FIELDS,
		order_by="last_name asc, first_name asc",
		limit_page_length=0,
	)
	groups = frappe.get_list(
		"Cit Group", fields=["name", "group_name"], order_by="group_name asc", limit_page_length=0
	)
	families = get_families({person.family for person in people if person.family})
	primary_contacts = {family.primary_contact for family in families}
	for person in people:
		person.is_primary_contact = person.name in primary_contacts
	add_contacts(people, "Cit Person")
	add_contacts(families, "Cit Family")
	add_household_addresses(people, families)
	add_card_backs(people, groups)
	churches = get_churches(people)
	return {
		"people": people,
		"families": families,
		"choices": {
			"membership": frappe.get_all("Cit Membership Type", pluck="name", order_by="name asc"),
			"status": frappe.get_all("Cit Member Status", pluck="name", order_by="name asc"),
			"group": [[group.name, group.group_name or group.name] for group in groups],
			"position": frappe.get_all("Cit Position Type", pluck="name", order_by="name asc"),
			"church": churches,
		},
		"own_churches": get_own_churches(churches),
		"settings": get_settings(),
	}


@frappe.whitelist(methods=["POST"])
def save_settings(saved: str | list[str], view: str, filters_open: bool | str) -> None:
	"""Keep the caller's saved Rolodex cards and layout, on every device they sign in from. Changes data."""
	settings = {"saved": list(frappe.parse_json(saved)), "view": view, "filters_open": sbool(filters_open)}
	frappe.defaults.set_user_default(SETTINGS_DEFAULT, json.dumps(settings))


def get_settings():
	"""Read from the row itself: the user-defaults cache is per worker and lags a write."""
	value = frappe.db.get_value(
		"DefaultValue", {"parent": frappe.session.user, "defkey": SETTINGS_DEFAULT}, "defvalue"
	)
	return json.loads(value) if value else {}


def get_families(names):
	if not names:
		return []
	return frappe.get_list(
		"Cit Family",
		filters={"name": ("in", list(names))},
		fields=["name", "family_name", "photo", "primary_contact"],
		limit_page_length=0,
	)


def get_churches(people):
	"""The churches of *people*'s cards, for the church filter; none on a single-church site.

	A shared people directory shows other churches' people too, so their churches are offered with the reader's.
	"""
	names = {person.church for person in people if person.church}
	if not is_multi_church() or not names:
		return []
	# church-scope: only the churches of people the reader already sees
	churches = frappe.get_all(
		"Cit Church",
		filters={"name": ("in", list(names))},
		fields=["name", "church_name"],
		order_by="lft asc",
	)
	return [[church.name, church.church_name] for church in churches]


def get_own_churches(churches):
	"""The reader's own churches among *churches*, which the church filter starts on when the people
	directory is shared; none for a reader of every church or with a private directory."""
	allowed = allowed_churches()
	if allowed is None or is_people_directory_private():
		return []
	return [name for name, _title in churches if name in allowed]


def add_contacts(records, parenttype):
	"""Primary phone, email and one-line address, with a map link, on each record."""
	names = [record.name for record in records]
	phones = get_primary_values(PHONE_DOCTYPE, "phone_number", parenttype, names)
	emails = get_primary_values(EMAIL_DOCTYPE, "email_address", parenttype, names)
	address_names = get_primary_values(ADDRESS_DOCTYPE, "address", parenttype, names)
	addresses = get_address_lines(set(address_names.values()))
	for record in records:
		record.phone = phones.get(record.name)
		record.email = emails.get(record.name)
		record.address = addresses.get(address_names.get(record.name))
		record.map_url = map_url(record.address)


def add_household_addresses(people, families):
	"""Give each of *people* with no address of their own the address of their family, as mailing labels do."""
	by_name = {family.name: family for family in families}
	for person in people:
		family = by_name.get(person.family)
		if family and not person.address:
			person.address, person.map_url = family.address, family.map_url


def get_address_lines(names):
	if not names:
		return {}
	rows = frappe.get_all("Address", filters={"name": ("in", list(names))}, fields=["name", *ADDRESS_FIELDS])
	return {row.name: address_line(row) for row in rows}


def add_card_backs(people, groups):
	"""Current positions and group memberships for the back of each card."""
	names = [person.name for person in people]
	positions = get_current_positions(names)
	memberships = get_memberships(names, [group.name for group in groups])
	for person in people:
		person.positions = positions.get(person.name, [])
		person.groups = memberships.get(person.name, [])


def get_current_positions(names):
	"""Position types held today, per person, in the order the Person form lists them."""
	if not names:
		return {}
	today = getdate()
	rows = frappe.get_all(
		"Cit Position",
		filters={"parenttype": "Cit Person", "parent": ("in", names)},
		fields=["parent", "position", "start_date", "end_date"],
		order_by="idx asc",
	)
	held = {}
	for row in rows:
		if (row.start_date or today) <= today <= (row.end_date or today):
			held.setdefault(row.parent, []).append(row.position)
	return held


def get_memberships(names, groups):
	"""The readable groups each person belongs to; another church's group stays out of view."""
	if not names or not groups:
		return {}
	rows = frappe.get_all(
		"Cit Group Member",
		filters={"parenttype": "Cit Group", "parent": ("in", groups), "person": ("in", names)},
		fields=["parent", "person"],
	)
	memberships = {}
	for row in rows:
		memberships.setdefault(row.person, []).append(row.parent)
	return memberships
