# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Rename old doctype and field names that Frappe's rename leaves in columns which store them as plain data.

rename_doc updates Link fields and the options of DocField, Custom Field and Property Setter. Other
columns that hold a doctype name, a filter on one, or a desk route to its list keep the old name. Frappe's
rename_field moves a field's values and the field_name of its property setters, but not the fieldnames
that charts, calendars, sorts, conditions and fetches hold as text. A church's translation of an old name
stops applying, so it gets a copy for the new name.
"""

import json
import re

import frappe
from frappe.desk.utils import slug

from churchit.patches.v2_0.rename_map import DOCTYPES, FIELDS, MODULES
from churchit.patches.v2_0.saved_views import ViewRenamer, get_name_fields

# Columns whose whole value is a doctype name.
DOCTYPE_FIELDS = (
	("Cit GL Account Mapping", "mapping_for"),  # a Select that feeds the Dynamic Link "record"
	("Form Tour Step", "child_doctype"),
	("Onboarding Step", "report_reference_doctype"),
)
# Fields of user reports and web forms, whose options name the doctype of a Link or a table.
OPTION_FIELDS = ("Report Filter", "Report Column", "Web Form Field", "Web Form List Column")
LINK_FIELDTYPES = ("Link", "Table", "Table MultiSelect")
# Columns that can hold a desk link to a list or form: /desk/<doctype slug> or /app/<doctype slug>.
ROUTE_FIELDS = (
	("Role", "home_page"),
	("Navbar Item", "route"),
	("Workspace Shortcut", "url"),
	("Sidebar Item", "url"),
	("Dock Item", "url"),
	("Top Bar Item", "url"),
	("Desktop Icon", "link"),
)
CONDITIONS = ("depends_on", "mandatory_depends_on", "read_only_depends_on", "collapsible_depends_on")
# Columns that hold fieldnames of the doctype that another column of the row names, as a fieldname, a
# list of them or a condition: (doctype, doctype column, field columns, other filters).
FIELD_COLUMNS: tuple[tuple[str, str, tuple[str, ...], dict], ...] = (
	(
		"Dashboard Chart",
		"document_type",
		("based_on", "value_based_on", "group_by_based_on", "aggregate_function_based_on"),
		{},
	),
	("Calendar View", "reference_doctype", ("subject_field", "start_date_field", "end_date_field"), {}),
	(
		"Notification",
		"document_type",
		("date_changed", "datetime_changed", "value_changed", "set_property_after_alert"),
		{},
	),
	("List Filter", "reference_doctype", ("sort_field",), {}),
	("List View Settings", "name", ("fields",), {}),
	("Custom Field", "dt", CONDITIONS, {}),
	(
		"Property Setter",
		"doc_type",
		("value",),
		{"property": ("in", ("title_field", "search_fields", "sort_field", "field_order", *CONDITIONS))},
	),
)
# A whole word that is the old name of a renamed field, such as function_name in "eval:doc.function_name".
FIELD_NAME = re.compile(
	r"\b(?:"
	+ "|".join(
		sorted({re.escape(old) for fields in FIELDS.values() for old in fields}, key=len, reverse=True)
	)
	+ r")\b"
)


def rename_stored_names():
	"""Rename doctype names in data columns, link filters and desk routes, and the fieldnames stored as
	text. Copy translations of old names. Safe to run again."""
	rename_doctype_values()
	rename_link_options()
	rename_link_filters()
	rename_desk_routes()
	rename_field_columns()
	rename_fetch_from()
	copy_translations()


def rename_doctype_values():
	"""Each column of DOCTYPE_FIELDS whose value is an old doctype name."""
	for doctype, field in DOCTYPE_FIELDS:
		if not frappe.db.has_column(doctype, field):
			continue
		for name, value in frappe.get_all(
			doctype, filters={field: ("in", list(DOCTYPES))}, fields=["name", field], as_list=True
		):
			frappe.db.set_value(doctype, name, field, DOCTYPES[value], update_modified=False)


def rename_link_options():
	"""The doctype of each Link or table column, filter or web form field that a site made."""
	for doctype in OPTION_FIELDS:
		if not frappe.db.has_column(doctype, "options"):
			continue
		for name, options in frappe.get_all(
			doctype,
			filters={"fieldtype": ("in", LINK_FIELDTYPES), "options": ("in", list(DOCTYPES))},
			fields=["name", "options"],
			as_list=True,
		):
			frappe.db.set_value(doctype, name, "options", DOCTYPES[options], update_modified=False)


def rename_link_filters():
	"""The filters a site set on a Link field's choices, in a Custom Field or a Property Setter."""
	renamer = ViewRenamer(get_name_fields())
	rows = [
		("Custom Field", name, "link_filters", value)
		for name, value in frappe.get_all(
			"Custom Field",
			filters={"link_filters": ("is", "set")},
			fields=["name", "link_filters"],
			as_list=True,
		)
	]
	rows += [
		("Property Setter", name, "value", value)
		for name, value in frappe.get_all(
			"Property Setter", filters={"property": "link_filters"}, fields=["name", "value"], as_list=True
		)
	]
	for doctype, name, field, value in rows:
		try:
			filters = json.loads(value)
		except (TypeError, ValueError):
			continue
		renamed = renamer.filters(filters, None)
		if renamed != filters:
			frappe.db.set_value(doctype, name, field, json.dumps(renamed), update_modified=False)


def rename_desk_routes():
	"""Point desk links to a renamed doctype's list or form at its new route."""
	slugs = {slug(old): slug(new) for old, new in DOCTYPES.items()}
	alternatives = "|".join(re.escape(old) for old in sorted(slugs, key=len, reverse=True))
	route = re.compile(rf"(/(?:desk|app)/)({alternatives})(?![\w-])")
	for doctype, field in ROUTE_FIELDS:
		if not frappe.db.has_column(doctype, field):
			continue
		for name, value in frappe.get_all(
			doctype, filters={field: ("like", "%/%")}, fields=["name", field], as_list=True
		):
			renamed = route.sub(lambda match: match.group(1) + slugs[match.group(2)], value)
			if renamed != value:
				frappe.db.set_value(doctype, name, field, renamed, update_modified=False)


def rename_field_columns():
	"""The renamed fields in each column of FIELD_COLUMNS, on the rows of a doctype that has them."""
	for doctype, doctype_field, fields, filters in FIELD_COLUMNS:
		fields = [field for field in fields if frappe.db.has_column(doctype, field)]
		for row in frappe.get_all(
			doctype,
			filters={doctype_field: ("in", list(FIELDS)), **filters},
			fields=list(dict.fromkeys(["name", doctype_field, *fields])),
		):
			renamed_fields = FIELDS.get(row[doctype_field], {})
			for field in fields:
				value = row[field]
				if isinstance(value, str):
					renamed = FIELD_NAME.sub(lambda match: renamed_fields.get(match[0], match[0]), value)
					if renamed != value:
						frappe.db.set_value(doctype, row.name, field, renamed, update_modified=False)


def rename_fetch_from():
	"""Each fetch_from "link.field" of a custom field or a property setter that names a renamed field."""
	rows = [
		("Custom Field", name, "fetch_from", doctype, value)
		for name, doctype, value in frappe.get_all(
			"Custom Field",
			filters={"fetch_from": ("is", "set")},
			fields=["name", "dt", "fetch_from"],
			as_list=True,
		)
	]
	rows += [
		("Property Setter", name, "value", doctype, value)
		for name, doctype, value in frappe.get_all(
			"Property Setter",
			filters={"property": "fetch_from", "value": ("like", "%.%")},
			fields=["name", "doc_type", "value"],
			as_list=True,
		)
	]
	for record_doctype, name, field, doctype, value in rows:
		renamed = get_renamed_fetch_from(doctype, value) if FIELD_NAME.search(value) else value
		if renamed != value:
			frappe.db.set_value(record_doctype, name, field, renamed, update_modified=False)


def get_renamed_fetch_from(doctype: str, value: str) -> str:
	"""*value* "link.field" with the link renamed as a field of *doctype*, and the field as a field of the
	doctype that the link points at."""
	link, separator, linked_field = value.partition(".")
	new_link = FIELDS.get(doctype, {}).get(link, link)
	linked_fields = FIELDS.get(get_link_options(doctype, (link, new_link)), {})
	return f"{new_link}{separator}{linked_fields.get(linked_field, linked_field)}"


def get_link_options(doctype: str, fieldnames: tuple[str, str]) -> str | None:
	"""The doctype that the Link field of *doctype* named one of *fieldnames* points at."""
	filters = {"fieldname": ("in", fieldnames), "fieldtype": "Link"}
	return frappe.db.get_value("DocField", {"parent": doctype, **filters}, "options") or frappe.db.get_value(
		"Custom Field", {"dt": doctype, **filters}, "options"
	)


def copy_translations():
	"""Copy each translation of an old doctype or module name to the new name, in the same language.

	A church that relabelled Person as Member keeps its label. The old row stays, because a field label can
	be the same word.
	"""
	names = {**DOCTYPES, **MODULES}
	for row in frappe.get_all(
		"Translation",
		filters={"source_text": ("in", list(names))},
		fields=["language", "source_text", "translated_text", "context"],
	):
		# The filter ignores case, the map does not.
		new = names.get(row.source_text)
		copy = {"language": row.language, "source_text": new, "context": row.context or ("is", "not set")}
		if new and not frappe.db.exists("Translation", copy):
			frappe.get_doc(
				{
					"doctype": "Translation",
					"language": row.language,
					"source_text": new,
					"translated_text": row.translated_text,
					"context": row.context,
				}
			).insert(ignore_permissions=True)
