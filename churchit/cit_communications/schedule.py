# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The five-minute scheduler entry: a cheap query says what is due, and only then does the heavy code load."""

import frappe
from frappe.utils import now_datetime


def has_email_to_send() -> bool:
	"""True when a Church Email waits to go out or is mid-delivery, which send_scheduled may have to retry."""
	return bool(frappe.db.exists("Cit Email", {"status": ("in", ("Scheduled", "Sending"))}))


def has_expired_hold() -> bool:
	"""True when a Pending sign-up has a hold that ran out."""
	# "is set" too: a "<" filter alone also matches a sign-up with no hold.
	filters = [
		["status", "=", "Pending"],
		["hold_expires_on", "is", "set"],
		["hold_expires_on", "<", now_datetime()],
	]
	return bool(frappe.db.exists("Cit Event Sign-Up", filters))


def run_due_jobs() -> None:
	"""Scheduler, every five minutes: send due emails and release expired holds, each job on its own.

	Both jobs always run. A failure is raised after they ran so the Scheduled Job Log shows Failed.
	"""
	failures = []

	if has_email_to_send():
		from churchit.cit_communications.doctype.cit_email.cit_email import send_scheduled

		failures.append(run_isolated(send_scheduled))

	if has_expired_hold():
		from churchit.cit_ministries.doctype.cit_event_sign_up.cit_event_sign_up import (
			release_expired_holds,
		)

		failures.append(run_isolated(release_expired_holds))

	failed = [error for error in failures if error]
	if failed:
		raise failed[0]


def run_isolated(job) -> Exception | None:
	"""Run *job*; if it fails, roll back its open work, log the error and return it so the other job still runs."""
	try:
		job()
	except Exception as error:
		frappe.db.rollback()
		frappe.log_error(f"Scheduled job {job.__name__} failed")
		return error
