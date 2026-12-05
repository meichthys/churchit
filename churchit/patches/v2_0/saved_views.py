# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Rename the old doctype, field and module names inside saved views.

rename_doc points a saved view at the new doctype, but it leaves the names inside the view's JSON. A
report that filters on a child table, a card that counts another doctype and a user's list settings then
fail with "DocType ... not found". One pass with the whole rename map fixes every view, and it is safe to
run again. Only names in known positions change: the doctype of a filter or column, a renamed field, and the
value of a field that holds doctype or module names. Any other value stays, so a filter on the Select value
"Group" keeps "Group". The filter and column keys that a churchit script report renamed (REPORT_KEYS) change
only in what is kept for that report.
"""

import json
import re

import frappe
from frappe.desk.doctype.list_filter.list_filter import compute_route_signature

from churchit.patches.v2_0.rename_map import DOCTYPES, FIELDS, MODULES

# Chart types that count the records of a doctype; the others run a report or a chart source.
DOCTYPE_CHARTS = ("Count", "Sum", "Average", "Group By")
# Each JSON field of filters or columns, the field that names the doctype of the view, and the type field
# and types of a view on a doctype. A card or chart of a report, or a shortcut to a page, names a report or
# a page there, so only its filters with an explicit doctype change.
FILTER_FIELDS = (
	("Number Card", "filters_json", "document_type", ("type", ("Document Type",))),
	("Number Card", "dynamic_filters_json", "document_type", ("type", ("Document Type",))),
	("Dashboard Chart", "filters_json", "document_type", ("chart_type", DOCTYPE_CHARTS)),
	("Dashboard Chart", "dynamic_filters_json", "document_type", ("chart_type", DOCTYPE_CHARTS)),
	("List Filter", "filters", "reference_doctype", None),
	("List Filter", "columns", "reference_doctype", None),
	("Kanban Board", "filters", "reference_doctype", None),
	("Kanban Board", "fields", "reference_doctype", None),
	("Workspace Quick List", "quick_list_filter", "document_type", None),
	("Workspace Shortcut", "stats_filter", "link_to", ("type", ("DocType",))),
	("Sidebar Item", "filters", "link_to", ("link_type", ("DocType",))),
	("Sidebar Item", "route_options", "link_to", ("link_type", ("DocType",))),
	("Notification", "filters", "document_type", None),
)
ORDER_KEYS = ("order_by", "sort_by", "sort_by_next", "group_by", "aggregate_on")
# A sort without backticks: "field", "Doctype.field", either one with " asc" or " desc".
SORT_FIELD = re.compile(
	r"(?:(?P<doctype>[^.`]+)\.)?(?P<field>\w+)(?P<direction>\s+(?:asc|desc))?", re.IGNORECASE
)
# Link options in a Number Card's filters_config, which is JavaScript rather than JSON.
CONFIG_OPTIONS = re.compile(r"""(options\s*:\s*)(["'])([^"']+)\2""")
# The filter and column keys of churchit's script reports that changed to "event", by the report's new name.
REPORT_KEYS = {
	"Attendance Count": {"function_type": "event_type"},
	"Church Attendance": {"function": "event"},
	"Donations": {"function": "event"},
	"Event Attendance by Person": {"function": "event", "function_type": "event_type"},
	"Event Attendance by Type": {"function": "event"},
	"Event Registrations": {"function": "event"},
	"Event Sign-Up Items": {"function": "event", "function_display": "event_display"},
	"Ministry Team Schedule": {"function": "event"},
	"Recurring Events": {"function_name": "event_name"},
}
# Each doctype that keeps a report's filters: the field that names the report, the JSON fields of filter
# values and the fields that name one of the report's columns.
REPORT_VIEWS = (
	("Number Card", "report_name", ("filters_json", "dynamic_filters_json"), ("report_field",)),
	("Dashboard Chart", "report_name", ("filters_json", "dynamic_filters_json"), ("x_field",)),
	("Auto Email Report", "report", ("filters",), ()),
)


class ViewRenamer:
	"""Renames doctypes, fields and doctype or module values inside the JSON of one saved view."""

	def __init__(self, name_fields: dict[tuple[str, str], dict[str, str]]):
		self.name_fields = name_fields
		names = "|".join(re.escape(name) for name in sorted(DOCTYPES, key=len, reverse=True))
		self.table = re.compile(rf"`tab({names})`")
		self.column = re.compile(r"`tab([^`]+)`\.`([^`]+)`")

	def doctype(self, name):
		return DOCTYPES.get(name, name) if isinstance(name, str) else name

	def field(self, doctype: str | None, fieldname):
		return FIELDS.get(doctype, {}).get(fieldname, fieldname) if isinstance(fieldname, str) else fieldname

	def value(self, doctype: str | None, fieldname, value):
		"""*value* with each doctype or module name renamed, when the field holds such names."""
		names = self.name_fields.get((doctype, fieldname))
		return rename_names(value, names) if names else value

	def filters(self, filters, doctype: str | None):
		"""Filters as [doctype, field, operator, value], [field, operator, value] or {field: value}."""
		if isinstance(filters, dict):
			renamed = {}
			for fieldname, value in filters.items():
				new_field = self.field(doctype, fieldname)
				renamed[new_field] = self.value(doctype, new_field, value)
			return renamed
		if not isinstance(filters, list):
			return filters
		return [self.condition(condition, doctype) for condition in filters]

	def condition(self, condition, doctype: str | None):
		if not isinstance(condition, list) or len(condition) < 3:
			return condition
		if len(condition) == 3:
			fieldname = self.field(doctype, condition[0])
			return [fieldname, condition[1], self.value(doctype, fieldname, condition[2])]
		filter_doctype = self.doctype(condition[0])
		fieldname = self.field(filter_doctype, condition[1])
		value = self.value(filter_doctype, fieldname, condition[3])
		return [filter_doctype, fieldname, condition[2], value, *condition[4:]]

	def columns(self, columns, doctype: str | None):
		"""Columns as [field, doctype] pairs, "`tabX`.`field`" strings, fieldnames or {"fieldname": ...}."""
		if not isinstance(columns, list):
			return columns
		renamed = []
		for column in columns:
			if isinstance(column, list) and len(column) == 2:
				column_doctype = self.doctype(column[1])
				column = [self.field(column_doctype, column[0]), column_doctype]
			elif isinstance(column, dict) and "fieldname" in column:
				column = {**column, "fieldname": self.field(doctype, column["fieldname"])}
			elif isinstance(column, str):
				column = self.order(column, doctype)
			renamed.append(column)
		return renamed

	def widths(self, widths, doctype: str | None):
		"""Column widths keyed by fieldname, or by "Child Doctype:fieldname" for a child table column."""
		if not isinstance(widths, dict):
			return widths
		renamed = {}
		for key, width in widths.items():
			column_doctype, separator, fieldname = key.rpartition(":")
			if separator:
				column_doctype = self.doctype(column_doctype)
				key = f"{column_doctype}:{self.field(column_doctype, fieldname)}"
			else:
				key = self.field(doctype, key)
			renamed[key] = width
		return renamed

	def order(self, text, doctype: str | None):
		"""A sort, group or column string: "`tabX`.`field` desc", "X.field" or a bare fieldname."""
		if not isinstance(text, str):
			return text
		if "`tab" in text:
			text = self.table.sub(lambda match: f"`tab{self.doctype(match.group(1))}`", text)
			return self.column.sub(
				lambda match: f"`tab{match.group(1)}`.`{self.field(match.group(1), match.group(2))}`", text
			)
		match = SORT_FIELD.fullmatch(text)
		if not match:
			return text
		sort_doctype, fieldname, direction = match.group("doctype", "field", "direction")
		if not sort_doctype:
			return self.field(doctype, fieldname) + (direction or "")
		if sort_doctype not in DOCTYPES and sort_doctype not in FIELDS:
			return text
		new_doctype = self.doctype(sort_doctype)
		return f"{new_doctype}.{self.field(new_doctype, fieldname)}{direction or ''}"

	def settings(self, settings, doctype: str | None):
		"""A Report Builder report's settings, or a user's settings of one doctype, with their views."""
		if not isinstance(settings, dict):
			return settings
		renamed = {}
		for key, value in settings.items():
			if key == "filters":
				value = self.filters(value, doctype)
			elif key in ("fields", "columns"):
				value = self.columns(value, doctype)
			elif key == "column_widths":
				value = self.widths(value, doctype)
			elif key in ORDER_KEYS and isinstance(value, str):
				value = self.order(value, doctype)
			elif isinstance(value, dict):
				value = self.settings(value, doctype)
			renamed[key] = value
		return renamed

	def config(self, config: str) -> str:
		"""A Number Card's filters_config: Link options are the only doctype names it holds."""
		return CONFIG_OPTIONS.sub(
			lambda match: f"{match.group(1)}{match.group(2)}{self.doctype(match.group(3))}{match.group(2)}",
			config,
		)

	def saved_report(self, settings):
		"""The columns of a script report saved with Save As.

		Its own columns keep their fieldnames, which the report's code sets. A Link column names its doctype
		in options, and a column picked from a linked doctype names that doctype and one of its fields.
		"""
		if not isinstance(settings, dict) or not isinstance(settings.get("columns"), list):
			return settings
		return {**settings, "columns": [self.report_column(column) for column in settings["columns"]]}

	def report_column(self, column):
		if not isinstance(column, dict):
			return column
		column = dict(column)
		if column.get("fieldtype") == "Link" and column.get("options"):
			column["options"] = self.doctype(column["options"])
		if column.get("link_field") and isinstance(column.get("doctype"), str):
			column["doctype"] = self.doctype(column["doctype"])
			if isinstance(column.get("fieldname"), str):
				# A field whose name a report column has already is saved as "field-doctype".
				fieldname, separator, suffix = column["fieldname"].partition("-")
				column["fieldname"] = self.field(column["doctype"], fieldname) + separator + suffix
		return column


def rename_saved_views():
	"""Rename the old names in each saved report, card, chart, list filter, board, shortcut and setting."""
	renamer = ViewRenamer(get_name_fields())
	rename_reports(renamer)
	for doctype, field, doctype_field, doctype_view in FILTER_FIELDS:
		rename_filter_field(renamer, doctype, field, doctype_field, doctype_view)
	rename_card_configs(renamer)
	rename_email_report_filters(renamer)
	rename_user_settings(renamer)
	rename_report_keys()


def get_name_fields() -> dict[tuple[str, str], dict[str, str]]:
	"""Each (doctype, field) whose values are doctype or module names, with the map that renames them."""
	maps = {"DocType": DOCTYPES, "Module Def": MODULES}
	# GL Account Mapping keeps the doctype of its Dynamic Link in a Select, not a Link to DocType.
	name_fields = {
		("DocType", "name"): DOCTYPES,
		("Module Def", "name"): MODULES,
		("Cit GL Account Mapping", "mapping_for"): DOCTYPES,
	}
	for target, names in maps.items():
		for parent, fieldname in frappe.get_all(
			"DocField",
			filters={"fieldtype": "Link", "options": target},
			fields=["parent", "fieldname"],
			as_list=True,
		):
			name_fields[(parent, fieldname)] = names
		for parent, fieldname in frappe.get_all(
			"Custom Field",
			filters={"fieldtype": "Link", "options": target},
			fields=["dt", "fieldname"],
			as_list=True,
		):
			name_fields[(parent, fieldname)] = names
	return name_fields


def rename_reports(renamer: ViewRenamer):
	"""The settings of each Report Builder report (filters, columns, sort, group and column widths), and
	the columns of each script report saved with Save As."""
	for name, report_type, doctype, data in frappe.get_all(
		"Report",
		filters={"report_type": ("in", ("Report Builder", "Custom Report")), "json": ("is", "set")},
		fields=["name", "report_type", "ref_doctype", "json"],
		as_list=True,
	):
		settings = parse(data)
		if report_type == "Custom Report":
			renamed = renamer.saved_report(settings)
		else:
			renamed = renamer.settings(settings, doctype)
		if renamed != settings:
			frappe.db.set_value("Report", name, "json", json.dumps(renamed), update_modified=False)


def rename_filter_field(renamer: ViewRenamer, doctype: str, field: str, doctype_field: str, doctype_view):
	"""One JSON *field* of filters or columns in every row of *doctype* (see FILTER_FIELDS)."""
	if not frappe.db.has_column(doctype, field):
		return
	type_fields = [doctype_view[0]] if doctype_view else []
	for row in frappe.get_all(
		doctype, filters={field: ("is", "set")}, fields=["name", field, doctype_field, *type_fields]
	):
		view_doctype = row[doctype_field]
		if doctype_view and row[doctype_view[0]] not in doctype_view[1]:
			view_doctype = None
		value = parse(row[field])
		if field in ("columns", "fields"):
			renamed = renamer.columns(value, view_doctype)
		else:
			renamed = renamer.filters(value, view_doctype)
		if renamed == value:
			continue
		frappe.db.set_value(doctype, row.name, field, json.dumps(renamed), update_modified=False)
		if doctype == "List Filter" and field == "filters":
			signature = compute_route_signature(view_doctype, renamed)
			frappe.db.set_value(doctype, row.name, "route_signature", signature, update_modified=False)


def rename_card_configs(renamer: ViewRenamer):
	"""The filter fields that a Number Card offers, in JavaScript: a Link names its doctype in options."""
	for name, config in frappe.get_all(
		"Number Card",
		filters={"filters_config": ("is", "set")},
		fields=["name", "filters_config"],
		as_list=True,
	):
		renamed = renamer.config(config)
		if renamed != config:
			frappe.db.set_value("Number Card", name, "filters_config", renamed, update_modified=False)


def rename_email_report_filters(renamer: ViewRenamer):
	"""Filters of emailed Report Builder reports. A script report names its own filters, so they stay."""
	report_doctypes = dict(
		frappe.get_all(
			"Report", filters={"report_type": "Report Builder"}, fields=["name", "ref_doctype"], as_list=True
		)
	)
	for name, report, data in frappe.get_all(
		"Auto Email Report",
		filters={"filters": ("is", "set"), "report": ("in", list(report_doctypes) or [""])},
		fields=["name", "report", "filters"],
		as_list=True,
	):
		value = parse(data)
		renamed = renamer.filters(value, report_doctypes[report])
		if renamed != value:
			frappe.db.set_value(
				"Auto Email Report", name, "filters", json.dumps(renamed), update_modified=False
			)


def rename_user_settings(renamer: ViewRenamer):
	"""Each user's list, report and board settings of each doctype (a Frappe table with no doctype)."""
	for user, doctype, data in frappe.db.sql("select `user`, `doctype`, `data` from `__UserSettings`"):
		settings = parse(data)
		renamed = renamer.settings(settings, doctype)
		if renamed != settings:
			frappe.db.sql(
				"update `__UserSettings` set `data`=%s where `user`=%s and `doctype`=%s",
				(json.dumps(renamed), user, doctype),
			)


def rename_report_keys():
	"""Rename the changed keys of REPORT_KEYS wherever a report's filters or columns are kept.

	A copy saved with Save As and a user's settings of a report keep its filters and columns, a card, chart
	or emailed report its filters, and a card or chart one of its columns. A copy has the keys of the report
	it was saved from.
	"""
	reports = get_report_keys()
	for name, data in frappe.get_all(
		"Report",
		filters={"name": ("in", list(reports)), "report_type": "Custom Report", "json": ("is", "set")},
		fields=["name", "json"],
		as_list=True,
	):
		settings = parse(data)
		renamed = rename_report_settings(settings, reports[name])
		if renamed != settings:
			frappe.db.set_value("Report", name, "json", json.dumps(renamed), update_modified=False)
	for user, report, data in frappe.db.sql(
		"select `user`, `doctype`, `data` from `__UserSettings` where `doctype` in %s", (list(reports),)
	):
		settings = parse(data)
		renamed = rename_report_settings(settings, reports[report])
		if renamed != settings:
			frappe.db.sql(
				"update `__UserSettings` set `data`=%s where `user`=%s and `doctype`=%s",
				(json.dumps(renamed), user, report),
			)
	for doctype, report_field, filter_fields, column_fields in REPORT_VIEWS:
		rename_report_view(doctype, report_field, filter_fields, column_fields, reports)


def get_report_keys() -> dict[str, dict[str, str]]:
	"""REPORT_KEYS, and each copy of one of its reports saved with Save As, with the keys of that report."""
	copies = frappe.get_all(
		"Report",
		filters={"report_type": "Custom Report", "reference_report": ("in", list(REPORT_KEYS))},
		fields=["name", "reference_report"],
		as_list=True,
	)
	return {**REPORT_KEYS, **{name: REPORT_KEYS[reference] for name, reference in copies}}


def rename_report_view(doctype: str, report_field: str, filter_fields, column_fields, reports):
	"""The filter values and the column of each *doctype* row on a report of *reports* (see REPORT_VIEWS)."""
	fields = ["name", report_field, *filter_fields, *column_fields]
	for row in frappe.get_all(doctype, filters={report_field: ("in", list(reports))}, fields=fields):
		keys = reports[row[report_field]]
		values = {field: rename_filter_keys(row[field], keys) for field in filter_fields}
		values.update({field: keys.get(row[field], row[field]) for field in column_fields})
		changed = {field: value for field, value in values.items() if value != row[field]}
		if changed:
			frappe.db.set_value(doctype, row.name, changed, update_modified=False)


def rename_filter_keys(data, keys: dict[str, str]):
	"""*data*, the JSON of a report's filter values, with the keys in *keys* renamed."""
	filters = parse(data)
	if not isinstance(filters, dict):
		return data
	renamed = rename_keys(filters, keys)
	return data if renamed == filters else json.dumps(renamed)


def rename_report_settings(settings, keys: dict[str, str]):
	"""A report's saved filters, columns and column widths, at any depth, with the keys in *keys* renamed."""
	if not isinstance(settings, dict):
		return settings
	renamed = {}
	for key, value in settings.items():
		if key in ("filters", "column_widths") and isinstance(value, dict):
			value = rename_keys(value, keys)
		elif key in ("columns", "fields") and isinstance(value, list):
			value = [rename_report_column(column, keys) for column in value]
		elif isinstance(value, dict):
			value = rename_report_settings(value, keys)
		renamed[key] = value
	return renamed


def rename_report_column(column, keys: dict[str, str]):
	"""A saved column of the report, or of a linked record picked by the report's column in link_field."""
	if isinstance(column, str):
		return keys.get(column, column)
	if not isinstance(column, dict):
		return column
	link_field = column.get("link_field")
	if isinstance(link_field, dict):
		fieldname = link_field.get("fieldname")
		return {**column, "link_field": {**link_field, "fieldname": keys.get(fieldname, fieldname)}}
	if isinstance(link_field, str):
		return {**column, "link_field": keys.get(link_field, link_field)}
	return {
		**column,
		**{field: keys[column[field]] for field in ("fieldname", "id") if column.get(field) in keys},
	}


def rename_keys(values: dict, keys: dict[str, str]) -> dict:
	return {keys.get(key, key): value for key, value in values.items()}


def rename_names(value, names: dict[str, str]):
	"""*value* with each string in *names* renamed, inside lists too ("in" filters, [operator, value])."""
	if isinstance(value, list):
		return [rename_names(item, names) for item in value]
	return names.get(value, value) if isinstance(value, str) else value


def parse(data):
	"""The JSON in *data*, or None when it is not JSON."""
	try:
		return json.loads(data)
	except (TypeError, ValueError):
		return None
