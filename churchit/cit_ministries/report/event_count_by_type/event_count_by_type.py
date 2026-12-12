import frappe
from frappe import _
from frappe.query_builder.functions import Count

from churchit.church_scope import scoped
from churchit.utils import set_report_link_titles


def execute(filters=None):
	columns = get_columns()
	data = get_data(filters)
	set_report_link_titles(columns, data)
	return columns, data


def get_columns():
	return [
		{"fieldname": "type", "fieldtype": "Data", "label": _("Type"), "width": 200},
		{"fieldname": "counts", "fieldtype": "Int", "label": _("Count"), "width": 100},
	]


def get_data(filters):
	"""Events per type that start between the Start and End Dates, each given date applied, templates left out."""
	filters = filters or {}

	Event = frappe.qb.DocType("Cit Event")

	query = (
		frappe.qb.from_(Event)
		.select(Event.type.as_("type"), Count(Event.name).as_("counts"))
		.where(Event.auto_repeat == 0)
		.groupby(Event.type)
	)
	if filters.get("start"):
		query = query.where(Event.start_date >= filters["start"])
	if filters.get("end"):
		query = query.where(Event.start_date <= filters["end"])
	return scoped(query, Event, filters).run(as_dict=True)
