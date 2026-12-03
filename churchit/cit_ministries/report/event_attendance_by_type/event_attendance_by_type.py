import frappe
from frappe import _
from frappe.query_builder.functions import Count
from frappe.utils import today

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
			"fieldname": "event",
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
		{"fieldname": "attendance_count", "fieldtype": "Int", "label": _("Attendance Count"), "width": 150},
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
			Attendance.parent.as_("event"),
			Event.group,
			Event.church,
			Count(Attendance.person).as_("attendance_count"),
		)
		.where(Attendance.attendance_type.isin(COUNTED_TYPES) & (Event.start_date <= today()))
		.where(Event.auto_repeat == 0)
		.groupby(Attendance.parent, Event.group, Event.church)
	)
	if filters.get("group"):
		query = query.where(Event.group == filters["group"])
	return scoped(query, Event, filters).run(as_dict=True)
