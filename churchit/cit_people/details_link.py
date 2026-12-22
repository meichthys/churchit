# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""A link a person follows to check their own details, with no login.

The link is a Frappe Web Form Request for the key-only Update Your Details form,
bound to one Person. It works once, for `LINK_DAYS` days, and never while the
person is a child with an active Pickup Restriction: whoever has the link can open
it, and that may be the restricted person.
"""

import frappe
from frappe import _
from frappe.utils import add_days, escape_html, get_url, now_datetime
from frappe.website.doctype.web_form_request.web_form_request import get_web_form_request_query

from churchit.cit_ministries.doctype.cit_ministry_team_assignment.cit_ministry_team_assignment import (
	can_send_email,
)
from churchit.cit_people.doctype.cit_pickup_restriction.cit_pickup_restriction import get_restrictions
from churchit.cit_people.member_access import is_member_only
from churchit.contacts import primary_email

DETAILS_FORM = "update-your-details"
LINK_DAYS = 7
# A fixed date in the past: `creation` can be ahead of the clock when summer time ends or the time zone changes.
LONG_EXPIRED = "1970-01-01"


@frappe.whitelist(methods=["POST"])
def send_details_link(person: str) -> str:
	"""Email *person* a one-time link to check their own details, and return the address. Sends messages.

	The link opens the Update Your Details form. The caller needs an office role that writes the person.
	"""
	doc = frappe.get_doc("Cit Person", person)
	doc.check_permission("write")
	# An Adult writes their Children too, and the refusal below would tell them about a restriction.
	if is_member_only("Cit Person", frappe.session.user, "write"):
		frappe.throw(_("Not permitted"), frappe.PermissionError)
	if get_restrictions([doc.name]):
		frappe.throw(
			_(
				"You can't send a details link for a child with an active Pickup Restriction, because the restricted person might open it. Change the details on this form instead."
			)
		)
	email = primary_email(doc)
	if not email:
		frappe.throw(_("Add an email address on the Details tab before you send a details link."))
	if not can_send_email():
		frappe.throw(_("Set up an outgoing Email Account first."))

	request = make_details_request(doc.name)
	frappe.sendmail(
		recipients=[email],
		subject=_("Please check your details"),
		message=get_message(doc, get_details_url(request)),
		reference_doctype=doc.doctype,
		reference_name=doc.name,
	)
	doc.add_comment("Info", _("Sent a link to update their details to {0}.").format(email))
	return email


def make_details_request(person: str, expires_on=None):
	"""A Web Form Request that opens Update Your Details on *person* until it is used or expires, on
	*expires_on* or LINK_DAYS from now."""
	request = frappe.get_doc(
		{
			"doctype": "Web Form Request",
			"web_form": DETAILS_FORM,
			"expires_on": expires_on or add_days(now_datetime(), LINK_DAYS),
			"references": [{"link_doctype": "Cit Person", "link_name": person}],
		}
	)
	# Only Website Manager may make one; the caller's right to change the person was checked.
	return request.insert(ignore_permissions=True)


def get_details_url(request) -> str:
	return get_url(
		f"/{DETAILS_FORM}/{request.references[0].link_name}/edit{get_web_form_request_query(request.key)}"
	)


def opens_restricted_child(request) -> bool:
	"""True when *request* opens a child who has an active Pickup Restriction."""
	return bool(get_restrictions([row.link_name for row in request.references]))


def get_message(person, url: str) -> str:
	name = escape_html(person.nickname or person.first_name)
	return _(
		"Hello {0},<br><br>Please check the details the church keeps about you, and change anything "
		'that is out of date:<br><br><a href="{1}">Update Your Details</a><br><br>'
		"The link works once, for {2} days. If you did not expect this email, you can ignore it."
	).format(name, url, LINK_DAYS)


def close_details_request(request, method=None):
	"""validate on Web Form Request: a details link changes its one person, once.

	Frappe lets a key add new records as well, and reopen its record until it
	expires. A save as the key holder appends a second reference for a new
	record, so that is refused, and the first use expires the link.
	"""
	if request.web_form != DETAILS_FORM:
		return
	if len(request.references) != 1:
		frappe.throw(_("A details link changes only the person it was sent to."), frappe.PermissionError)
	if request.first_used_on:
		request.expires_on = request.first_used_on


class ClosedToRestrictedChildren:
	"""Web Form Request extension: a details link opens no child with an active Pickup Restriction.

	Frappe calls validate_key before every read and save with a key.
	"""

	def validate_key(self, *, allow_used=False):
		if self.web_form == DETAILS_FORM and opens_restricted_child(self):
			# Answer as an expired link does, so its holder learns nothing about the restriction.
			self.expires_on = LONG_EXPIRED
		super().validate_key(allow_used=allow_used)
