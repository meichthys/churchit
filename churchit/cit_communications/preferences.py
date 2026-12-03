# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""A signed-in member's own choices of how the church may contact them: the Communication Preferences page."""

import frappe
from frappe import _
from frappe.utils import sbool

from churchit.church_scope import session_church, session_person
from churchit.cit_communications.consent import allowed_for_purposes
from churchit.cit_communications.doctype.cit_communication_consent.cit_communication_consent import (
	EMAIL,
	GIVEN,
	MEMBER_PORTAL,
	PUSH,
	SMS,
	WITHDRAWN,
	record,
)
from churchit.cit_communications.doctype.cit_communication_purpose.cit_communication_purpose import (
	CHURCH_NEWS,
)
from churchit.cit_communications.newsletter import (
	email_church,
	is_subscribed,
	lift_global_unsubscribe,
	set_subscribed,
)
from churchit.cit_communications.push import SUBSCRIPTION, is_push_on
from churchit.cit_communications.sending import can_send_texts, can_text_another_number
from churchit.contacts import get_primary_email, get_text_numbers


def get_member_preferences() -> dict:
	"""What the signed-in member's page shows: their contact details and each purpose's switches."""
	church_name = frappe.db.get_value("Cit Church", email_church(session_church()), "church_name")
	person = session_person()
	if not person:
		return {"person": None, "church_name": church_name}

	email = get_primary_email("Cit Person", person)
	phone = get_text_number(person)
	channels = get_channels(email, phone)
	purposes = frappe.get_all(
		"Cit Communication Purpose", fields=["purpose", "description"], order_by="creation asc"
	)
	names = [row.purpose for row in purposes]
	by_channel = {channel: allowed_for_purposes(person, channel, names) for channel in channels}
	for row in purposes:
		row.allowed = {channel: by_channel[channel][row.purpose] for channel in channels}
	return {
		"person": person,
		"church_name": church_name,
		"email": email,
		"phone": phone,
		"channels": channels,
		"purposes": purposes,
		"is_globally_unsubscribed": bool(email) and is_globally_unsubscribed(email),
		"has_stopped_church_emails": has_stopped_church_emails(email),
	}


def get_text_number(person: str) -> str | None:
	"""Where *person* gets texts from the session's church, or None."""
	return get_text_numbers("Cit Person", [person], can_text_another_number(session_church())).get(person)


def get_channels(email: str | None, phone: str | None) -> list[str]:
	"""The channels the signed-in member can choose.

	Email with an address, texts with a phone once the site sends texts, and push notifications
	once push is on and a browser of theirs is subscribed.
	"""
	channels = [EMAIL] if email else []
	if phone and can_send_texts():
		channels.append(SMS)
	if is_push_on() and frappe.db.exists(SUBSCRIPTION, {"user": frappe.session.user}):
		channels.append(PUSH)
	return channels


def is_globally_unsubscribed(email: str) -> bool:
	"""True when *email* stopped every email the site sends."""
	return bool(frappe.db.exists("Email Unsubscribe", {"email": email, "global_unsubscribe": 1}))


def has_stopped_church_emails(email: str | None) -> bool:
	"""True when *email* stopped all of the session's church's emails, which only Church News starts again."""
	return bool(email) and not is_subscribed(email, email_church(session_church()))


@frappe.whitelist(methods=["POST"])
def set_preference(channel: str, purpose: str, allow: bool) -> dict:
	"""Record the signed-in member's yes or no to *channel* for *purpose*. Changes data.

	It acts only on the session's own Person, so no caller can change another person's choices.
	"""
	person = session_person()
	if not person:
		frappe.throw(
			_("Your account is not linked to a member record. Please contact the church office."),
			frappe.PermissionError,
		)
	email = get_primary_email("Cit Person", person)
	if channel not in get_channels(email, get_text_number(person)):
		frappe.throw(_("You cannot choose {0} here.").format(channel))
	if not frappe.db.exists("Cit Communication Purpose", purpose):
		frappe.throw(_("{0} is not a Communication Purpose.").format(purpose), frappe.DoesNotExistError)

	allow = sbool(allow)
	if channel == EMAIL:
		update_email_unsubscribes(email, email_church(session_church()), purpose, allow)
	record([person], channel, GIVEN if allow else WITHDRAWN, purpose, MEMBER_PORTAL)
	return {
		"message": get_saved_message(channel, purpose, allow),
		"is_globally_unsubscribed": bool(email) and is_globally_unsubscribed(email),
		"has_stopped_church_emails": has_stopped_church_emails(email),
	}


def update_email_unsubscribes(email: str, church: str, purpose: str, allow: bool):
	"""Keep Frappe's Email Unsubscribe records in step with a member's email choice.

	A switch never stops the church's other emails: only the consent for its purpose changes.
	A yes lifts a stop on every email, because the member asked for this one, and a yes to
	Church News also lifts an older unsubscribe from all of the church's emails.
	"""
	if allow:
		if purpose == CHURCH_NEWS:
			set_subscribed(email, church, True)
		lift_global_unsubscribe(email)


def get_saved_message(channel: str, purpose: str, allow: bool) -> str:
	"""The alert the page shows once a switch is saved."""
	if channel == EMAIL:
		message = _("You will get {0} by email.") if allow else _("You will not get {0} by email.")
	elif channel == PUSH:
		message = (
			_("You will get {0} as a notification.")
			if allow
			else _("You will not get {0} as a notification.")
		)
	else:
		message = _("You will get {0} by text.") if allow else _("You will not get {0} by text.")
	return message.format(_(purpose))
