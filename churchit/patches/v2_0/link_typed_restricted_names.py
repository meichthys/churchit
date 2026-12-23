# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

import frappe

from churchit.cit_people.doctype.cit_pickup_restriction.cit_pickup_restriction import get_people_named


def execute():
	"""Link each typed Restricted Name to the one person of the child's household who has it, as typing one now does.

	A save, so the record's timeline tells staff who was linked.
	"""
	for name in frappe.get_all(
		"Cit Pickup Restriction",
		filters={"restricted_person": ("is", "not set"), "restricted_name": ("is", "set")},
		pluck="name",
	):
		restriction = frappe.get_doc("Cit Pickup Restriction", name)
		people = get_people_named(restriction.child, restriction.restricted_name)
		if len(people) != 1:
			continue
		(person,) = people
		restriction.update({"restricted_person": person.name, "restricted_name": person.full_name})
		# An old record may miss a value that a newer version requires.
		restriction.flags.ignore_validate = restriction.flags.ignore_mandatory = True
		restriction.save(ignore_permissions=True, ignore_version=False)
