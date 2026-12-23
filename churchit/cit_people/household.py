# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Who is in a household and what part they play in it, from the family's roster, and the household's own
emails, phones and addresses.

A household role is Adult (a responsible adult of the household), Other Adult (lives there without
authority over the children, such as a grandparent or a lodger) or Child (a dependent).
"""

import frappe
from frappe import _
from frappe.model.document import Document

from churchit.cit_foundations.doctype.cit_church.cit_church import ADDRESS_FIELDS, address_line
from churchit.cit_people.family_relations import ROLE_OF_TYPE, get_display_type, get_rebased_roles
from churchit.cit_people.membership import living_people_filter
from churchit.contacts import ADDRESS_FIELD, EMAIL_FIELD, PHONE_FIELD
from churchit.portal.realtime import notify

ADULT = "Adult"
OTHER_ADULT = "Other Adult"
CHILD = "Child"
DESCENDANT_ROLES = ("child", "step_child", "grandchild")


def role_of(person: str) -> str | None:
	"""*person*'s household role on their family's roster, or None."""
	family = frappe.db.get_value("Cit Person", person, "family")
	if not family:
		return None
	return (
		frappe.db.get_value(
			"Cit Family Members",
			{"parenttype": "Cit Family", "parent": family, "member": person},
			"household_role",
		)
		or None
	)


def get_household_role(
	is_primary_contact: bool, relationship: str | None, age: int | None, adult_age: int
) -> str | None:
	"""The household role a member's relationship to the primary contact and age decide, or None.

	The primary contact and their spouse are Adults. A child, step-child or grandchild under *adult_age* is a
	Child, and anyone else at or over it is an Other Adult.
	"""
	kinship = ROLE_OF_TYPE.get(relationship)
	if is_primary_contact or kinship == "spouse":
		return ADULT
	if age is None:
		return None
	if age >= adult_age:
		return OTHER_ADULT
	return CHILD if kinship in DESCENDANT_ROLES else None


def get_ages(people: list[str]) -> dict[str, int]:
	"""{person: age} for those of *people* whose age is known: born on a known date, and died on one if they died.

	The column stores an unknown age as 0.
	"""
	if not people:
		return {}
	# church-scope: only the people named, by name
	born = frappe.get_all(
		"Cit Person",
		filters={"name": ("in", people), "birth_date": ("is", "set")},
		fields=["name", "age", "is_deceased", "deceased_date"],
	)
	return {person.name: person.age for person in born if not person.is_deceased or person.deceased_date}


def get_known_adults(people: list[str]) -> set[str]:
	"""Those of *people* whose Life Stage is Adult, without anyone known to be under People Settings' adult age.

	A household role decides the Life Stage before the age does, so a child who is a family's primary contact
	has the Life Stage Adult.
	"""
	# church-scope: only the people named, by name
	adults = frappe.get_all("Cit Person", filters={"name": ("in", people), "life_stage": ADULT}, pluck="name")
	adult_age = frappe.db.get_single_value("Cit People Settings", "adult_age")
	ages = get_ages(adults)
	return {adult for adult in adults if ages.get(adult, adult_age) >= adult_age}


def members(family: str, roles: list[str] | None = None) -> list[str]:
	"""The living people on *family*'s roster, primary contact first, then in roster order.

	With *roles*, only the members holding one of those household roles.
	"""
	Member = frappe.qb.DocType("Cit Family Members")
	Person = frappe.qb.DocType("Cit Person")
	# church-scope: one family's own roster, by name
	query = (
		frappe.qb.from_(Member)
		.join(Person)
		.on(Person.name == Member.member)
		.select(Member.member)
		.where((Member.parenttype == "Cit Family") & (Member.parent == family) & living_people_filter(Person))
		.orderby(Member.idx)
	)
	if roles is not None:
		query = query.where(Member.household_role.isin(roles))
	contact = frappe.db.get_value("Cit Family", family, "primary_contact")
	return sorted(query.run(pluck=True), key=lambda member: member != contact)


def can_edit(user: str, person: str) -> bool:
	"""True when *user* may edit *person*: their own Person, or a Child of a family they are an Adult of."""
	own = user and frappe.db.get_value("Cit Person", {"user": user}, "name")
	if not own:
		return False
	return own == person or person in get_editable_children(user)


def get_editable_children(user: str) -> list[str]:
	"""The living Children of the family *user*'s Person is an Adult of; none when they are not an Adult.

	A Child stays one on the roster until someone changes the role, so a Child known to be at or over People
	Settings' adult age is left out. A Child of unknown age stays in. A Child with an active Pickup Restriction
	that names the *user*'s Person is left out too.
	"""
	own = user and frappe.db.get_value("Cit Person", {"user": user}, ["name", "family"], as_dict=True)
	if not own or not own.family or role_of(own.name) != ADULT:
		return []
	children = members(own.family, [CHILD])
	ages = get_ages(children)
	adult_age = frappe.db.get_single_value("Cit People Settings", "adult_age")
	restricted = get_restricted_children(own.name, children)
	return [
		child
		for child in children
		if child not in restricted and (child not in ages or ages[child] < adult_age)
	]


def get_restricted_children(person: str, children: list[str]) -> set[str]:
	"""Those of *children* whose active Pickup Restriction names *person*."""
	# Imported here: the check-in kiosk imports this module, and the scan of published_fields.py would tell
	# staff that members see the restriction there.
	from churchit.cit_people.doctype.cit_pickup_restriction.cit_pickup_restriction import get_restrictions

	return {row.child for row in get_restrictions(children) if row.restricted_person == person}


def can_add_child(person: str) -> bool:
	"""True when *person* is an Adult of their household and no active Pickup Restriction there names them.

	Otherwise they could add the restricted child again, as a person that no restriction protects.
	"""
	if role_of(person) != ADULT:
		return False
	family = frappe.db.get_value("Cit Person", person, "family")
	return not get_restricted_children(person, members(family))


def get_other_adults(user: str) -> list[str]:
	"""The other living Adults and Other Adults of the family *user*'s Person is an Adult of; none when they are not."""
	own = user and frappe.db.get_value("Cit Person", {"user": user}, ["name", "family"], as_dict=True)
	if not own or not own.family or role_of(own.name) != ADULT:
		return []
	return [adult for adult in members(own.family, [ADULT, OTHER_ADULT]) if adult != own.name]


def salutation(family: str) -> str:
	"""How to address *family* on a letter or label, e.g. "John & Jane Smith", from its living Adults.

	A nickname stands in for the first name. A shared last name is written once, and different ones give
	"John Smith & Jane Doe". A family with no Adult known is addressed by its name.
	"""
	if not family:
		return ""
	adults = members(family, [ADULT])
	if not adults:
		return frappe.db.get_value("Cit Family", family, "family_name") or ""
	# church-scope: one family's own Adults, by name
	names = {
		person.name: person
		for person in frappe.get_all(
			"Cit Person",
			filters={"name": ("in", adults)},
			fields=["name", "first_name", "nickname", "last_name"],
		)
	}
	people = [names[adult] for adult in adults]
	last_names = {person.last_name or "" for person in people}
	if len(last_names) == 1:
		first_names = [person.nickname or person.first_name for person in people]
		return f"{join_names(first_names)} {last_names.pop()}".strip()
	return join_names(
		[f"{person.nickname or person.first_name} {person.last_name or ''}".strip() for person in people]
	)


def get_relationships(family: str, person: str) -> dict | None:
	"""What each other living member of *family* is to *person*, or None when the reader may not read the family.

	The roster holds each member's relationship to the primary contact, so a relationship it cannot tell, such as
	between two grandchildren, is None.
	"""
	doc = frappe.get_doc("Cit Family", family)
	if not doc.has_permission("read"):
		return None

	labels = {row.member: row.relationship_to_primary_contact for row in doc.members}
	contact = doc.primary_contact
	roles = get_rebased_roles(labels, contact, person) if contact and contact != person else {}
	others = [member for member in members(family) if member != person]
	# church-scope: one family's own members, by name
	people = {
		row.name: row
		for row in frappe.get_all(
			"Cit Person", filters={"name": ("in", others)}, fields=["name", "full_name", "gender"]
		)
	}
	return {
		"family": doc.name,
		"family_name": doc.family_name,
		"members": [
			{
				"person": member,
				"full_name": people[member].full_name,
				"relationship": labels.get(member)
				if person == contact
				else get_display_type(roles.get(member), people[member].gender),
			}
			for member in others
		],
	}


def get_contact_details(family: str) -> dict | None:
	"""*family*'s emails, phones and addresses as one line each, or None when the reader may not read it."""
	doc = frappe.get_doc("Cit Family", family)
	if not doc.has_permission("read"):
		return None

	addresses = frappe.get_list(
		"Address",
		filters={"name": ("in", [row.address for row in doc.get(ADDRESS_FIELD)])},
		fields=["name", *ADDRESS_FIELDS],
		limit=0,
	)
	lines = {address.name: address_line(address) for address in addresses}
	return {
		"family": doc.name,
		"family_name": doc.family_name,
		EMAIL_FIELD: [
			get_contact_line(row, row.email_address, row.email_type, "is_primary", "is_bounced")
			for row in doc.get(EMAIL_FIELD)
		],
		PHONE_FIELD: [
			get_contact_line(row, row.phone_number, row.phone_type, "is_primary", "receives_texts")
			for row in doc.get(PHONE_FIELD)
		],
		ADDRESS_FIELD: [
			get_contact_line(
				row,
				lines.get(row.address, row.address),
				row.address_type,
				"is_primary",
				"is_mailing_address",
				"is_returned_mail",
			)
			for row in doc.get(ADDRESS_FIELD)
		],
	}


def get_contact_line(row: Document, value: str, contact_type: str | None, *checks: str) -> str:
	"""*value*, its *contact_type* and the labels of *row*'s ticked *checks*, such as "12 Elm St · Home · Mailing"."""
	labels = [_(row.meta.get_label(check)) for check in checks if row.get(check)]
	return " · ".join(filter(None, [value, contact_type, *labels]))


def join_names(names: list[str]) -> str:
	"""*names* joined as A, as A & B, or as A, B & C."""
	return " & ".join(filter(None, [", ".join(names[:-1]), names[-1]]))


def get_adult_users(family: str) -> set[str]:
	"""The logins of the Adults on *family*'s roster."""
	adults = frappe.db.get_values(
		"Cit Family Members",
		{"parenttype": "Cit Family", "parent": family, "household_role": ADULT},
		"member",
		pluck=True,
	)
	# church-scope: one roster, by name
	users = frappe.get_all(
		"Cit Person", filters={"name": ("in", adults), "user": ("is", "set")}, pluck="user"
	)
	return set(users)


def notify_household(family: str) -> None:
	"""Tell the open app tabs of *family*'s Adults that the household changed."""
	for user in get_adult_users(family):
		notify(user, "household", family)


def notify_check_in(person: str, check_in: str) -> None:
	"""Tell the open app tabs of *person* and their household's Adults that *person* checked in."""
	values = frappe.db.get_value("Cit Person", person, ["user", "family"], as_dict=True)
	users = get_adult_users(values.family) if values and values.family else set()
	if values and values.user:
		users.add(values.user)
	for user in users:
		notify(user, "check-in", check_in)
