# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

from frappe.www import contact

from churchit.cit_foundations.doctype.cit_church.cit_church import (
	ADDRESS_FIELDS,
	church_contact_details,
	get_church,
	get_church_address,
)

sitemap = 1


def get_context(context):
	"""Frappe's contact page, showing the Church record's name and address unless the settings say it differs.

	The form posts to ``cit_website.contact.send_message``, which sends the message to this church.
	"""
	out = contact.get_context(context)
	church = get_church()
	if church and not out.get("contact_address_differs"):
		out.update({field: None for field in ADDRESS_FIELDS})
		out.update(get_church_address(church) or {})
		out["address_title"] = church.church_name
	details = church_contact_details(church)
	out.update({"phone": details.phone, "email_id": details.email})
	return out
