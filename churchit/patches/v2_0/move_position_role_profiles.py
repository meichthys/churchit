# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

import frappe

from churchit.cit_people.position_profiles import give_starter_profile


def execute():
	"""Move the one Role Profile of each Position Type into its Role Profiles table. The old column stays
	after its field is gone."""
	if not frappe.db.has_column("Cit Position Type", "role_profile"):
		return
	PositionType = frappe.qb.DocType("Cit Position Type")
	rows = (
		frappe.qb.from_(PositionType)
		.select(PositionType.name, PositionType.role_profile)
		.where(PositionType.role_profile.isnotnull() & (PositionType.role_profile != ""))
		.run()
	)
	for position_type, profile in rows:
		give_starter_profile(position_type, profile)
