import frappe
from frappe import _
from frappe.query_builder.functions import Count

from churchit.church_scope import get_church_columns, scoped
from churchit.utils import set_report_link_titles


def execute(filters=None):
	columns = [*get_columns(), *get_church_columns(filters)]
	data = get_data(filters)
	set_report_link_titles(columns, data)
	return columns, data


def get_columns():
	return [
		{"fieldname": "name", "fieldtype": "Link", "label": _("Group"), "options": "Cit Group", "width": 250},
		{"fieldname": "status", "fieldtype": "Data", "label": _("Status"), "width": 100},
		{"fieldname": "members", "fieldtype": "Int", "label": _("Members"), "width": 100},
		{"fieldname": "description", "fieldtype": "Data", "label": _("Description"), "width": 300},
	]


def get_data(filters=None):
	filters = filters or {}

	Group = frappe.qb.DocType("Cit Group")
	GroupMember = frappe.qb.DocType("Cit Group Member")

	query = (
		frappe.qb.from_(Group)
		.left_join(GroupMember)
		.on(GroupMember.parent == Group.name)
		.select(
			Group.name,
			Group.church,
			Group.status,
			Count(GroupMember.name).as_("members"),
			Group.description,
		)
		.groupby(Group.name)
		.orderby(Group.group_name)
	)

	if filters.get("status"):
		query = query.where(Group.status == filters["status"])
	if filters.get("from_date"):
		query = query.where(Group.creation >= filters["from_date"])
	if filters.get("to_date"):
		query = query.where(Group.creation <= filters["to_date"])

	return scoped(query, Group, filters).run(as_dict=True)
