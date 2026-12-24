# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Doctypes whose records churchit's own AI features send only to a Local or Zero retention model.

Church AI Settings keeps them in Only for Local or Zero Retention Models (private_model_doctypes). The
runner (churchit.ai.runner) gives a prompt with one of their records to the Private Work agent and
refuses it unless that agent's model has one of those labels. Chats and AI apps work with their
user's permissions and are not limited by the list. It is separate from Blocked from Flow Knowledge.
"""

import frappe

from churchit.ai.flow_switch import forget_missing_blocked_doctypes
from churchit.ai.switch import SETTINGS

# Care, counseling, church discipline, private notes, prayer, giving, payroll, background checks, who may
# or may not pick up a child, alms, member transfers, meeting minutes and connection cards with their photos
# (a family card holds children's names). Never Person or Church Email.
RECOMMENDED = (
	"Cit Alms Request",
	"Cit Authorized Pickup",
	"Cit Background Check",
	"Cit Care Assignment",
	"Cit Care Request",
	"Cit Collection",
	"Cit Connection Card",
	"Cit Connection Card Photo",
	"Cit Counseling Case",
	"Cit Discipline Case",
	"Cit Giving Import",
	"Cit Giving Statement",
	"Cit Meeting Minutes",
	"Cit Member Transfer",
	"Cit Online Donation",
	"Cit Pay Run",
	"Cit Pay Slip",
	"Cit Payroll Due Item",
	"Cit Payroll Employer",
	"Cit Payroll Worker",
	"Cit US Tax Answers",
	"Cit Person Note",
	"Cit Pickup Restriction",
	"Cit Pledge",
	"Cit Prayer",
	"Cit Prayer Request",
	"Cit Visitation Log",
)


def get_private_doctypes() -> set[str]:
	"""The doctypes in Church AI Settings' Only for Local or Zero Retention Models."""
	return frappe.get_cached_doc(SETTINGS).private_doctypes


def fill_private_doctypes() -> None:
	"""after_install: start an empty list with the recommended doctypes. A list with rows stays as it
	is, so it is safe to run again."""
	settings = frappe.get_single(SETTINGS)
	if not settings.private_model_doctypes:
		add_recommended_private_doctypes(settings)


def add_recommended_private_doctypes(settings) -> int:
	"""Add each recommended doctype that the list lacks, keep every row, and return how many it added."""
	missing = [doctype for doctype in RECOMMENDED if doctype not in settings.private_doctypes]
	for doctype in missing:
		settings.append("private_model_doctypes", {"document_type": doctype})
	if missing:
		settings.save()
	return len(missing)


def add_to_lists_with_rows(doctypes: dict[str, tuple[str, ...]]) -> None:
	"""A patch that adds a private doctype: put it on the two lists of Church AI Settings, given as {table:
	doctypes}. A list without rows stays as it is, because a church emptied it on purpose."""
	forget_missing_blocked_doctypes()  # a row of a removed doctype fails the save; after_migrate runs too late
	settings = frappe.get_single(SETTINGS)
	missing = [
		(table, doctype)
		for table, names in doctypes.items()
		if settings.get(table)
		for doctype in names
		if doctype not in {row.document_type for row in settings.get(table)}
	]
	for table, doctype in missing:
		settings.append(table, {"document_type": doctype})
	if missing:
		settings.save()


@frappe.whitelist(methods=["POST"])
def use_recommended_private_doctypes() -> int:
	"""Add each recommended doctype missing from Only for Local or Zero Retention Models. Changes data.

	The list is on Church AI Settings. For System Managers and Church Managers; it works while AI is
	off. It keeps every row, a row that an admin added included, and returns how many rows it added.
	"""
	frappe.only_for(("System Manager", "Church Manager"), message=True)
	return add_recommended_private_doctypes(frappe.get_single(SETTINGS))
