# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

import frappe

from churchit.ai.private_doctypes import add_to_lists_with_rows
from churchit.cit_people.doctype.cit_inactive_reason.cit_inactive_reason import create_inactive_reasons
from churchit.cit_people.position_profiles import STARTER_PROFILES, give_starter_profile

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
		if frappe.db.exists("Cit Position Type", position):
			give_starter_profile(position, profile)
	add_to_lists_with_rows(DISCIPLINE_DOCTYPES)
