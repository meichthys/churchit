# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Shared helpers for the multi-value contact tables.

Person, Family and Missionary each carry the same three child tables:

    emails     -> Email Address    (email_address, email_type, is_primary)
    phones     -> Phone Number     (phone_number, phone_type, is_primary)
    addresses  -> Postal Address   (address, address_type, is_mailing_address, is_primary)

"The" email / phone / address for a record is resolved through this module:
from a loaded document (:func:`pick`), with a lookup (:func:`get_primary_email`
and friends), or inside a report query (:func:`primary_email_query` and
friends). Only Person keeps a copy, of its primary email and phone, for its list
and preview (`derived.sync_derived`).

The type of a contact row ("Home", "Work", ...) is a link to a user-editable
lookup doctype, so no code in this app may branch on a specific type name.
Which row the church actually uses is carried by the ``is_primary`` flag. For
addresses only, ``is_mailing_address`` says where paper mail goes. For phones
only, ``receives_texts`` says which numbers can get texts; a new row takes it
from its Phone Type (:func:`set_receives_texts`).

An email address or phone number identifies one person, so it may sit on one
record of each doctype only. Anyone else using it, such as a spouse on a
shared email, carries it on a row whose ``shared_from`` names the record it belongs to (see
:func:`get_other_holder`).
"""

import re

import frappe
import phonenumbers
from frappe import N_, _
from frappe.utils import cint, get_link_to_form
from pypika import Order

# Parent fieldname -> child doctype
EMAIL_FIELD = "emails"
PHONE_FIELD = "phones"
ADDRESS_FIELD = "addresses"

EMAIL_DOCTYPE = "Cit Email Address"
PHONE_DOCTYPE = "Cit Phone Number"
ADDRESS_DOCTYPE = "Cit Postal Address"

# Doctypes that carry the contact tables. Used to bound the parenttype that can
# reach the SQL builders below.
CONTACT_PARENTS = ("Cit Person", "Cit Family", "Cit Missionary", "Cit Missionary Agency")

# (parent fieldname, child doctype, value fieldname, label) for the three tables
CONTACT_TABLES = (
	(EMAIL_FIELD, EMAIL_DOCTYPE, "email_address", N_("email address")),
	(PHONE_FIELD, PHONE_DOCTYPE, "phone_number", N_("phone number")),
	(ADDRESS_FIELD, ADDRESS_DOCTYPE, "address", N_("address")),
)

# Tables whose values identify one person. A household shares its address, so it is not here.
UNIQUE_CONTACT_FIELDS = (EMAIL_FIELD, PHONE_FIELD)
# Child doctype -> value fieldname for those tables
UNIQUE_VALUE_FIELDS = {EMAIL_DOCTYPE: "email_address", PHONE_DOCTYPE: "phone_number"}


# Sane starting points for the three type lookups. Churches are free to rename,
# delete or add to these, because nothing in this app matches on a type name.
DEFAULT_EMAIL_TYPES = ("Home", "Work", "Other")
DEFAULT_PHONE_TYPES = ("Mobile", "Home", "Work", "Other")
DEFAULT_ADDRESS_TYPES = ("Home", "Work", "Other")
# Default phone types whose new numbers start unable to get texts
NO_TEXT_PHONE_TYPES = ("Home",)

# Types the field defaults point at. Kept in sync with the ``default`` on the
# child doctypes, and used by the migration patch to classify existing data.
DEFAULT_EMAIL_TYPE = "Home"
DEFAULT_PHONE_TYPE = "Mobile"
DEFAULT_ADDRESS_TYPE = "Home"
OTHER_ADDRESS_TYPE = "Other"


def create_default_contact_types():
	"""Seed the Email / Phone / Address Type lookups. Safe to re-run."""
	for doctype, defaults in (
		("Cit Email Type", DEFAULT_EMAIL_TYPES),
		("Cit Phone Type", DEFAULT_PHONE_TYPES),
		("Cit Address Type", DEFAULT_ADDRESS_TYPES),
	):
		if not frappe.db.exists("DocType", doctype):
			continue
		for type_name in defaults:
			if frappe.db.exists(doctype, type_name):
				continue
			values = {"doctype": doctype, "type": type_name}
			if doctype == "Cit Phone Type":
				values["receives_texts"] = type_name not in NO_TEXT_PHONE_TYPES
			frappe.get_doc(values).insert(ignore_permissions=True)


# ---------------------------------------------------------------------------
# Reading from a loaded document
# ---------------------------------------------------------------------------


def pick(rows, fieldname, flag="is_primary"):
	"""Return *fieldname* from the row flagged *flag*, falling back to the first row.

	The fallback matters: a record whose rows were created outside the form (a
	data import, a patch) may have no flag set at all, and callers still want
	the one address on file rather than nothing.
	"""
	if not rows:
		return None
	row = next((r for r in rows if r.get(flag)), rows[0])
	return row.get(fieldname)


def primary_email(doc):
	"""Primary email address of a loaded Person / Family / Missionary."""
	return pick(doc.get(EMAIL_FIELD), "email_address")


def primary_phone(doc):
	"""Primary phone number of a loaded Person / Family / Missionary."""
	return pick(doc.get(PHONE_FIELD), "phone_number")


def primary_address(doc):
	"""Name of the primary Address of a loaded Person / Family / Missionary."""
	return pick(doc.get(ADDRESS_FIELD), "address")


def mailing_address(doc):
	"""Name of the Address paper mail should go to.

	Falls back to the primary address when no row is flagged as a mailing
	address, so a record with a single address always has somewhere to mail to.
	"""
	rows = doc.get(ADDRESS_FIELD)
	if not rows:
		return None
	row = next((r for r in rows if r.get("is_mailing_address")), None)
	return row.address if row else primary_address(doc)


# ---------------------------------------------------------------------------
# Lookups by name
# ---------------------------------------------------------------------------


def _lookup(child_doctype, value_field, parenttype, parent, flag="is_primary"):
	if not parent:
		return None
	rows = frappe.get_all(
		child_doctype,
		filters={"parenttype": parenttype, "parent": parent},
		fields=[value_field, flag, "idx"],
		order_by=f"{flag} desc, idx asc",
		limit=1,
	)
	return rows[0].get(value_field) if rows else None


def get_primary_email(parenttype, parent):
	"""Primary email address of *parent*, or ``None``."""
	return _lookup(EMAIL_DOCTYPE, "email_address", parenttype, parent)


def get_primary_phone(parenttype, parent):
	"""Primary phone number of *parent*, or ``None``."""
	return _lookup(PHONE_DOCTYPE, "phone_number", parenttype, parent)


def get_text_numbers(parenttype: str, parents: list[str], use_other_numbers: bool = False) -> dict[str, str]:
	"""Map ``{parent: number}`` of where each of *parents* gets texts.

	That is the primary phone when it receives texts. When it does not, it is the first phone that
	does if *use_other_numbers*, else nothing.
	"""
	parents = [parent for parent in parents or [] if parent]
	if not parents:
		return {}
	rows = frappe.get_all(
		PHONE_DOCTYPE,
		filters={"parenttype": parenttype, "parent": ("in", parents)},
		fields=["parent", "phone_number", "receives_texts"],
		order_by="is_primary desc, idx asc",
	)
	phones = {}
	for row in rows:
		phones.setdefault(row.parent, []).append(row)

	numbers = {}
	for parent, rows in phones.items():
		candidates = rows if use_other_numbers else rows[:1]
		number = next(
			(row.phone_number for row in candidates if row.receives_texts and row.phone_number), None
		)
		if number:
			numbers[parent] = number
	return numbers


def get_primary_address(parenttype, parent):
	"""Name of the primary Address of *parent*, or ``None``."""
	return _lookup(ADDRESS_DOCTYPE, "address", parenttype, parent)


def get_mailing_address(parenttype, parent):
	"""Name of the Address paper mail for *parent* should go to, or ``None``."""
	return _lookup(ADDRESS_DOCTYPE, "address", parenttype, parent, flag="is_mailing_address") or (
		get_primary_address(parenttype, parent)
	)


def get_primary_emails(parenttype, parents):
	"""Map ``{parent: primary email}`` for many records in one query."""
	return get_primary_values(EMAIL_DOCTYPE, "email_address", parenttype, parents)


def get_primary_values(child_doctype, value_field, parenttype, parents):
	"""Map ``{parent: primary value}`` of one contact table for many records in one query.

	Records with nothing on file are absent from the map. Rows are ordered so
	the primary one is written last and therefore wins.
	"""
	parents = [p for p in (parents or []) if p]
	if not parents:
		return {}
	rows = frappe.get_all(
		child_doctype,
		filters={"parenttype": parenttype, "parent": ("in", parents)},
		fields=["parent", value_field],
		order_by="is_primary asc, idx desc",
	)
	return {row.parent: row[value_field] for row in rows if row[value_field]}


# ---------------------------------------------------------------------------
# Query Builder subqueries for reports
# ---------------------------------------------------------------------------


def _primary_subquery(child_doctype, value_field, parent, parenttype, flag="is_primary"):
	"""Correlated Query Builder subquery returning one contact value per parent row.

	*parent* is the ``frappe.qb.DocType`` of the outer query, so the subquery
	correlates against whatever row that query is on.
	"""
	if parenttype not in CONTACT_PARENTS:
		frappe.throw(_("{0} does not carry contact tables").format(parenttype))

	child = frappe.qb.DocType(child_doctype)
	return (
		frappe.qb.from_(child)
		.select(child[value_field])
		.where((child.parenttype == parenttype) & (child.parent == parent.name))
		.orderby(child[flag], order=Order.desc)
		.orderby(child.idx)
		.limit(1)
	)


def primary_email_query(parent, parenttype="Cit Person"):
	"""Subquery for the primary email of the row *parent* is on."""
	return _primary_subquery(EMAIL_DOCTYPE, "email_address", parent, parenttype)


def primary_phone_query(parent, parenttype="Cit Person"):
	"""Subquery for the primary phone of the row *parent* is on."""
	return _primary_subquery(PHONE_DOCTYPE, "phone_number", parent, parenttype)


def primary_address_query(parent, parenttype="Cit Person"):
	"""Subquery for the primary Address name of the row *parent* is on."""
	return _primary_subquery(ADDRESS_DOCTYPE, "address", parent, parenttype)


# ---------------------------------------------------------------------------
# Validation, shared by every doctype that carries the contact tables
# ---------------------------------------------------------------------------


def validate_contact_tables(doc):
	"""Keep the three contact tables internally consistent.

	Trims values, rejects duplicates within a record, makes sure each table
	has exactly one primary row (and, for addresses, at most one mailing row),
	formats each phone number and keeps its digits, and unticks Bounced on an email
	row whose address changed.
	Flags are corrected rather than rejected so that data imports and the sample
	data loader never fail on a missing checkbox.
	"""
	before = doc.get_doc_before_save()

	for fieldname, child_doctype, value_field, label in CONTACT_TABLES:
		rows = doc.get(fieldname) or []
		_trim_values(rows, value_field)
		_reject_duplicates(rows, child_doctype, value_field, label)
		if fieldname in UNIQUE_CONTACT_FIELDS:
			_validate_values_held_elsewhere(doc, before, fieldname, child_doctype, value_field, label)
		_ensure_single_flag(
			rows,
			"is_primary",
			_flagged_before(before, fieldname, "is_primary"),
			default_to_first=True,
		)

	_ensure_single_flag(
		doc.get(ADDRESS_FIELD) or [],
		"is_mailing_address",
		_flagged_before(before, ADDRESS_FIELD, "is_mailing_address"),
		default_to_first=False,
	)
	emails = doc.get(EMAIL_FIELD) or []
	sync_notification_addresses(emails)
	clear_bounced_on_change(emails, before)
	for row in doc.get(PHONE_FIELD) or []:
		row.phone_number = format_phone_number(row.phone_number)
		row.digits = phone_digits(row.phone_number)
		set_receives_texts(row)


def set_receives_texts(row) -> None:
	"""Set Texts (`receives_texts`) on a phone row from its Phone Type when the row is new or its type changed.

	`texts_from_type` names the type that set it last, so a tick the user changes afterward stays.
	"""
	if row.texts_from_type == row.phone_type:
		return
	if row.phone_type:
		row.receives_texts = cint(frappe.db.get_value("Cit Phone Type", row.phone_type, "receives_texts"))
	row.texts_from_type = row.phone_type


def _flagged_before(before, fieldname, flag):
	"""Names of the rows that already carried *flag* at the last save."""
	if not before:
		return frozenset()
	return frozenset(row.name for row in (before.get(fieldname) or []) if row.get(flag))


def sync_notification_addresses(rows):
	"""Mirror the primary address into ``notification_address``, blanking the rest.

	A Frappe Notification can aim at a child table field ("field,table"), but it
	walks every row of that table and cannot filter them, so pointing it at
	``email_address`` would mail a member at all their addresses at once.
	Pointing it at ``notification_address`` instead walks the same rows and finds
	a value on the primary one only, because Frappe skips rows whose value is not
	a valid email. The result is a single recipient, in To: rather than Cc:.
	"""
	for row in rows:
		row.set("notification_address", row.get("email_address") if row.get("is_primary") else None)


def clear_bounced_on_change(rows, before):
	"""Untick Bounced on each email row whose address is not the one saved last time."""
	saved = _saved_values(before, EMAIL_FIELD, EMAIL_DOCTYPE, "email_address")
	for row in rows:
		key = contact_key(EMAIL_DOCTYPE, row.get("email_address") or "")
		if row.get("is_bounced") and row.name in saved and saved[row.name][0] != key:
			row.is_bounced = 0


def _trim_values(rows, value_field):
	for row in rows:
		value = row.get(value_field)
		if isinstance(value, str):
			row.set(value_field, value.strip())


def phone_digits(value: str | None) -> str:
	"""The digits of a phone number, which Phone Number keeps in `digits` so it can be found however it was typed."""
	return re.sub(r"\D", "", value or "")


def format_phone_number(value: str | None) -> str | None:
	"""*value* in its country's standard format, such as (202) 555-0123, or as typed when it is not valid.

	A number with no country code is in the site's country (System Settings). The digits never change: a number
	typed with its country code keeps it, in the international format, so texts still reach it.
	"""
	if not value:
		return value
	country = frappe.db.get_default("country")
	region = country and frappe.get_cached_value("Country", country, "code")
	try:
		number = phonenumbers.parse(value, region.upper() if region else None)
	except phonenumbers.NumberParseException:
		return value
	if not phonenumbers.is_valid_number(number):
		return value

	digits = phone_digits(value)
	for style in (phonenumbers.PhoneNumberFormat.NATIONAL, phonenumbers.PhoneNumberFormat.INTERNATIONAL):
		formatted = phonenumbers.format_number(number, style)
		if phone_digits(formatted) == digits:
			return formatted
	return value


def contact_key(child_doctype, value):
	"""Comparison key for a contact value: a phone number by its digits, anything else case-insensitively."""
	if child_doctype == PHONE_DOCTYPE:
		digits = phone_digits(value)
		if digits:
			return digits
	return value.lower()


def _reject_duplicates(rows, child_doctype, value_field, label):
	seen = set()
	for row in rows:
		value = row.get(value_field)
		if not value:
			continue
		key = contact_key(child_doctype, value)
		if key in seen:
			frappe.throw(
				_("{0} is listed twice. Please remove the duplicate {1}.").format(
					frappe.bold(value), _(label)
				),
				title=_("Duplicate {0}").format(_(label.title())),
			)
		seen.add(key)


def _validate_values_held_elsewhere(doc, before, fieldname, child_doctype, value_field, label):
	"""Keep each email or phone on one record of *doc*'s doctype, unless the row names the record it is shared from.

	Only rows this save adds or changes are checked, so duplicates saved before the
	rule existed do not block a save that fixes them one record at a time.
	"""
	saved = _saved_values(before, fieldname, child_doctype, value_field)
	for row in doc.get(fieldname) or []:
		row.shared_from_type = doc.doctype
		value = row.get(value_field)
		if not value or saved.get(row.name) == (contact_key(child_doctype, value), row.get("shared_from")):
			continue
		if row.get("shared_from"):
			_validate_shared_from(doc, row, child_doctype, value_field)
			continue
		holder = get_other_holder(doc, child_doctype, value_field, value)
		if holder:
			frappe.throw(
				_(
					"{0} is already on {1}. If this is the same person, update that record instead. "
					"If they share it, set Shared From on this row to {1}."
				).format(frappe.bold(value), _describe_holder(doc.doctype, holder)),
				title=_("{0} Already in Use").format(_(label.title())),
			)


def _saved_values(before, fieldname, child_doctype, value_field):
	"""Map ``{row name: (contact key, shared from)}`` of the rows at the last save."""
	if not before:
		return {}
	return {
		row.name: (contact_key(child_doctype, row.get(value_field)), row.get("shared_from"))
		for row in before.get(fieldname) or []
		if row.get(value_field)
	}


def _validate_shared_from(doc, row, child_doctype, value_field):
	value = row.get(value_field)
	owner = row.shared_from
	if owner == doc.name or not get_holders(doc.doctype, child_doctype, value_field, value, parent=owner):
		frappe.throw(
			_("Shared From must name another {0} that has {1}.").format(_(doc.doctype), frappe.bold(value)),
			title=_("Not Shared"),
		)


def get_other_holder(doc, child_doctype, value_field, value):
	"""Name of another record of *doc*'s doctype holding *value* without sharing it, or ``None``."""
	# church-scope: one person must not be entered twice, whichever church entered them first
	holders = get_holders(
		doc.doctype,
		child_doctype,
		value_field,
		value,
		parent=("!=", doc.name or ""),
		shared_from=("is", "not set"),
	)
	return next(iter(holders), None)


def stop_sharing_from(doctype: str, name: str) -> None:
	"""Let each record sharing an email or phone from *name* hold it alone from now on."""
	for child_doctype in UNIQUE_VALUE_FIELDS:
		frappe.db.set_value(
			child_doctype,
			{"shared_from_type": doctype, "shared_from": name},
			"shared_from",
			None,
			update_modified=False,
		)


@frappe.whitelist(methods=["GET"])
@frappe.validate_and_sanitize_search_inputs
def search_holders(
	doctype: str, txt: str, searchfield: str, start: int, page_len: int, filters: dict
) -> list:
	"""Link search for Shared From: the records the caller may read that already hold the row's value. Reads only.

	*filters* names the row's `child_doctype`, its `value` and the record being edited (`parent`).
	"""
	value_field = UNIQUE_VALUE_FIELDS.get(filters.get("child_doctype"))
	if doctype not in CONTACT_PARENTS or not value_field:
		frappe.throw(_("Shared From can only search records that carry emails and phones"))
	value = filters.get("value")
	if not value:
		return []
	holders = get_holders(
		doctype, filters["child_doctype"], value_field, value, parent=("!=", filters.get("parent") or "")
	)
	if not holders:
		return []
	title_field = frappe.get_meta(doctype).get_title_field()
	return frappe.get_list(
		doctype,
		filters={"name": ("in", holders)},
		or_filters={"name": ("like", f"%{txt}%"), title_field: ("like", f"%{txt}%")},
		fields=["name", title_field],
		limit_start=start,
		limit_page_length=page_len,
		as_list=True,
	)


def get_holders(parenttype, child_doctype, value_field, value, **filters):
	"""Names of the *parenttype* records holding *value*, oldest row first.

	Phone numbers match on their stored digits, however they are formatted.
	"""
	key = contact_key(child_doctype, value)
	field, candidate = (
		("digits", key) if child_doctype == PHONE_DOCTYPE and key.isdigit() else (value_field, value)
	)
	rows = frappe.get_all(
		child_doctype,
		filters={"parenttype": parenttype, field: candidate, **filters},
		fields=["parent", value_field],
		order_by="creation asc",
	)
	return [row.parent for row in rows if contact_key(child_doctype, row[value_field]) == key]


def _describe_holder(doctype, name):
	"""A link to *name* when the user may read it, otherwise words that reveal nothing about it."""
	if not frappe.has_permission(doctype, doc=name):
		return _("another {0} record").format(_(doctype))
	title = frappe.db.get_value(doctype, name, frappe.get_meta(doctype).get_title_field())
	return get_link_to_form(doctype, name, title)


def _ensure_single_flag(rows, flag, flagged_before, default_to_first):
	"""Leave exactly one row flagged, namely the one just ticked.

	When a save arrives with two rows flagged, the winner is whichever was not
	flagged at the last save, so ticking a box takes effect wherever the row sits
	in the grid. Picking by position instead would silently revert anyone who
	ticked a row above the current one. The desk grid hides that, because its JS
	unticks siblings on the spot, but the member app and data imports do not.

	When there is no previous state to compare against, such as a new record or
	an import, the last flagged row wins, which at least stays deterministic.
	"""
	if not rows:
		return

	flagged = [row for row in rows if row.get(flag)]
	if not flagged:
		if default_to_first:
			rows[0].set(flag, 1)
		return

	newly_flagged = [row for row in flagged if row.name not in flagged_before]
	keep = newly_flagged[-1] if newly_flagged else flagged[-1]
	for row in flagged:
		if row is not keep:
			row.set(flag, 0)


# ---------------------------------------------------------------------------
# Desk / portal helpers
# ---------------------------------------------------------------------------


@frappe.whitelist(methods=["GET", "POST"])
def get_emails_for(parenttype: str, parents: str | list[str]) -> dict:
	"""The primary emails of *parents*, records the caller may read, and the names of those with none. Reads only.

	Returns ``{"emails": [...], "missing": [...]}``. Used by the Group form's "Email Members" action, which
	needs a mailto list plus the names of anyone it had to leave out. The Adults who get a child's messages
	stand in for a child with an active Pickup Restriction (`message_readers.get_message_readers`).
	"""
	if parenttype not in CONTACT_PARENTS:
		frappe.throw(_("{0} does not carry contact tables").format(parenttype))

	if isinstance(parents, str):
		parents = frappe.parse_json(parents)
	parents = [p for p in (parents or []) if p]

	for parent in parents:
		frappe.has_permission(parenttype, doc=parent, throw=True)

	readers = {parent: [parent] for parent in parents}
	if parenttype == "Cit Person":
		from churchit.cit_people.message_readers import get_message_readers  # it imports this module

		readers = {
			person: [r for r in found if r in parents or frappe.has_permission(parenttype, doc=r)]
			for person, found in get_message_readers(parents, "Email").items()
		}
	emails = get_primary_emails(parenttype, [reader for found in readers.values() for reader in found])
	return {
		"emails": list(
			dict.fromkeys(
				emails[reader] for parent in parents for reader in readers[parent] if reader in emails
			)
		),
		"missing": [parent for parent in parents if not any(reader in emails for reader in readers[parent])],
	}
