# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

import frappe
from frappe import _


def get_context(context):
	adult_age = frappe.db.get_single_value("Cit People Settings", "adult_age")
	for field in context.web_form_doc.web_form_fields:
		if field.fieldname == "under_adult_age":
			field.label = _("Under {0}?").format(adult_age)
