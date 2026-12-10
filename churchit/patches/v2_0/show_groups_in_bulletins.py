# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

import frappe


def execute():
	"""Tick the new Groups section in Bulletin Settings on a site that saved its settings before.

	Frappe gives a Single its defaults only while it stores nothing, so a site that saved Bulletin
	Settings would read the new box as unticked. Model sync gives Bulletins and Sections Per Church
	rows the default itself.
	"""
	if "show_groups" not in frappe.db.get_singles_dict("Cit Bulletin Settings"):
		frappe.db.set_single_value("Cit Bulletin Settings", "show_groups", 1)
