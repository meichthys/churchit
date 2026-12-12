# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Finish the rename to "Cit " after the model sync, which made the renamed fields' new columns.

1. Move each renamed field's values to its new column with Frappe's rename_field.
2. Rename the records churchit inserted whose name changed, and point the portal menu and the page switches
   at the renamed pages (starter_text). after_migrate then adds a switch for each new page, so a page that
   the church switched off stays off.
3. Put the new names into the lines churchit wrote into records the church owns (starter_text), and into
   the copies a church made of churchit's Notifications.
4. Rename the old names inside saved views again, for rows that the sync and the steps before wrote.
5. Move the global search rows that were queued during the update.

It is the last patch, and it can run again: a field moves only while its new column holds nothing but
the default that the sync filled in.
"""

import re
from collections import defaultdict

import frappe
from frappe import _
from frappe.model import no_value_fields, table_fields
from frappe.model.utils.rename_field import rename_field
from frappe.utils import cint, flt
from frappe.utils.global_search import sync_global_search

from churchit.patches.v2_0.rename_map import DOCTYPES, FIELDS
from churchit.patches.v2_0.rename_to_cit import patch_mode
from churchit.patches.v2_0.renamed_doctypes import move_search_rows
from churchit.patches.v2_0.saved_views import rename_saved_views
from churchit.patches.v2_0.starter_text import (
	NOTIFICATION_TEXT,
	ROUTES,
	STARTER_NAMES,
	STARTER_TEXT,
	TITLE_FIELDS,
)

# A route of a renamed page, with or without its leading slash and with what follows: "/function-sign-up/new".
RENAMED_ROUTE = re.compile(rf"^(/?)({'|'.join(re.escape(old) for old in ROUTES)})(?=$|[/?#])")
ROUTE_DOCTYPES = ("Portal Menu Item", "Cit Website Page Switch")


def execute():
	with patch_mode():
		rename_fields()
		rename_starter_names()
		rename_routes()
		rewrite_starter_text()
		rewrite_notification_copies()
		rename_saved_views()
		sync_global_search()
		for old, new in DOCTYPES.items():
			move_search_rows(old, new)
	frappe.clear_cache()


def rename_fields():
	"""Move each renamed field to its new name: values, table rows, property setters and saved settings."""
	for doctype, fields in FIELDS.items():
		meta = frappe.get_meta(doctype, cached=False)
		for old, new in fields.items():
			field = meta.get_field(new)
			if not field:
				frappe.throw(
					_(
						"The update did not add the field {0} to {1}. Restore the backup taken before the "
						"update and ask for help."
					).format(new, doctype),
					title=_("Churchit update stopped"),
				)
			if is_field_left_to_move(meta, field, old):
				if meta.issingle:
					delete_single_value(doctype, new)
				rename_field(doctype, old, new, validate=False)


def is_field_left_to_move(meta, field, old: str) -> bool:
	"""Whether the old field still has values that its new column lacks.

	The sync filled the new column with its default, so a value other than that default was entered
	after the move, and a second run must keep it.
	"""
	if field.fieldtype in table_fields:
		return bool(frappe.db.exists(field.options, {"parenttype": meta.name, "parentfield": old}))
	if field.fieldtype in no_value_fields:
		# Only the property setters of a section or a button move, and moving them twice changes nothing.
		return True
	if meta.issingle:
		values = get_single_values(meta.name, (old, field.fieldname))
		return old in values and values.get(field.fieldname) in (None, str(get_sync_default(field)))
	if not frappe.db.has_column(meta.name, old):
		return False
	table = frappe.qb.DocType(meta.name)
	return not frappe.qb.from_(table).select(table.name).where(has_entered_value(table, field)).limit(1).run()


def has_entered_value(table, field):
	"""The condition that a row's value of *field* is not what the model sync filled in."""
	column, default = table[field.fieldname], get_sync_default(field)
	if default is not None:
		return column != default
	if field.fieldtype in ("Date", "Datetime", "Time"):
		return column.isnotnull()
	return column.isnotnull() & (column != "")


def get_sync_default(field):
	"""The value the model sync wrote into a new column on every row: a number field's default, or None."""
	if field.fieldtype in ("Check", "Int"):
		return cint(field.default)
	if field.fieldtype in ("Float", "Currency", "Percent"):
		return flt(field.default)
	return None


def get_single_values(doctype: str, fieldnames: tuple[str, ...]) -> dict[str, str]:
	singles = frappe.qb.DocType("Singles")
	rows = (
		frappe.qb.from_(singles)
		.select(singles.field, singles.value)
		.where((singles.doctype == doctype) & singles.field.isin(fieldnames))
		.run()
	)
	return dict(rows)


def delete_single_value(doctype: str, fieldname: str):
	"""Drop a Single's default for *fieldname*, so rename_field's move leaves one row for the field."""
	singles = frappe.qb.DocType("Singles")
	frappe.qb.from_(singles).delete().where((singles.doctype == doctype) & (singles.field == fieldname)).run()


def rename_starter_names():
	"""Rename each record churchit inserted whose name changed, unless the site has one of the new name."""
	for doctype, names in STARTER_NAMES.items():
		for old, new in names.items():
			if frappe.db.exists(doctype, old) and not frappe.db.exists(doctype, new):
				frappe.rename_doc(doctype, old, new, force=True, show_alert=False, rebuild_search=False)


def rename_routes():
	"""Point each portal menu item and page switch of a renamed page at its new route (ROUTES)."""
	for doctype in ROUTE_DOCTYPES:
		table = frappe.qb.DocType(doctype)
		rows = frappe.qb.from_(table).select(table.name, table.route).where(table.route.isnotnull()).run()
		for name, route in rows:
			new_route = RENAMED_ROUTE.sub(lambda match: match.group(1) + ROUTES[match.group(2)], route)
			if new_route != route:
				frappe.db.set_value(doctype, name, "route", new_route, update_modified=False)


def rewrite_starter_text():
	"""Put the new names into each line churchit wrote that the church has not changed since.

	A changed line stays as the church wrote it, and an Error Log lists it for a System Manager.
	"""
	changed = set()
	for (doctype, key, field), pairs in STARTER_TEXT.items():
		name = get_starter_name(doctype, key)
		if name and rewrite_field(doctype, name, field, pairs):
			changed.add((doctype, name))
	add_rename_comments(changed)


def get_starter_name(doctype: str, key: str) -> str | None:
	"""The name of the starter record that a STARTER_TEXT key gives, or None when the site lacks it."""
	if frappe.get_meta(doctype).issingle:
		return key
	if doctype in TITLE_FIELDS:
		return frappe.db.get_value(doctype, {TITLE_FIELDS[doctype]: key}, "name", order_by="creation asc")
	return key if frappe.db.exists(doctype, key) else None


def rewrite_notification_copies():
	"""Put the new names into each copy of a Notification that churchit ships or inserts.

	Production cannot turn on a shipped Notification, so a church duplicates it, and the copy keeps the old
	lines. A Notification that holds an old line of an original is its copy, and the lines of the original
	that the copy lacks are logged as for the starter text.
	"""
	originals = get_notification_lines()
	changed = set()
	for name in frappe.get_all(
		"Notification",
		filters={"is_standard": 0, "document_type": ("in", list(DOCTYPES.values()))},
		pluck="name",
	):
		for original, fields in originals.items():
			if name != original and has_old_line(name, fields):
				for field, pairs in fields.items():
					rewrite_field("Notification", name, field, pairs)
				changed.add(("Notification", name))
	add_rename_comments(changed)


def get_notification_lines() -> dict[str, dict[str, tuple]]:
	"""The changed lines of each Notification that churchit ships or inserts, by its name and field."""
	lines = defaultdict(dict)
	for (doctype, name, field), pairs in STARTER_TEXT.items():
		if doctype == "Notification":
			lines[name][field] = pairs
	for (name, field), pairs in NOTIFICATION_TEXT.items():
		lines[name][field] = pairs
	return lines


def has_old_line(name: str, fields: dict[str, tuple]) -> bool:
	"""Whether the Notification *name* holds a whole old line of *fields*."""
	return any(
		replace_lines(text or "", pairs)[0] != (text or "")
		for field, pairs in fields.items()
		for *_location, text in get_texts("Notification", name, field)
	)


def add_rename_comments(changed: set[tuple[str, str]]):
	"""Say on the timeline of each (doctype, name) in *changed* that the update changed its lines."""
	for doctype, name in sorted(changed):
		frappe.get_doc(doctype, name).add_comment(
			"Info",
			"The Churchit update to the Cit names changed the lines that Churchit wrote in this record "
			"to the new names.",
		)


def rewrite_field(doctype: str, name: str, field: str, pairs) -> bool:
	"""Replace the old lines in the record's *field*, or in each of its rows. Return whether any changed."""
	is_changed, found = False, set()
	for row_doctype, row_name, fieldname, text in get_texts(doctype, name, field):
		new_text, row_found = replace_lines(text or "", pairs)
		found |= row_found
		if new_text != (text or ""):
			frappe.db.set_value(row_doctype, row_name, fieldname, new_text)
			is_changed = True
	unmatched = [pair for pair in pairs if pair not in found]
	if unmatched:
		log_unmatched_lines(doctype, name, field, unmatched)
	return is_changed


def get_texts(doctype: str, name: str, field: str) -> list[tuple[str, str, str, str | None]]:
	"""(doctype, name, field, text) of the record's *field*, or of each row when it is "table.field"."""
	table, _separator, fieldname = field.rpartition(".")
	if not table:
		return [(doctype, name, field, frappe.db.get_value(doctype, name, field))]
	child = frappe.get_meta(doctype).get_field(table).options
	rows = frappe.get_all(
		child,
		filters={"parent": name, "parenttype": doctype, "parentfield": table},
		fields=["name", fieldname],
	)
	return [(child, row.name, fieldname, row.get(fieldname)) for row in rows]


def replace_lines(text: str, pairs) -> tuple[str, set[tuple[str, str]]]:
	"""*text* with each whole old line of *pairs* replaced, and the pairs whose old or new line it holds."""
	lines = text.split("\n")
	bodies = [line.rstrip("\r") for line in lines]
	found = set()
	for old, new in pairs:
		if old in bodies:
			lines = [
				new + line[len(body) :] if body == old else line
				for line, body in zip(lines, bodies, strict=True)
			]
			bodies = [new if body == old else body for body in bodies]
		if new in bodies:
			found.add((old, new))
	return "\n".join(lines), found


def log_unmatched_lines(doctype: str, name: str, field: str, unmatched: list[tuple[str, str]]):
	lines = "\n\n".join(f"Churchit wrote:\n{old}\nIt now writes:\n{new}" for old, new in unmatched)
	frappe.log_error(
		title=f"Churchit rename: check {doctype} {name}",
		message=(
			f"The update did not find these lines of {field} as Churchit wrote them, so it did not change "
			f"them. If the record still names an old doctype or field, change it by hand.\n\n{lines}"
		),
		reference_doctype=doctype,
		reference_name=name,
	)
	print(f"Churchit rename: {doctype} {name} keeps {len(unmatched)} changed lines of {field}, see Error Log")
