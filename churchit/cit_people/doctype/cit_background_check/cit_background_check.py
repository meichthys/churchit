# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import add_years, format_date, getdate, nowdate

from churchit.church_scope import refuse_another_churches_parent

RESULT_STATUSES = ("Cleared", "Not Cleared", "Expired")


class CitBackgroundCheck(Document):
	def validate(self):
		refuse_another_churches_parent(
			self,
			"person",
			_("{0} belongs to another church, so only that church can record their background checks."),
		)
		if self.status in RESULT_STATUSES and not self.completed_on:
			frappe.throw(_("Completed On is required when the status is {0}.").format(_(self.status)))
		if self.completed_on and not self.expires_on:
			self.expires_on = self.default_expiry
		if self.status == "Cleared" and self.is_past_expiry:
			self.status = "Expired"

	@property
	def default_expiry(self):
		"""Expiry from the check type's validity, or None for checks that never expire."""
		years = frappe.db.get_value("Cit Background Check Type", self.check_type, "valid_for_years")
		if not years:
			return None
		return add_years(self.completed_on, years)

	@property
	def is_past_expiry(self):
		return bool(self.expires_on) and getdate(self.expires_on) < getdate(nowdate())


def expire_background_checks():
	"""Daily scheduler: mark cleared checks whose expiry date has passed as Expired."""
	# church-scope: scheduled daily job: flips a status, shows nobody anything
	expired = frappe.get_all(
		"Cit Background Check",
		filters={"status": "Cleared", "expires_on": ["<", nowdate()]},
		pluck="name",
	)
	for name in expired:
		frappe.db.set_value("Cit Background Check", name, "status", "Expired")


def get_current_check_types(person: str, on_date) -> set[str]:
	"""The types of *person*'s cleared checks that have not expired by *on_date*.

	A Not Cleared result cancels the cleared checks of its type that were completed on or before its day.
	"""
	# church-scope: answers about the one person being placed, wherever their church is
	checks = frappe.get_all(
		"Cit Background Check",
		filters={"person": person, "status": ("in", ("Cleared", "Not Cleared"))},
		fields=["check_type", "status", "expires_on"],
		# Two results of one day: Not Cleared sorts last, so it wins.
		order_by="completed_on asc, status asc",
	)
	current = set()
	for check in checks:
		if check.status == "Not Cleared":
			current.discard(check.check_type)
		elif not check.expires_on or getdate(check.expires_on) >= getdate(on_date):
			current.add(check.check_type)
	return current


def is_cleared(person: str, on_date, check_types: list[str] | None = None) -> bool:
	"""True when *person* holds a cleared check, current on *on_date*, of each of *check_types*, or of any type when none are given."""
	current = get_current_check_types(person, on_date)
	return set(check_types) <= current if check_types else bool(current)


def get_check_problem(person: str, on_date, check_types: list[str], label: str) -> str | None:
	"""Why *person* lacks the checks that *label* needs on *on_date*, or None when they hold them."""
	if is_cleared(person, on_date, check_types):
		return None
	person_name = frappe.db.get_value("Cit Person", person, "full_name")
	if not check_types:
		return _("{0} needs a current, cleared Background Check, and {1} has none.").format(
			label, person_name
		)
	missing = sorted(set(check_types) - get_current_check_types(person, on_date))
	return _("{0} needs these checks, cleared and current on {1}: {2}. {3} is missing {4}.").format(
		label, format_date(on_date), ", ".join(sorted(check_types)), person_name, ", ".join(missing)
	)
