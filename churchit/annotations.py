# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""A comment, a file, a message or a tag is listed only for someone who may read the record it is on.

Frappe refuses to open one whose record the user may not read, but lists it to everyone who may read that kind
of record at all. Staff found the texts that another church sent, the comments on its care requests and the
names of the files on a pastor's private notes. A portal member reads their own Person, so they found the names
and the tags of everyone.
"""

import frappe
from frappe.desk.reportview import build_match_conditions
from frappe.model.document import Document
from frappe.permissions import is_system_user

# The fields with the doctype and the name of the record that it is on.
SUBJECT_FIELDS = {
	"Comment": ("reference_doctype", "reference_name"),
	"Communication": ("reference_doctype", "reference_name"),
	"File": ("attached_to_doctype", "attached_to_name"),
	"Tag Link": ("document_type", "document_name"),
}


def annotation_query_conditions(user: str | None = None, doctype: str | None = None) -> str:
	"""permission_query_conditions hook: leave out what is on a record that the user may not read."""
	type_field, name_field = SUBJECT_FIELDS[doctype]
	named = frappe.get_all(doctype, group_by=type_field, order_by=type_field, pluck=type_field)
	# A comment on a comment would ask for this same condition again. Only what is on a message, such as the file
	# of an email, can ask for the condition of a message, which itself asks for none of these.
	loops = {*SUBJECT_FIELDS} - ({"Communication"} if doctype != "Communication" else set())
	named = {*filter(None, named)} - loops
	subjects = frappe.get_all(
		"DocType", filters={"name": ("in", named)}, fields=["name", "issingle", "is_virtual"]
	)
	conditions = []
	for subject in subjects:
		has_table = not (subject.issingle or subject.is_virtual)
		conditions.append(
			get_subject_condition(doctype, type_field, name_field if has_table else None, subject.name, user)
		)
	if (user or frappe.session.user) != "Administrator":
		# An app that was removed took its records along, but not what was on them.
		removed = named - {subject.name for subject in subjects}
		conditions += [get_other_subjects(doctype, type_field, subject) for subject in sorted(removed)]
	return " and ".join(filter(None, conditions))


def file_query_conditions(user: str | None = None, doctype: str | None = None) -> str:
	"""The same for a private file. Everybody can open a public one, and the website's pictures are public."""
	readable = annotation_query_conditions(user, doctype)
	return readable and f"(`tabFile`.`is_private` = 0 or ({readable}))"


def tag_query_conditions(user: str | None = None, doctype: str | None = None) -> str:
	"""The same for a tag. A member lists none: the tags are the office's own notes."""
	return annotation_query_conditions(user, doctype) if is_system_user(user) else "1 = 0"


def has_tag_permission(doc: Document, ptype: str | None = None, user: str | None = None) -> bool:
	"""has_permission hook for Tag Link, the only one of these for which Frappe has none."""
	return is_system_user(user) and frappe.has_permission(
		doc.document_type, "read", doc.document_name, user=user
	)


@frappe.whitelist(methods=["GET", "POST"])
def get_tagged_docs(doctype: str, tag: str) -> list:
	"""The names of the *doctype* records tagged *tag* that the user may read, one row each. Reads only.

	It replaces Frappe's own (override_whitelisted_methods), which asks only for a right to the doctype.
	"""
	return frappe.get_list(doctype, filters={"_user_tags": ("like", tag)}, as_list=True, limit=0)


def get_subject_condition(
	doctype: str, type_field: str, name_field: str | None, subject: str, user: str | None
) -> str:
	"""A condition that leaves out the rows of *doctype* about a record of *subject* that *user* may not read.

	*type_field* holds the doctype of the record that a row is about and *name_field*, if any, its name.
	"""
	is_about_another = get_other_subjects(doctype, type_field, subject)
	if not frappe.has_permission(subject, "read", user=user):
		return is_about_another
	readable = name_field and build_match_conditions(subject, user=user)
	if not readable:
		return ""
	names = f"select `name` from `tab{subject}` where {readable}"
	return f"({is_about_another} or `tab{doctype}`.`{name_field}` in ({names}))"


def get_other_subjects(doctype: str, type_field: str, subject: str) -> str:
	"""A condition that leaves out the rows of *doctype* about any record of *subject*."""
	return f"ifnull(`tab{doctype}`.`{type_field}`, '') != {frappe.db.escape(subject)}"
