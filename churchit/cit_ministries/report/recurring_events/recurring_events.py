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
			"label": _("Event"),
			"options": "Cit Event",
			"width": 200,
		},
		{"fieldname": "event_name", "fieldtype": "Data", "label": _("Name"), "width": 200},
		{
			"fieldname": "type",
			"fieldtype": "Link",
			"label": _("Type"),
			"options": "Cit Event Type",
			"width": 180,
		},
		{
			"fieldname": "associated_ministry",
			"fieldtype": "Link",
			"label": _("Ministry"),
			"options": "Cit Ministry",
			"width": 180,
		},
		{"fieldname": "repeat_frequency", "fieldtype": "Data", "label": _("Frequency"), "width": 110},
		{"fieldname": "repeat_schedule", "fieldtype": "Data", "label": _("Repeats On"), "width": 140},
		{"fieldname": "repeat_until", "fieldtype": "Date", "label": _("Repeat Until"), "width": 120},
	]


def get_data(filters):
	Event = frappe.qb.DocType("Cit Event")

	query = (
		frappe.qb.from_(Event)
		.select(
			Event.name,
			Event.church,
			Event.event_name,
			Event.type,
			Event.associated_ministry,
			Event.repeat_frequency,
			Event.repeat_day_of_week,
			Event.repeat_month_day,
			Event.repeat_monthly_by,
			Event.repeat_week_of_month,
			Event.repeat_until,
		)
		.where(Event.auto_repeat == 1)
		.orderby(Event.associated_ministry)
		.orderby(Event.event_name)
	)

	if filters.get("associated_ministry"):
		query = query.where(Event.associated_ministry == filters["associated_ministry"])
	if filters.get("repeat_frequency"):
		query = query.where(Event.repeat_frequency == filters["repeat_frequency"])

	rows = scoped(query, Event, filters).run(as_dict=True)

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
