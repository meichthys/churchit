# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

import frappe

from churchit.ai.private_doctypes import add_to_lists_with_rows
from churchit.cit_setup.doctype.cit_features.user_dock import APP, add_shipped_entry

DOCK_ENTRY = "Church Payroll"
PAYROLL_DOCTYPES = (
	"Cit Pay Run",
	"Cit Pay Slip",
	"Cit Payroll Due Item",
	"Cit Payroll Employer",
	"Cit Payroll Worker",
)
PAYROLL_TABLES = ("Cit Pay Slip Line", "Cit Regular Pay")


def execute():
	"""Prepare an existing site for payroll, which stays off until a System Manager turns it on.

	Pay stays away from AI, and each user's saved dock gets the Church Payroll entry, which shows only while
	payroll is on, to users with a payroll role and to Workspace Managers. A saved dock is the whole rail, so a
	new entry never reaches it by itself.
	"""
	add_to_lists_with_rows(
		{
			"private_model_doctypes": PAYROLL_DOCTYPES,
			"blocked_knowledge_doctypes": (*PAYROLL_DOCTYPES, *PAYROLL_TABLES),
		}
	)
	add_dock_entry()


def add_dock_entry():
	for name in frappe.get_all("Dock", filters={"app": APP, "standard": 0, "user": ("!=", "")}, pluck="name"):
		dock = frappe.get_doc("Dock", name)
		if DOCK_ENTRY not in {row.link_to for row in dock.items}:
			add_shipped_entry(dock, DOCK_ENTRY)
			dock.save(ignore_permissions=True)
