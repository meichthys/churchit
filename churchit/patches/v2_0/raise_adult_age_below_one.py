# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

import frappe
from frappe.utils import cint

from churchit.cit_people.derived import refresh_daily


def execute():
	"""Put 18 where People Settings holds an Adult Age below 1, which a save refuses now.

	With 0, everybody whose age the church knows was an Adult, so each Life Stage is worked out again.
	"""
	if cint(frappe.db.get_single_value("Cit People Settings", "adult_age")) < 1:
		frappe.db.set_single_value("Cit People Settings", "adult_age", 18)
		refresh_daily()
