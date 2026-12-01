# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Move the default fund from Giving Settings to a tick on the Fund itself.

Giving Settings' Default Fund pre-selected a fund on the /give page and on new
Collection donation rows. The flag now lives on Fund as Default Fund so a Church
Manager sees it on the form the fund is edited from, and so a new Expense Type
can read the same choice. This patch forwards the stored name once, then clears
the Singles row the old field wrote to.
"""

import frappe


def execute():
	fund = _stored_default_fund()
	if fund and frappe.db.exists("Fund", fund):
		frappe.db.set_value("Fund", fund, "is_default", 1)
	frappe.db.delete("Singles", {"doctype": "Giving Settings", "field": "default_fund"})


def _stored_default_fund() -> str | None:
	"""Read the raw value from tabSingles; the field has already left the DocType JSON."""
	rows = frappe.db.sql(
		"select value from `tabSingles` where doctype=%s and field=%s",
		("Giving Settings", "default_fund"),
	)
	return rows[0][0] if rows and rows[0][0] else None
