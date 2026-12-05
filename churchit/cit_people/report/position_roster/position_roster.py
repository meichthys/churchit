import frappe
from frappe import _
from frappe.utils import getdate

from churchit.church_scope import get_church_columns, scoped
from churchit.contacts import primary_email_query, primary_phone_query
from churchit.utils import set_report_link_titles


def execute(filters=None):
	columns = [*get_columns(), *get_church_columns(filters)]
	data = get_data(filters)
	set_report_link_titles(columns, data)
	return columns, data


def get_columns():
	return [
		{
			"fieldname": "position",
			"fieldtype": "Link",
			"label": _("Position"),
			"options": "Cit Position Type",
			"width": 160,
		},
		{
			"fieldname": "person",
			"fieldtype": "Link",
			"label": _("Person"),
			"options": "Cit Person",
			"width": 220,
		},
		{"fieldname": "start_date", "fieldtype": "Date", "label": _("Term Start"), "width": 110},
		{"fieldname": "end_date", "fieldtype": "Date", "label": _("Term End"), "width": 110},
		{"fieldname": "primary_phone", "fieldtype": "Data", "label": _("Phone"), "width": 130},
		{"fieldname": "email", "fieldtype": "Data", "label": _("Email"), "width": 200},
		{"fieldname": "notes", "fieldtype": "Small Text", "label": _("Notes"), "width": 300},
	]


def get_data(filters=None):
	only_active = (filters or {}).get("only_active", 1)

	Position = frappe.qb.DocType("Cit Position")
	Person = frappe.qb.DocType("Cit Person")

	query = (
		frappe.qb.from_(Position)
		.left_join(Person)
		.on(Person.name == Position.parent)
		.select(
			Position.position,
			Position.parent.as_("person"),
			Person.church,
			Position.start_date,
			Position.end_date,
			primary_phone_query(Person).as_("primary_phone"),
			primary_email_query(Person).as_("email"),
			Position.notes,
		)
		.where(Position.parenttype == "Cit Person")
		.orderby(Position.position)
		.orderby(Person.full_name)
	)

	if only_active:
		today = getdate()
		query = query.where(
			(Position.start_date.isnull() | (Position.start_date <= today))
			& (Position.end_date.isnull() | (Position.end_date >= today))
		)

	return scoped(query, Person, filters).run(as_dict=True)
