# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Refuse a second record with the name a church's list already shows, and name records per church."""

import frappe
from frappe.model.document import Document
from frappe.model.naming import append_number_if_name_exists
from frappe.utils import cint, escape_html

from churchit.church_scope import church_filters, default_church, is_multi_church


def refuse_a_second_with_this_name(doc: Document, fieldname: str, message: str) -> None:
	"""Throw *message* (with the name as {0}) when another record of the church has this name.

	Only a new or changed name, church or sharing is checked, so a record saved before this check can still
	be saved. A shared record is compared with every church's records, as every church lists it.
	"""
	name = doc.get(fieldname)
	if not name or not any(doc.has_value_changed(field) for field in (fieldname, "church", "is_shared")):
		return

	filters = {fieldname: name, "name": ("!=", doc.name or "")}
	if not cint(doc.get("is_shared")):
		church = doc.get("church") or doc.get("shared_by_church") or default_church()
		filters = church_filters(church, **filters)

	# church-scope: a name must not repeat among the records one church lists, whoever owns them
	if frappe.db.exists(doc.doctype, filters):
		frappe.throw(message.format(frappe.bold(escape_html(name))))


def get_record_name(doc: Document, value: str | None) -> str:
	"""The record name for *doc*: *value*, with its church's abbreviation on a multi-church site ("Easter - BC").

	A record's name is unique on the whole site, so two churches that each keep an "Easter" series would
	collide. Frappe names a record before `ensure_church` fills its church on validate, so the church is
	worked out here in the same order. A name that is still taken, by a record whose title changed since or
	that moved to another church, gets a number.
	"""
	name = (value or "").strip()
	if not name:
		return ""  # The save refuses the empty field.
	if is_multi_church():
		church = doc.get("church") or doc.get("shared_by_church") or default_church()
		if abbreviation := frappe.db.get_value("Cit Church", church, "abbreviation"):
			suffix = f" - {abbreviation}"
			# Leaves room for the suffix and for a number.
			name = name[: frappe.db.VARCHAR_LEN - len(suffix) - 4] + suffix

	# The database compares names without case and accents, so "José" is still the record "Jose".
	if not doc.is_new() and frappe.db.exists(doc.doctype, {"name": name}) == doc.name:
		return name
	return append_number_if_name_exists(doc.doctype, name)
