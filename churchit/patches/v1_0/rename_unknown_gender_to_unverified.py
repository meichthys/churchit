# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Rename the Unknown gender to Unverified on each Person and in Frappe's Gender list.

Unknown reads as a settled answer; Unverified names the starting point for a person whose gender
has not yet been confirmed. Marital Status and Spouse stay hidden on the form until a church sets
Male or Female, so leaving a new person on Unverified is safe.
"""

import frappe


def execute():
	Person = frappe.qb.DocType("Person")
	frappe.qb.update(Person).set(Person.gender, "Unverified").where(Person.gender == "Unknown").run()

	if not frappe.db.exists("Gender", "Unverified"):
		frappe.get_doc({"doctype": "Gender", "gender": "Unverified"}).insert(ignore_permissions=True)
	if frappe.db.exists("Gender", "Unknown"):
		frappe.delete_doc("Gender", "Unknown", force=True)
