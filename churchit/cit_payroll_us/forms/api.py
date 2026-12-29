# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

import frappe
from frappe import _

from churchit.cit_payroll.packs import has_role
from churchit.cit_payroll_us.forms import fill_w2


@frappe.whitelist()
def download_w2(worker: str, year: int):
	"""Stream a filled Form W-2 for one worker. Nothing is stored; the file goes straight to the browser."""
	if not has_role("Payroll"):
		frappe.throw(_("Only the church's payroll people can fill in a Form W-2."), frappe.PermissionError)
	default_church = frappe.defaults.get_defaults().church
	church = frappe.db.get_value("Cit Payroll Worker", worker, "church")
	if default_church and church != default_church:
		frappe.throw(_("That worker belongs to another church."), frappe.PermissionError)
	pdf, filename = fill_w2(worker, int(year))
	frappe.response["type"] = "stream"
	frappe.response["filename"] = filename
	frappe.response["content_type"] = "application/pdf"
	frappe.response["http_status_code"] = 200
	frappe.response["stream"] = pdf