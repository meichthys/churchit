import frappe
from frappe.query_builder.functions import Count

from churchit.church_scope import scoped
from churchit.cit_people.doctype.cit_family.cit_family import primary_contacts
from churchit.cit_people.membership import living_people_filter
from churchit.query import falls_this_week


@frappe.whitelist(methods=["GET", "POST"])
def get_count() -> int:
	"""Number card: the wedding anniversaries this week, one per household, in the caller's churches. Reads only."""
	frappe.has_permission("Cit Person", "report", throw=True)
	Person = frappe.qb.DocType("Cit Person")
	Spouse = frappe.qb.DocType("Cit Person").as_("spouse")

	query = (
		frappe.qb.from_(Person)
		.left_join(Spouse)
		.on(Spouse.name == Person.spouse)
		.select(Count("*"))
		.where(
			Person.anniversary.isnotnull()
			& falls_this_week(Person.anniversary)
			& Person.name.isin(primary_contacts())
		)
		.where(living_people_filter(Person) & (Spouse.name.isnull() | living_people_filter(Spouse)))
	)
	return scoped(query, Person, {}).run()[0][0]
