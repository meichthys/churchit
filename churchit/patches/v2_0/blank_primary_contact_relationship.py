# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

import frappe


def execute():
	"""Clear the relationship that each family's primary contact had to themselves.

	A family labelled its primary contact Husband or Wife like their spouse. Each member's relationship is
	to the primary contact, so their own row now stays blank.
	"""
	Family = frappe.qb.DocType("Cit Family")
	Member = frappe.qb.DocType("Cit Family Members")
	contacts = (
		frappe.qb.from_(Member)
		.join(Family)
		.on((Member.parent == Family.name) & (Member.parenttype == "Cit Family"))
		.select(Member.name)
		.where((Member.member == Family.primary_contact) & Member.relationship_to_primary_contact.isnotnull())
		.where(Member.relationship_to_primary_contact != "")
	).run(pluck=True)
	if contacts:
		frappe.qb.update(Member).set(Member.relationship_to_primary_contact, None).where(
			Member.name.isin(contacts)
		).run()
