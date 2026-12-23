# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Notification subclass that keeps role recipients inside the document's church and members to their consent.

It also sends nothing to the address or number of a child with an active Pickup Restriction.
"""

import frappe
from frappe.email.doctype.notification.notification import Notification

from churchit.church_scope import document_church, has_church_access, is_multi_church
from churchit.cit_communications.consent import closed_values, refused_values
from churchit.cit_communications.doctype.cit_communication_consent.cit_communication_consent import EMAIL, SMS


class ScopedNotification(Notification):
	def get_list_of_recipients(self, doc, context):
		recipients, cc, bcc = super().get_list_of_recipients(doc, context)
		recipients = drop_out_of_scope(recipients, doc, "email")
		if not is_under_church_consent(doc):
			return recipients, cc, bcc
		return tuple(drop_refused(values, doc, "email", EMAIL) for values in (recipients, cc, bcc))

	def get_receiver_list(self, doc, context, field_on_user="mobile_no", recipient_extractor_func=None):
		receivers = super().get_receiver_list(doc, context, field_on_user, recipient_extractor_func)
		receivers = drop_out_of_scope(receivers, doc, field_on_user)
		if not is_under_church_consent(doc):
			return receivers
		return drop_refused(receivers, doc, field_on_user, SMS)


def is_under_church_consent(doc) -> bool:
	"""Church consent covers churchit's and Frappe's doctypes, not another app's messages (an ERPNext invoice)."""
	return frappe.local.module_app.get(frappe.scrub(doc.meta.module)) in ("churchit", "frappe")


def drop_out_of_scope(values, doc, field):
	"""Remove users whose Church permission excludes the document's church.

	Values that belong to no user (a member's address) and users with no Church
	permission are kept. Role recipients are resolved with ignore_permissions in
	Frappe, so this is the only place the church boundary is applied to them.
	"""
	if not is_multi_church():
		return values
	church = document_church(doc)
	if not church:
		return values
	users = users_by_field(values, field)
	return [value for value in values if value not in users or has_church_access(users[value].name, church)]


def drop_refused(values, doc, field, channel):
	"""Remove addresses or numbers that no one holding them lets the church use on *channel*, or that are closed.

	A Notification has no purpose, so only consent for every purpose counts. Staff
	logins are kept: what they receive is their work, not the church contacting them.
	"""
	if not values:
		return values
	staff = {
		value for value, user in users_by_field(values, field).items() if user.user_type == "System User"
	}
	others = [value for value in values if value not in staff]
	person = doc.name if doc.doctype == "Cit Person" else doc.get("person")
	left_out = refused_values(others, channel) | closed_values(others, channel, person)
	return [value for value in values if value not in left_out]


def users_by_field(values, field):
	if not values:
		return {}
	rows = frappe.get_all(
		"User", filters={field: ("in", values), "enabled": 1}, fields=["name", "user_type", field]
	)
	return {row.get(field): row for row in rows}
