# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Keep the Payments app before Churchit in the order of the installed apps.

When two apps replace the same method of Frappe, the one installed last wins. Payments puts an older copy in
place of the save of a web form, which lets a visitor make a record of any doctype (frappe/payments#276), and
hooks.py puts Frappe's own back. A church that adds online giving later installs Payments after Churchit.
"""

import json

import frappe

PAYMENTS = "payments"


def put_payments_first(app_name: str = PAYMENTS) -> None:
	"""after_app_install hook, and a patch for the sites that already have both apps."""
	apps = list(frappe.get_installed_apps())
	if app_name != PAYMENTS or PAYMENTS not in apps or apps.index(PAYMENTS) < apps.index("churchit"):
		return
	apps.remove(PAYMENTS)
	apps.insert(apps.index("churchit"), PAYMENTS)
	frappe.db.set_global("installed_apps", json.dumps(apps))
	frappe.clear_cache()  # Frappe keeps the hooks in the order of the apps
