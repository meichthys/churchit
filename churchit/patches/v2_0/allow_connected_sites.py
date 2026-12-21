# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

import frappe


def execute():
	"""Tick the new Connected Sites switch in People Settings on a site that saved its settings before.

	Frappe gives a Single its defaults only while it stores nothing, so a site that saved People
	Settings would read the new box as unticked and refuse every app.
	"""
	if "allow_connected_sites" not in frappe.db.get_singles_dict("Cit People Settings"):
		frappe.db.set_single_value("Cit People Settings", "allow_connected_sites", 1)
