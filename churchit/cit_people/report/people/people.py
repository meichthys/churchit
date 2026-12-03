import frappe
from frappe import _
from frappe.query_builder import Criterion
from frappe.query_builder.functions import GroupConcat
from frappe.utils import nowdate

from churchit.church_scope import get_church_columns, scoped
from churchit.cit_people.membership import is_active_member
from churchit.utils import set_report_link_titles


def execute(filters=None):
	columns = [*get_columns(), *get_church_columns(filters)]
	data = get_data(filters)
	set_report_link_titles(columns, data)
	return columns, data


def get_columns():
	return [
		{"fieldname": "name", "fieldtype": "Link", "label": _("Name"), "options": "Cit Person", "width": 200},
		{
			"fieldname": "family",
			"fieldtype": "Link",
			"label": _("Family"),
			"options": "Cit Family",
			"width": 150,
		},
		# The datatable right-aligns a column whose first value is empty.
		{"fieldname": "roles", "fieldtype": "Data", "label": _("Roles"), "width": 250, "align": "left"},
		{
			"fieldname": "membership",
			"fieldtype": "Link",
			"label": _("Membership"),
			"options": "Cit Membership Type",
			"width": 130,
		},
		{
			"fieldname": "membership_status",
			"fieldtype": "Link",
			"label": _("Status"),
			"options": "Cit Member Status",
			"width": 120,
		},
		{"fieldname": "birthday", "fieldtype": "Date", "label": _("Birthday"), "width": 120},
		{"fieldname": "is_baptized", "fieldtype": "Check", "label": _("Baptized"), "width": 80},
	]


def get_data(filters=None):
	filters = filters or {}
	today = nowdate()

	Person = frappe.qb.DocType("Cit Person")
	Position = frappe.qb.DocType("Cit Position")
	PositionType = frappe.qb.DocType("Cit Position Type")
	LifeEvent = frappe.qb.DocType("Cit Life Event")

	roles = GroupConcat(PositionType.position).distinct().separator(", ").as_("roles")

	is_baptized_subq = (
		frappe.qb.from_(LifeEvent)
		.select(LifeEvent.parent)
		.where((LifeEvent.parenttype == "Cit Person") & (LifeEvent.event_type == "Baptism"))
	)

	query = (
		frappe.qb.from_(Person)
		.left_join(Position)
		.on(
			(Position.parent == Person.name)
			& (Position.parenttype == "Cit Person")
			& (Position.end_date.isnull() | (Position.end_date >= today))
		)
		.left_join(PositionType)
		.on(PositionType.name == Position.position)
		.select(
			Person.name,
			Person.church,
			Person.membership,
			Person.membership_status,
			Person.family,
			Person.birth_date.as_("birthday"),
			roles,
			Person.name.isin(is_baptized_subq).as_("is_baptized"),
		)
		.groupby(Person.name)
		.orderby(Person.full_name)
	)

	if filters.get("person_name"):
		query = query.where(Person.full_name.like(f"%{filters['person_name']}%"))
	if filters.get("is_member"):
		query = query.where(is_active_member(Person))
	if filters.get("is_baptized"):
		query = query.where(Person.name.isin(is_baptized_subq))
	if filters.get("family"):
		query = query.where(Person.family == filters["family"])
	if filters.get("role"):
		ActivePosition = frappe.qb.DocType("Cit Position")
		role_subquery = (
			frappe.qb.from_(ActivePosition)
			.select(ActivePosition.parent)
			.where(
				(ActivePosition.position == filters["role"])
				& (ActivePosition.end_date.isnull() | (ActivePosition.end_date >= today))
			)
		)
		query = query.where(Person.name.isin(role_subquery))

	return scoped(query, Person, filters).run(as_dict=True)
