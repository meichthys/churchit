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
	columns = [*get_columns(), *get_church_columns(filters)]
	data = get_data(filters)
	set_report_link_titles(columns, data)
	return columns, data


def get_columns():
	return [
		{
			"fieldname": "person",
			"fieldtype": "Link",
			"label": _("Person"),
			"options": "Cit Person",
			"width": 200,
		},
		{
			"fieldname": "event",
			"fieldtype": "Link",
			"label": _("Event"),
			"options": "Cit Event",
			"width": 200,
		},
		{
			"fieldname": "type",
			"fieldtype": "Link",
			"label": _("Event Type"),
			"options": "Cit Event Type",
			"width": 150,
		},
		{
			"fieldname": "group",
			"fieldtype": "Link",
			"label": _("Group"),
			"options": "Cit Group",
			"width": 180,
		},
		{"fieldname": "start_date", "fieldtype": "Date", "label": _("Date"), "width": 120},
		{
			"fieldname": "attendance_type",
			"fieldtype": "Link",
			"label": _("Attendance Type"),
			"options": "Cit Event Attendance Type",
			"width": 150,
		},
	]


def get_data(filters=None):
	filters = filters or {}

	Attendance = frappe.qb.DocType("Cit Event Attendance")
	Event = frappe.qb.DocType("Cit Event")

	query = (
		frappe.qb.from_(Attendance)
		.inner_join(Event)
		.on(Event.name == Attendance.parent)
		.select(
			Attendance.person,
			Attendance.parent.as_("event"),
			Event.type,
			Event.group,
			Event.start_date,
			Attendance.attendance_type,
			Event.church,
		)
		.where(Attendance.attendance_type.isin(COUNTED_TYPES) & (Event.start_date <= today()))
		.where(Event.auto_repeat == 0)
		.orderby(Event.start_date, order=Order.desc)
		.orderby(Attendance.person)
	)

	if filters.get("person"):
		query = query.where(Attendance.person == filters["person"])
	if filters.get("event_type"):
		query = query.where(Event.type == filters["event_type"])
	if filters.get("group"):
		query = query.where(Event.group == filters["group"])
	if filters.get("start"):
		query = query.where(Event.start_date >= filters["start"])
	if filters.get("end"):
		query = query.where(Event.start_date <= filters["end"])

	return scoped(query, Event, filters).run(as_dict=True)
