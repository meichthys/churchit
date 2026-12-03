import frappe
from frappe import _

from churchit.church_scope import get_church_columns, scoped
from churchit.utils import set_report_link_titles


def execute(filters=None):
	columns = [*get_columns(), *get_church_columns(filters)]
	data = get_data(filters)
	set_report_link_titles(columns, data)
	return columns, data


def get_columns():
	return [
		{
			"fieldname": "name",
			"fieldtype": "Link",
			"label": _("Ministry"),
			"options": "Cit Ministry",
			"width": 200,
		},
		{"fieldname": "status", "fieldtype": "Data", "label": _("Status"), "width": 100},
		{"fieldname": "start_date", "fieldtype": "Date", "label": _("Start Date"), "width": 120},
		{"fieldname": "end_date", "fieldtype": "Date", "label": _("End Date"), "width": 120},
		{
			"fieldname": "group",
			"fieldtype": "Link",
			"label": _("Group"),
			"options": "Cit Group",
			"width": 150,
		},
		{"fieldname": "publish", "fieldtype": "Check", "label": _("Published"), "width": 100},
		{"fieldname": "description", "fieldtype": "Data", "label": _("Description"), "width": 300},
	]


def get_data(filters=None):
	filters = filters or {}

	Ministry = frappe.qb.DocType("Cit Ministry")

	query = (
		frappe.qb.from_(Ministry)
		.select(
			Ministry.name,
			Ministry.church,
			Ministry.status,
			Ministry.start_date,
			Ministry.end_date,
			Ministry["group"],
			Ministry.publish,
			Ministry.description,
		)
		.orderby(Ministry.ministry_name)
	)

	if filters.get("status"):
		query = query.where(Ministry.status == filters["status"])
	if filters.get("from_date"):
		query = query.where(Ministry.start_date >= filters["from_date"])
	if filters.get("to_date"):
		query = query.where(Ministry.start_date <= filters["to_date"])
	if filters.get("publish") == "Yes":
		query = query.where(Ministry.publish == 1)
	elif filters.get("publish") == "No":
		query = query.where(Ministry.publish == 0)

	return scoped(query, Ministry, filters).run(as_dict=True)
