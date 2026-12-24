# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

import frappe

OLD = "EvangelizeIT"
NEW = "Evangelizeit"


def execute():
	"""Show the new spelling of Evangelizeit on the sites that connected under the old one.

	Members read the name of the OAuth Client on the Allow screen. Both names are only shown: a call finds
	its site by the site's own name and key.
	"""
	# church-scope: a patch renames the app for the whole site
	for site in frappe.get_all("Cit Connected Site", fields=["name", "app_title", "oauth_client"]):
		# MariaDB takes both spellings for the same, so this compares them in Python.
		if site.app_title != OLD:
			continue
		frappe.db.set_value("Cit Connected Site", site.name, "app_title", NEW, update_modified=False)
		app_name = frappe.db.get_value("OAuth Client", site.oauth_client, "app_name") or ""
		frappe.db.set_value(
			"OAuth Client", site.oauth_client, "app_name", app_name.replace(OLD, NEW), update_modified=False
		)
