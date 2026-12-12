import frappe
from frappe.query_builder.functions import Count

from churchit.church_scope import scoped
from churchit.cit_people.membership import living_people_filter
from churchit.query import month_day_this_week


@frappe.whitelist(methods=["GET", "POST"])
def get_count() -> int:
	"""Number card: the living people whose birthday falls this week, in the caller's churches. Reads only."""
	frappe.has_permission("Cit Person", "report", throw=True)
	Person = frappe.qb.DocType("Cit Person")
	query = (
		frappe.qb.from_(Person)
		.select(Count("*"))
		.where(month_day_this_week(Person.birth_month, Person.birth_day))
		.where(living_people_filter(Person))
	)
	return scoped(query, Person, {}).run()[0][0]
