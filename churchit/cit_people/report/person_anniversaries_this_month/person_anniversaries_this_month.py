import frappe
from frappe import _
from frappe.utils import getdate

from churchit.church_scope import get_church_columns, scoped
from churchit.cit_people.doctype.cit_family.cit_family import primary_contacts
from churchit.cit_people.membership import living_people_filter
from churchit.query import DayOfMonth, Month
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
			"label": _("Person"),
			"options": "Cit Person",
			"width": 200,
		},
		{"fieldname": "anniversary", "fieldtype": "Date", "label": _("Anniversary"), "width": 120},
		{"fieldname": "marriage_years", "fieldtype": "Int", "label": _("Years"), "width": 80},
		{
			"fieldname": "spouse",
			"fieldtype": "Link",
			"label": _("Spouse"),
			"options": "Cit Person",
			"width": 200,
		},
	]


def get_data(filters=None):
	Person = frappe.qb.DocType("Cit Person")
	Spouse = frappe.qb.DocType("Cit Person").as_("spouse")

	query = (
		frappe.qb.from_(Person)
		.left_join(Spouse)
		.on(Spouse.name == Person.spouse)
		.select(
			Person.name,
			Person.church,
			Person.anniversary,
			Person.anniversary_year_unknown,
			Person.marriage_years,
			Person.spouse,
		)
		.where(
			Person.anniversary.isnotnull()
			& (Month(Person.anniversary) == getdate().month)
			& Person.name.isin(primary_contacts())
		)
		.where(living_people_filter(Person) & (Spouse.name.isnull() | living_people_filter(Spouse)))
		.orderby(DayOfMonth(Person.anniversary))
		.orderby(Person.full_name)
	)
	rows = scoped(query, Person, filters).run(as_dict=True)
	for row in rows:
		if row.anniversary_year_unknown:
			row.marriage_years = None
	return rows
