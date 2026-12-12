import frappe
from frappe import _
from frappe.utils import today
from pypika import Order

from churchit.church_scope import get_church_columns, scoped
from churchit.cit_ministries.attendance import COUNTED_TYPES
from churchit.utils import set_report_link_titles


def execute(filters=None):
	filters = filters or {}
	if filters.get("group"):
		frappe.has_permission("Cit Group", doc=filters["group"], throw=True)
	if filters.get("event"):
		frappe.has_permission("Cit Event", doc=filters["event"], throw=True)
	columns = [*get_columns(), *get_church_columns(filters)]
	data = get_data(filters)
	set_report_link_titles(columns, data)
	return columns, data


def get_columns():
	return [
		{"fieldname": "start_date", "fieldtype": "Date", "label": _("Date"), "width": 110},
		{
			"fieldname": "person",
			"fieldtype": "Link",
			"label": _("Person"),
			"options": "Cit Person",
			"width": 200,
		},
		{
			"fieldname": "type",
			"fieldtype": "Link",
			"label": _("Type"),
			"options": "Cit Event Type",
			"width": 180,
		},
		{
			"fieldname": "attendance_type",
			"fieldtype": "Link",
			"label": _("Attendance Type"),
			"options": "Cit Event Attendance Type",
			"width": 150,
		},
		{
			"fieldname": "name",
			"fieldtype": "Link",
			"label": _("Event"),
			"options": "Cit Event",
			"width": 200,
		},
		{
			"fieldname": "group",
			"fieldtype": "Link",
			"label": _("Group"),
			"options": "Cit Group",
			"width": 180,
		},
	]


def get_data(filters=None):
	filters = filters or {}
	Attendance = frappe.qb.DocType("Cit Event Attendance")
	Event = frappe.qb.DocType("Cit Event")

	query = (
		frappe.qb.from_(Attendance)
		.join(Event)
		.on(Event.name == Attendance.parent)
		.select(
			Event.start_date,
			Attendance.person,
			Event.type,
			Attendance.attendance_type,
			Event.name,
			Event.group,
			Event.church,
		)
		.where(Attendance.person.isnotnull() & Attendance.attendance_type.isin(COUNTED_TYPES))
		.where((Event.start_date <= today()) & (Event.auto_repeat == 0))
		.orderby(Event.start_date, order=Order.desc)
		.orderby(Attendance.person)
	)
	if filters.get("from_date"):
		query = query.where(Event.start_date >= filters["from_date"])
	if filters.get("to_date"):
		query = query.where(Event.start_date <= filters["to_date"])
	if filters.get("event"):
		query = query.where(Event.name == filters["event"])
	if filters.get("group"):
		query = query.where(Event.group == filters["group"])
	return scoped(query, Event, filters).run(as_dict=True)
