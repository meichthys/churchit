# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""A member's sign-ups: the events they sign up for without /register, and what a sign-up shows them."""

import frappe
from frappe import _
from frappe.utils import flt, fmt_money, getdate

from churchit.cit_finances.doctype.cit_giving_settings.cit_giving_settings import get_currency
from churchit.cit_ministries.doctype.cit_event_sign_up.cit_event_sign_up import (
	CANCELLED,
	WAITLISTED,
	is_in_sign_up_window,
)


def get_simple_sign_up_events(events: list) -> set[str]:
	"""The names of *events* a member signs up for without /register: in the window, not over, no question set, no selections.

	Each event needs its name, question_set, start_date and the window fields.
	"""
	# church-scope: the selections of the events given
	with_selections = frappe.get_all(
		"Cit Event Sign-Up Selection",
		filters={"parenttype": "Cit Event", "parent": ("in", [event.name for event in events])},
		pluck="parent",
	)
	return {
		event.name
		for event in events
		if is_in_sign_up_window(event)
		and not is_over(event)
		and not event.question_set
		and event.name not in with_selections
	}


def get_signed_up_events(person: str | None) -> set[str]:
	"""The events *person* already has a live sign-up for: any status but Cancelled."""
	if not person:
		return set()
	# church-scope: the reader's own sign-ups
	return set(
		frappe.get_all(
			"Cit Event Sign-Up", filters={"person": person, "status": ("!=", CANCELLED)}, pluck="event"
		)
	)


def get_sign_up_summary(name: str) -> dict:
	"""What the page of sign-up *name* shows: its status, people and money, and if the reader may cancel."""
	doc = frappe.get_doc("Cit Event Sign-Up", name)
	doc.check_permission("read")
	currency = get_currency()  # the currency `pay` charges
	# A cancelled or waitlisted sign-up owes nothing now (`get_payment_link`), so only a payment made shows.
	is_live = doc.status != CANCELLED
	owes = doc.status not in (CANCELLED, WAITLISTED) and flt(doc.amount_due) > 0
	return {
		"status": _(doc.status),
		"attendees": [{"name": row.attendee_name, "selection": row.selection or ""} for row in doc.attendees],
		"amount_due": fmt_money(doc.amount_due, currency=currency) if owes else "",
		"amount_paid": fmt_money(doc.amount_paid, currency=currency) if flt(doc.amount_paid) else "",
		"payment_status": _(doc.payment_status) if owes or flt(doc.amount_paid) else "",
		"can_cancel": is_live and frappe.has_permission("Cit Event Sign-Up", "write", doc=doc),
	}


def is_over(event) -> bool:
	"""True when an event with no Sign-Ups Close On started before today."""
	return not event.sign_ups_close_on and bool(event.start_date) and getdate(event.start_date) < getdate()
