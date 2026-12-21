# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import getdate

from churchit.church_scope import has_church_access, refuse_another_churches_parent
from churchit.cit_people.doctype.cit_inactive_reason.cit_inactive_reason import REMOVED
from churchit.cit_people.membership import CONTACT, INACTIVE
from churchit.cit_people.merge import drop_deleted_document

ROLE = "Church Discipline"
REMOVED_FROM_MEMBERSHIP = "Removed from Membership"


class CitDisciplineCase(Document):
	"""A confidential church discipline case about one person. Only the Church Discipline role opens it."""

	def validate(self):
		refuse_another_churches_parent(
			self,
			"person",
			_("{0} belongs to another church, so only that church can open a discipline case for them."),
		)
		self.refuse_an_end_before_the_start()
		self.set_stage()

	def on_update(self):
		if self.status == REMOVED_FROM_MEMBERSHIP and self.has_value_changed("status"):
			self.remove_person_from_membership()

	def on_trash(self):
		# A System Manager reads and restores Deleted Documents, so a deleted case leaves no copy there.
		drop_deleted_document(self.doctype, self.name)

	def refuse_an_end_before_the_start(self):
		dates_changed = self.has_value_changed("start_date") or self.has_value_changed("end_date")
		if dates_changed and self.end_date and getdate(self.end_date) < getdate(self.start_date):
			frappe.throw(_("The End Date cannot be before the Start Date."))

	def set_stage(self):
		"""The stage of the latest step by date; of two on one day, the lower row."""
		latest = max(self.steps, key=lambda step: (getdate(step.step_date), step.idx), default=None)
		self.stage = latest.stage if latest else None

	def remove_person_from_membership(self):
		"""Make the person an inactive Contact, as a confirmed Member Transfer out does.

		The leaders may not change people, so the Person save skips its rights. It still refuses a
		person who has moved to a church the leader cannot see since the case was opened.
		"""
		person = frappe.get_doc("Cit Person", self.person)
		if not has_church_access(frappe.session.user, person.church):
			frappe.throw(
				_(
					"{0} now belongs to another church, so only that church can remove them from membership."
				).format(person.full_name),
				frappe.PermissionError,
			)
		person.membership = CONTACT
		person.membership_status = INACTIVE
		person.inactive_reason = REMOVED
		person.save(ignore_permissions=True)


def setup_wizard_complete(args: dict | None) -> None:
	"""Take the Church Discipline role from the wizard's first user, to whom Frappe gives every role.

	The leaders get it from the Church Discipline role profile, as any other user does.
	"""
	email = (args or {}).get("email")
	if email and frappe.db.exists("User", email):
		frappe.get_doc("User", email).remove_roles(ROLE)
