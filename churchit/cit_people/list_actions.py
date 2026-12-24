# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The actions on the people or households picked in the Person and Family lists, and so in a smart list.

Each function takes names from the browser, so it checks the caller's right on every record named.
"""

import frappe
from frappe import _

from churchit.cit_communications.consent import allowed_people, people_with_email, refused_values
from churchit.cit_communications.doctype.cit_communication_consent.cit_communication_consent import EMAIL
from churchit.cit_communications.doctype.cit_email.cit_email import CHOSEN_PEOPLE
from churchit.cit_people.household import ADULT, members
from churchit.cit_people.membership import INACTIVE
from churchit.cit_people.message_readers import get_household_members, get_message_readers
from churchit.contacts import get_primary_emails


@frappe.whitelist(methods=["GET", "POST"])
def get_people_emails(people: str | list[str]) -> frappe._dict:
	"""The primary emails of *people*, each once, and the names of those with none or who refuse email. Reads only.

	The caller needs the Email permission on each person. The Adults who get a child's messages stand in for a
	child with an active Pickup Restriction (`message_readers.get_message_readers`).
	"""
	people = get_permitted("Cit Person", people, "email")
	chosen = set(people)
	readers = {
		person: [reader for reader in found if reader in chosen or may_email(reader)]
		for person, found in get_message_readers(people, EMAIL).items()
	}
	allowed = allowed_people([reader for found in readers.values() for reader in found], EMAIL)
	# Named by the person picked, so that nobody learns who stands in for them.
	refused = [person for person in people if readers[person] and not allowed.intersection(readers[person])]
	primary_emails = get_primary_emails("Cit Person", list(allowed))
	emails = {
		person: [primary_emails[reader] for reader in found if reader in primary_emails]
		for person, found in readers.items()
	}
	without_email = [person for person in people if not emails[person] and person not in refused]
	titles = get_titles("Cit Person", refused + without_email)
	return frappe._dict(
		emails=list(dict.fromkeys(email for person in people for email in emails[person])),
		without_email=[titles[person] for person in without_email],
		refused=[titles[person] for person in refused],
	)


@frappe.whitelist(methods=["GET", "POST"])
def get_household_emails(families: str | list[str]) -> frappe._dict:
	"""The email of each of *families* or its primary contact, and the households with none or that refuse email. Reads only.

	A household's own address goes out while someone holding it allows email, or, when no person
	holds it, someone in the household does. Otherwise its primary contact's address is tried.
	"""
	families = get_permitted("Cit Family", families, "email")
	own_emails = get_primary_emails("Cit Family", families)
	# church-scope: only the families named, each checked above
	rows = frappe.get_all(
		"Cit Family", filters={"name": ("in", families)}, fields=["name", "primary_contact"], as_list=True
	)
	contacts = {family: contact for family, contact in rows if contact and may_email(contact)}
	contact_emails = get_primary_emails("Cit Person", list(contacts.values()))
	candidates = {
		family: list(filter(None, (own_emails.get(family), contact_emails.get(contacts.get(family)))))
		for family in families
	}
	refused_emails = refused_values([email for found in candidates.values() for email in found], EMAIL)
	refused_emails |= {
		email
		for family, email in own_emails.items()
		if not people_with_email(email) and not allowed_people(members(family), EMAIL)
	}
	emails = {
		family: next((email for email in found if email not in refused_emails), None)
		for family, found in candidates.items()
	}
	refused = [family for family, found in candidates.items() if found and not emails[family]]

	result = get_email_list("Cit Family", [family for family in families if family not in refused], emails)
	titles = get_titles("Cit Family", refused)
	result.refused = [titles[family] for family in refused]
	return result


@frappe.whitelist(methods=["GET", "POST"])
def get_household_adult_emails(people: str | list[str]) -> frappe._dict:
	"""The emails of the Adults in *people*'s households, each address once. Reads only.

	Also names the Adults with no email or who refuse email, and those of *people* whose household
	has no Adult on file. A Pickup Restriction on one of *people* leaves some Adults out
	(`message_readers.get_household_members`).
	"""
	people = get_permitted("Cit Person", people, "email")
	# church-scope: only the people named, each checked above
	families = dict(
		frappe.get_all(
			"Cit Person", filters={"name": ("in", people)}, fields=["name", "family"], as_list=True
		)
	)
	adults_of = {
		family: [adult for adult in adults if may_email(adult)]
		for family, adults in get_household_members(people, [ADULT], EMAIL).items()
	}
	adults = list(dict.fromkeys(adult for found in adults_of.values() for adult in found))
	allowed, refused = split_by_email_consent(adults)
	result = get_email_list("Cit Person", allowed, get_primary_emails("Cit Person", allowed))
	result.refused = refused
	without_adults = [person for person in people if not adults_of.get(families[person])]
	titles = get_titles("Cit Person", without_adults)
	result.without_adults = [titles[person] for person in without_adults]
	return result


@frappe.whitelist(methods=["POST"])
def new_church_email(people: str | list[str]) -> str:
	"""Save a draft Church Email to *people* and return its name, for the caller to write and send. Changes data."""
	people = get_permitted("Cit Person", people, "email")
	email = frappe.get_doc(
		{
			"doctype": "Cit Email",
			"send_to": CHOSEN_PEOPLE,
			"people": [{"person": person} for person in people],
		}
	)
	# The subject and message are written on the form that opens next.
	email.flags.ignore_mandatory = True
	return email.insert().name


@frappe.whitelist(methods=["POST"])
def mark_inactive(people: str | list[str], reason: str) -> frappe._dict:
	"""Make each of *people* who is not Inactive yet Inactive for *reason*, and count both. Changes data.

	Inactive Since is set on save. The caller needs write on each person.
	"""
	if not frappe.db.exists("Cit Inactive Reason", reason):
		frappe.throw(_("Pick an Inactive Reason."))
	docs = [frappe.get_doc("Cit Person", person) for person in parse_names(people)]
	for doc in docs:
		doc.check_permission("write")

	active = [doc for doc in docs if doc.membership_status != INACTIVE]
	for doc in active:
		doc.membership_status = INACTIVE
		doc.inactive_reason = reason
		doc.save()
	return frappe._dict(marked=len(active), already_inactive=len(docs) - len(active))


def parse_names(names: str | list[str]) -> list[str]:
	"""Record names sent by the browser, each once, in the order given.

	A dict or a list among them, which Frappe would search with, raises TypeError.
	"""
	return list(dict.fromkeys(frappe.parse_json(names)))


def get_permitted(doctype: str, names: str | list[str], ptype: str) -> list[str]:
	"""*names* parsed, after refusing the whole call if the user may not *ptype* any one of them."""
	names = parse_names(names)
	for name in names:
		frappe.has_permission(doctype, ptype, doc=name, throw=True)
	return names


def may_email(person: str) -> bool:
	return frappe.has_permission("Cit Person", "email", doc=person)


def split_by_email_consent(people: list[str]) -> tuple[list[str], list[str]]:
	"""*people* who allow email for every purpose, and the titles of those who do not."""
	allowed = allowed_people(people, EMAIL)
	refused = [person for person in people if person not in allowed]
	titles = get_titles("Cit Person", refused)
	return [person for person in people if person in allowed], [titles[person] for person in refused]


def get_email_list(doctype: str, names: list[str], emails: dict[str, str]) -> frappe._dict:
	"""The addresses in *emails* ({name: address}) in the order of *names*, each once, and who has none."""
	without = [name for name in names if not emails.get(name)]
	titles = get_titles(doctype, without)
	return frappe._dict(
		emails=list(dict.fromkeys(emails[name] for name in names if emails.get(name))),
		without_email=[titles[name] for name in without],
	)


def get_titles(doctype: str, names: list[str]) -> dict[str, str]:
	"""{name: title} for *names*, records the caller was already allowed."""
	if not names:
		return {}
	title_field = frappe.get_meta(doctype).get_title_field()
	# church-scope: only records already permission-checked, by name
	rows = frappe.get_all(
		doctype, filters={"name": ("in", names)}, fields=["name", title_field], as_list=True
	)
	return {name: title or name for name, title in rows}
