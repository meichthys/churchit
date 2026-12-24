# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Records that only their own role may see, not even a System Manager on the normal screens: church discipline
and payroll.

Each has permission rows only for its own roles. This module closes the ways around those rows that Frappe
leaves open: the role itself, which Frappe gives to the setup wizard's first user, a mention, which Frappe
emails without a permission check, the mail about a mention or an assignment, which stays in Email Queue, an
Auto Email Report, which runs as the user that its form names, or as Administrator in the scheduler, a report
that reads as the user that it names, a web form, which shows and takes records without a permission check,
the refusal to delete a person, which names the record that is in the way, the copy of what is deleted, and
what users save beside a record, such as a list filter with a name in it.
"""

import frappe
from frappe import _
from frappe.desk.notifications import extract_mentions
from frappe.desk.query_report import get_reference_report
from frappe.desk.reportview import build_match_conditions
from frappe.model.delete_doc import get_linked_docs
from frappe.model.document import Document
from frappe.utils import comma_and, get_fullname

from churchit.annotations import get_subject_condition
from churchit.cit_people.merge import drop_deleted_document

ROLES = ("Church Discipline", "Church Payroll", "Church Payroll Editor")
# The records and their rows.
DOCTYPES = frozenset(
	{
		"Cit Discipline Case",
		"Cit Discipline Step",
		"Cit Pay Run",
		"Cit Pay Slip",
		"Cit Pay Slip Line",
		"Cit Payroll Due Item",
		"Cit Payroll Employer",
		"Cit Payroll Worker",
		"Cit Regular Pay",
		"Cit US Tax Answers",
	}
)
# What Frappe keeps beside a record, and its field with the doctype of that record. A Comment and a File open only
# for who may read their record; the others are open to every System Manager or to every desk user.
SUBJECT_FIELDS = {
	"Comment": "reference_doctype",
	"Dashboard Chart": "document_type",
	"File": "attached_to_doctype",
	"Kanban Board": "reference_doctype",
	"List Filter": "reference_doctype",
	"Number Card": "document_type",
	"Report": "ref_doctype",
	"ToDo": "reference_type",
}
# The field with the name of that record, for what belongs to one record. A leader may read cases, but not the
# one about themselves.
NAME_FIELDS = {"File": "attached_to_name", "ToDo": "reference_name"}


def setup_wizard_complete(args: dict | None) -> None:
	"""Take the confidential roles from the wizard's first user, to whom Frappe gives every role.

	The leaders and the treasurer get them from their role profiles, as any other user does.
	"""
	email = (args or {}).get("email")
	if email and frappe.db.exists("User", email):
		frappe.get_doc("User", email).remove_roles(*ROLES)


def refuse_mentions_of_outsiders(comment: Document, method: str | None = None) -> None:
	"""Comment validate: refuse a comment that @mentions a user who cannot open its confidential record."""
	if comment.reference_doctype not in DOCTYPES or comment.comment_type != "Comment" or not comment.content:
		return
	record = frappe.get_doc(comment.reference_doctype, comment.reference_name)
	outsiders = [
		user
		for user in extract_mentions(comment.content)
		if not frappe.has_permission(record.doctype, "read", record, user=user)
	]
	if outsiders:
		frappe.throw(
			_("Only users who can open this record can be mentioned in its comments. Remove {0}.").format(
				", ".join(frappe.bold(get_fullname(user)) for user in outsiders)
			),
			frappe.PermissionError,
		)


def refuse_mailing_reports(auto_email_report: Document, method: str | None = None) -> None:
	"""Auto Email Report validate: refuse a report about confidential records."""
	doctype = get_reference_report(frappe.get_doc("Report", auto_email_report.report)).ref_doctype
	if doctype in DOCTYPES:
		frappe.throw(
			_("Reports about {0} are confidential, so Churchit does not email them.").format(_(doctype)),
			frappe.PermissionError,
		)


class NeverMailsConfidentialReports:
	"""Auto Email Report extension: refuse again when it runs, because its report can change after it was saved."""

	def get_report_content(self):
		refuse_mailing_reports(self)
		return super().get_report_content()


def has_subject_permission(doc: Document, ptype: str | None = None, user: str | None = None) -> bool:
	"""has_permission hook on what users save beside a record: only for those who may read that record."""
	subject = doc.get(SUBJECT_FIELDS[doc.doctype])
	if subject not in DOCTYPES:
		return True
	name = doc.get(NAME_FIELDS[doc.doctype]) if doc.doctype in NAME_FIELDS else None
	return frappe.has_permission(subject, "read", name, user=user)


def subject_query_conditions(user: str | None = None, doctype: str | None = None) -> str:
	"""permission_query_conditions hook on what Frappe keeps beside a record: leave out what the user may not read."""
	fields = SUBJECT_FIELDS[doctype], NAME_FIELDS.get(doctype)
	conditions = [get_subject_condition(doctype, *fields, subject, user) for subject in sorted(DOCTYPES)]
	return " and ".join(filter(None, conditions))


def reader_query_conditions(user: str | None = None, doctype: str | None = None) -> str:
	"""permission_query_conditions hook on the records: a list that is read as another user, such as the report
	Permitted Documents For User, shows only what the user who asks for it may read too."""
	reader = frappe.session.user
	if reader == user:
		return ""
	if not frappe.has_permission(doctype, "read", user=reader):
		return "1 = 0"
	return build_match_conditions(doctype, user=reader)


def name_only_the_record(notification: Document, method: str | None = None) -> None:
	"""Notification Log before_insert: the mail about a mention or an assignment names the record and no more,
	because every System Manager reads the mails in Email Queue. The user's own bell shows the whole text."""
	if notification.document_type in DOCTYPES:
		notification.subject = f"{_(notification.document_type)} {notification.document_name}"
		notification.email_content = None


def refuse_deleting_a_named_person(person: Document, method: str | None = None) -> None:
	"""Person on_trash: refuse as Frappe does, in the same words for each kind of record that names *person*.

	Frappe names the first record that is in the way, which can be a confidential one. Administrator reads them
	all, and runs the scripts that delete with force.
	"""
	if person.flags.ignore_permissions or frappe.session.user == "Administrator":
		return
	if get_linked_docs(person):
		frappe.throw(
			_("Other records name {0}, so this person can't be deleted.").format(
				frappe.bold(person.full_name)
			),
			frappe.LinkExistsError,
		)


def keep_no_copy(doc: Document, method: str | None = None) -> None:
	"""on_trash of every record: a confidential one, and what Frappe keeps beside it, leaves no copy in Deleted
	Documents, because every System Manager reads and restores those."""
	field = SUBJECT_FIELDS.get(doc.doctype)
	if doc.doctype in DOCTYPES or (field and doc.get(field) in DOCTYPES):
		drop_deleted_document(doc.doctype, doc.name)


def refuse_web_forms(web_form: Document, method: str | None = None) -> None:
	"""Web Form validate: refuse a form that takes confidential records or offers them in a list, because it asks
	for no right to them."""
	named = {web_form.doc_type, *(field.options for field in web_form.web_form_fields)} & DOCTYPES
	if named:
		frappe.throw(
			_("Records of {0} are confidential, so a web form can't show or make them.").format(
				comma_and([_(doctype) for doctype in sorted(named)], add_quotes=False)
			),
			frappe.PermissionError,
		)
