# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

import frappe
from frappe import _

from churchit.cit_payroll_us.forms import fill_w2


@frappe.whitelist()
def download_w2(worker: str, year: int):
	"""Stream a filled Form W-2 for one worker. Nothing is stored; the file goes straight to the browser."""
	frappe.only_for("Church Payroll Editor")
	# has_permission reads the church scope of the worker, so another church's worker is refused here.
	if not frappe.has_permission("Cit Payroll Worker", "read", doc=worker):
		frappe.throw(_("You cannot fill a Form W-2 for that worker."), frappe.PermissionError)
	pdf = fill_w2(worker, int(year))
	frappe.response["type"] = "stream"
	frappe.response["filename"] = f"w2-{int(year)}.pdf"
	frappe.response["content_type"] = "application/pdf"
	frappe.response["http_status_code"] = 200
	frappe.response["stream"] = pdf
