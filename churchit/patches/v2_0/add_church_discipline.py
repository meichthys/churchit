# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

import frappe

from churchit.ai.flow_switch import forget_missing_blocked_doctypes
from churchit.ai.switch import SETTINGS
from churchit.cit_people.doctype.cit_inactive_reason.cit_inactive_reason import create_inactive_reasons
from churchit.cit_people.position_profiles import STARTER_PROFILES

DISCIPLINE_DOCTYPES = {
	"private_model_doctypes": ("Cit Discipline Case",),
	"blocked_knowledge_doctypes": ("Cit Discipline Case", "Cit Discipline Step"),
}


def execute():
	"""Give an existing site the Inactive Reason that a Discipline Case sets, the Church Discipline profile on
	the Pastor, Elder and Deacon positions, and keep cases away from AI.

	A new site gets all three at install. A position that already gives a profile keeps it. The holders get
	the profile after the migrate (`sync_all_role_profiles`), because the fixtures add it after the patches.
	Each AI list takes the discipline doctypes only when it has rows, so a list that a church emptied on
	purpose stays empty.
	"""
	create_inactive_reasons()
	for position, profile in STARTER_PROFILES.items():
		has_one = frappe.db.get_value("Cit Position Type", position, "role_profile")
		if frappe.db.exists("Cit Position Type", position) and not has_one:
			frappe.db.set_value("Cit Position Type", position, "role_profile", profile)

	forget_missing_blocked_doctypes()  # a row of a removed doctype fails the save; after_migrate runs too late
	settings = frappe.get_single(SETTINGS)
	missing = [
		(table, doctype)
		for table, doctypes in DISCIPLINE_DOCTYPES.items()
		if settings.get(table)
		for doctype in doctypes
		if doctype not in {row.document_type for row in settings.get(table)}
	]
	for table, doctype in missing:
		settings.append(table, {"document_type": doctype})
	if missing:
		settings.save()
