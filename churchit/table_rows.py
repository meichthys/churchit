# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""A row of a table changes only with the record it belongs to, and stays in that record.

Frappe lets a user who may write a record also save one row of its tables alone, through
`/api/resource/<table doctype>/<row>` or `frappe.client.save`. The record's own checks then see no change, so a
member could put another family's child on their own roster, or give themselves a position that opens records.
It also finds a row by its name alone, so a record saved with the name of another record's row takes that row
away from there.
"""

import frappe
from frappe import _
from frappe.model.document import Document


def refuse_changing_a_row_alone(doc: Document, method: str | None = None) -> None:
	"""doc_events hook: refuse to save, cancel or delete one row of a Churchit record by itself.

	A save of the record runs no document events for its rows, so this never stops one. A save with
	ignore_permissions is the app's own, except in a web form, whose maker picks the fields.
	"""
	is_own_save = doc.flags.ignore_permissions and not frappe.flags.in_web_form
	if not doc.meta.istable or is_own_save:
		return
	# A user could send the row of one record as a row of another.
	stored = frappe.db.get_value(doc.doctype, doc.name, "parenttype")
	for record in (doc.get("parenttype"), stored):
		if is_churchit_doctype(record):
			frappe.throw(
				_("Save the whole {0}, not one row of it.").format(_(record)), frappe.PermissionError
			)


def refuse_rows_of_other_records(doc: Document, method: str | None = None) -> None:
	"""doc_events hook: refuse a record that comes with the name of another record's row, if either is Churchit's."""
	before = doc.get_doc_before_save()
	if not before:
		return
	own = {(row.doctype, row.name) for row in before.get_all_children()}
	for row in doc.get_all_children():
		if row.is_new() or (row.doctype, row.name) in own:
			continue
		stored = frappe.db.get_value(row.doctype, row.name, "parenttype")
		if stored and (is_churchit_doctype(stored) or is_churchit_doctype(doc.doctype)):
			frappe.throw(
				_("A row of this {0} belongs to another record.").format(_(doc.doctype)),
				frappe.PermissionError,
			)


def is_churchit_doctype(name: str | None) -> bool:
	"""False also for a parent that is no doctype, which the rows of a user's default values have."""
	module = name and frappe.db.get_value("DocType", name, "module")
	return bool(module) and frappe.db.get_value("Module Def", module, "app_name") == "churchit"
