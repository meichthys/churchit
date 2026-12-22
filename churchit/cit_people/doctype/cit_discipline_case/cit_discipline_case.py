# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

import frappe
from frappe import _
from frappe.desk.notifications import extract_mentions
from frappe.model.document import Document
from frappe.utils import get_fullname, getdate, today

from churchit.church_scope import has_church_access, refuse_another_churches_parent
from churchit.cit_people.doctype.cit_inactive_reason.cit_inactive_reason import REMOVED
from churchit.cit_people.membership import CONTACT, INACTIVE
from churchit.cit_people.merge import drop_deleted_document
from churchit.cit_people.position_profiles import get_open_profile_positions, has_ended

DOCTYPE = "Cit Discipline Case"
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
		"""Make the person an inactive Contact, as a confirmed Member Transfer out does, and end their positions
		that give a role profile, so a removed leader opens no more cases.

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
		profiles = get_open_profile_positions(person)
		for row in person.positions:
			if row.position in profiles and not has_ended(row):
				row.end_date = today()
		person.save(ignore_permissions=True)


def get_own_people(user: str) -> list[str]:
	"""The People whose login is *user*."""
	# church-scope: only the reader's own records, found by their login, to leave out of their cases
	return frappe.get_all("Cit Person", filters={"user": user}, pluck="name")


def has_case_permission(doc, ptype=None, user=None) -> bool:
	"""has_permission hook: no leader opens a case about themselves.

	Frappe reads any falsy return as a refusal, so every other case gives True.
	"""
	return not doc.person or doc.person not in get_own_people(user or frappe.session.user)


def case_query_conditions(user=None, doctype=None) -> str:
	"""permission_query_conditions hook: no leader lists a case about themselves."""
	people = get_own_people(user or frappe.session.user)
	if not people:
		return ""
	return (
		f"`tabCit Discipline Case`.`person` not in ({', '.join(frappe.db.escape(name) for name in people)})"
	)


def refuse_mentions_of_outsiders(comment: Document, method: str | None = None) -> None:
	"""Comment validate: refuse a comment on a case that @mentions a user who cannot open the case.

	Frappe emails a mention with no permission check.
	"""
	if comment.reference_doctype != DOCTYPE or comment.comment_type != "Comment" or not comment.content:
		return
	case = frappe.get_doc(DOCTYPE, comment.reference_name)
	outsiders = [
		user
		for user in extract_mentions(comment.content)
		if not frappe.has_permission(DOCTYPE, "read", case, user=user)
	]
	if outsiders:
		frappe.throw(
			_("Only users who can open this case can be mentioned in its comments. Remove {0}.").format(
				", ".join(frappe.bold(get_fullname(user)) for user in outsiders)
			),
			frappe.PermissionError,
		)


def setup_wizard_complete(args: dict | None) -> None:
	"""Take the Church Discipline role from the wizard's first user, to whom Frappe gives every role.

	The leaders get it from the Church Discipline role profile, as any other user does.
	"""
	email = (args or {}).get("email")
	if email and frappe.db.exists("User", email):
		frappe.get_doc("User", email).remove_roles(ROLE)
