import frappe
from frappe import _

from churchit.church_scope import get_church_columns, scoped
from churchit.utils import set_report_link_titles


def execute(filters=None):
	columns = [*get_columns(), *get_church_columns(filters)]
	data = get_data(filters or {})
	set_report_link_titles(columns, data)
	return columns, data


def get_columns():
	return [
		{
			"fieldname": "name",
			"fieldtype": "Link",
			"label": _("Function"),
			"options": "Function",
			"width": 200,
		},
		{"fieldname": "function_name", "fieldtype": "Data", "label": _("Name"), "width": 200},
		{
			"fieldname": "type",
			"fieldtype": "Link",
			"label": _("Type"),
			"options": "Function Type",
			"width": 180,
		},
		{
			"fieldname": "associated_ministry",
			"fieldtype": "Link",
			"label": _("Ministry"),
			"options": "Ministry",
			"width": 180,
		},
		{"fieldname": "repeat_frequency", "fieldtype": "Data", "label": _("Frequency"), "width": 110},
		{"fieldname": "repeat_schedule", "fieldtype": "Data", "label": _("Repeats On"), "width": 140},
		{"fieldname": "repeat_until", "fieldtype": "Date", "label": _("Repeat Until"), "width": 120},
	]


def get_data(filters):
	Function = frappe.qb.DocType("Function")

	query = (
		frappe.qb.from_(Function)
		.select(
			Function.name,
			Function.church,
			Function.function_name,
			Function.type,
			Function.associated_ministry,
			Function.repeat_frequency,
			Function.repeat_day_of_week,
			Function.repeat_month_day,
			Function.repeat_monthly_by,
			Function.repeat_week_of_month,
			Function.repeat_until,
		)
		.where(Function.auto_repeat == 1)
		.orderby(Function.associated_ministry)
		.orderby(Function.function_name)
	)

	if filters.get("associated_ministry"):
		query = query.where(Function.associated_ministry == filters["associated_ministry"])
	if filters.get("repeat_frequency"):
		query = query.where(Function.repeat_frequency == filters["repeat_frequency"])

	rows = scoped(query, Function, filters).run(as_dict=True)

	for row in rows:
		if row["repeat_frequency"] == "Weekly":
			row["repeat_schedule"] = _(row.get("repeat_day_of_week") or "")
		elif row["repeat_frequency"] == "Monthly" and row.get("repeat_monthly_by") == "Weekday":
			row["repeat_schedule"] = _("{0} {1}", context="Week of the month, then weekday").format(
				_(row.get("repeat_week_of_month") or ""), _(row.get("repeat_day_of_week") or "")
			)
		elif row["repeat_frequency"] == "Monthly":
			day = row.get("repeat_month_day")
			row["repeat_schedule"] = _("Day {0}").format(day) if day else ""
		else:
			row["repeat_schedule"] = ""
	return rows
