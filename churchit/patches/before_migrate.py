# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""before_migrate hook. A migrate makes the doctypes of the modules on Frappe's list, and before Frappe
16.60.0 that can be the list from before the update (frappe/frappe#44902). A module that is new in the update
would then have no doctypes, and a patch that names one would stop the migrate."""

import frappe


def execute() -> None:
	"""Read the modules of the installed apps again, as Frappe 16.60.0 does."""
	frappe.setup_module_map(include_all_apps=False)
