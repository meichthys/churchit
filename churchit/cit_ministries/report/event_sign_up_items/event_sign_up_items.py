import frappe
from frappe import _
from frappe.utils import escape_html

from churchit.church_scope import get_church_columns, scoped


def execute(filters=None):
	columns = [*get_columns(), *get_church_columns(filters)]
	data = get_data(filters)
	return columns, data


def get_columns():
	return [
		{
			"fieldname": "sign_up_display",
			"fieldtype": "HTML",
			"label": _("Sign Up"),
			"width": 250,
		},
		{
			"fieldname": "event_display",
			"fieldtype": "HTML",
			"label": _("Event"),
			"width": 200,
		},
		{
			"fieldname": "item",
			"fieldtype": "Link",
			"label": _("Item"),
			"options": "Cit Sign-Up Item",
			"width": 200,
		},
		{
			"fieldname": "person_display",
			"fieldtype": "HTML",
			"label": _("Person"),
			"width": 250,
		},
		{"fieldname": "my_quantity", "fieldtype": "Int", "label": _("Quantity"), "width": 100},
	]


def get_data(filters=None):
	filters = filters or {}

	SignUp = frappe.qb.DocType("Cit Event Sign-Up")
	SignUpItem = frappe.qb.DocType("Cit Event Sign-Up Item")
	Event = frappe.qb.DocType("Cit Event")
	Person = frappe.qb.DocType("Cit Person")

	query = (
		frappe.qb.from_(SignUp)
		.inner_join(SignUpItem)
		.on(SignUp.name == SignUpItem.parent)
		.inner_join(Event)
		.on(SignUp.event == Event.name)
		.left_join(Person)
		.on(SignUp.person == Person.name)
		.select(
			SignUp.name,
			SignUp.title,
			SignUp.event,
			Event.church,
			Event.event_name,
			SignUpItem.item,
			SignUp.person,
			Person.full_name,
			SignUp.registrant_name,
			SignUpItem.my_quantity,
		)
		.orderby(SignUp.name)
		.orderby(SignUp.event)
		.orderby(SignUpItem.item)
	)

	if filters.get("event"):
		query = query.where(SignUp.event == filters["event"])
	if filters.get("item"):
		query = query.where(SignUpItem.item == filters["item"])
	if filters.get("person"):
		query = query.where(SignUp.person == filters["person"])

	rows = scoped(query, Event, filters).run(as_dict=True)

	# Format as clickable links with titles. A guest typed the registrant name, so every label is escaped.
	for row in rows:
		row["sign_up_display"] = (
			f'<a href="/desk/cit-event-sign-up/{row["name"]}">{escape_html(row["title"])}</a>'
		)
		row["event_display"] = (
			f'<a href="/desk/cit-event/{row["event"]}">{escape_html(row["event_name"])}</a>'
		)
		row["person_display"] = (
			f'<a href="/desk/cit-person/{row["person"]}">{escape_html(row["full_name"])}</a>'
			if row["person"]
			else escape_html(row["registrant_name"])
		)

	return rows
