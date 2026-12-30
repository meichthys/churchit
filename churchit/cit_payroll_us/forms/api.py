# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

import frappe
from frappe.core.doctype.access_log.access_log import make_access_log

from churchit.cit_payroll.access import EDITOR
from churchit.cit_payroll_us.forms import fill_w2


@frappe.whitelist(methods=["GET"])
def download_w2(worker: str, year: int) -> None:
	"""Download the filled Form W-2 of one worker for one year, which is never stored. Reads only."""
	frappe.only_for(EDITOR, message=True)
	doc = frappe.get_doc("Cit Payroll Worker", worker)
	doc.check_permission("read")
	content = fill_w2(doc, year)
	make_access_log(doctype=doc.doctype, document=doc.name, file_type="PDF", method="Form W-2")
	frappe.local.response.update(
		type="download", filename=f"w2-{year}.pdf", content_type="application/pdf", filecontent=content
	)
