# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

import frappe
from frappe import _

from churchit.church_scope import get_church_columns, scoped
from churchit.cit_people.celebrations import occurrence_between
from churchit.cit_people.doctype.cit_family.cit_family import primary_contacts
from churchit.cit_people.membership import living_people_filter
from churchit.query import falls_this_week, this_week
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
	"""One row per household: its anniversary this week and the years married on that day, by day."""
	Person = frappe.qb.DocType("Cit Person")
	Spouse = frappe.qb.DocType("Cit Person").as_("spouse")
	query = (
		frappe.qb.from_(Person)
		.left_join(Spouse)
		.on(Spouse.name == Person.spouse)
		.select(
			Person.name,
			Person.full_name,
			Person.church,
			Person.anniversary,
			Person.anniversary_year_unknown,
			Person.spouse,
		)
		.where(
			Person.anniversary.isnotnull()
			& falls_this_week(Person.anniversary)
			& Person.name.isin(primary_contacts())
		)
		.where(living_people_filter(Person) & (Spouse.name.isnull() | living_people_filter(Spouse)))
	)

	start, end = this_week()
	rows = scoped(query, Person, filters).run(as_dict=True)
	for row in rows:
		wedding = row.anniversary
		row.anniversary = occurrence_between(wedding.month, wedding.day, start, end)
		row.marriage_years = None if row.anniversary_year_unknown else row.anniversary.year - wedding.year
	return sorted(rows, key=lambda row: (row.anniversary, row.full_name))
