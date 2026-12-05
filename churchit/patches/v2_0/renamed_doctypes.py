# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Move what frappe.rename_doc leaves under a renamed doctype's old name.

rename_doc moves the table, the links and the customizations of a DocType, but Frappe keys some data by
the doctype name in tables that no Link field points at: user list settings, global search, passwords,
deleted documents, and the child rows of a Single, whose parent is the Single's own name. Each function
takes one (old, new) pair, finds nothing to move the second time, and so can run again after a crash.
Plain SQL is used only for Frappe's tables without a doctype (__UserSettings, __Auth, __global_search).
"""

import json

import frappe
from frappe.model import table_fields

from churchit.patches.v2_0.rename_map import DOCTYPES, FIELDS
from churchit.patches.v2_0.saved_views import get_name_fields

DELETED_DOCUMENTS_PAGE = 500


def finish_renamed_doctype(old: str, new: str):
	"""Move each thing keyed by *old* to *new*, once the DocType *new* exists."""
	is_single = frappe.db.get_value("DocType", new, "issingle")
	move_list_settings(old, new)
	rename_customizations(old, new)
	if is_single:
		reparent_single_rows(old, new)
	move_passwords(old, new, is_single)
	move_search_rows(old, new)


def move_list_settings(old: str, new: str):
	"""Each user's list settings and the List View Settings, which Frappe keys by the doctype name."""
	names = {"old": old, "new": new}
	# A user who opened the new list already has settings there, which are newer.
	frappe.db.sql(
		"""delete from `__UserSettings` where doctype=%(old)s and `user` in
		(select `user` from (select `user` from `__UserSettings` where doctype=%(new)s) as moved)""",
		names,
	)
	frappe.db.sql("update `__UserSettings` set doctype=%(new)s where doctype=%(old)s", names)
	if frappe.db.exists("List View Settings", old) and not frappe.db.exists("List View Settings", new):
		frappe.rename_doc("List View Settings", old, new, force=True, show_alert=False, rebuild_search=False)


def rename_customizations(old: str, new: str):
	"""Give custom fields and property setters names that start with the new doctype, as Frappe names them.

	rename_doc points them at the new doctype but keeps names such as "Person-church-hidden".
	"""
	for doctype, field in (("Custom Field", "dt"), ("Property Setter", "doc_type")):
		for name in frappe.get_all(doctype, filters={field: new, "name": ("like", f"{old}-%")}, pluck="name"):
			new_name = new + name[len(old) :]
			if not frappe.db.exists(doctype, new_name):
				frappe.rename_doc(doctype, name, new_name, force=True, show_alert=False, rebuild_search=False)


def reparent_single_rows(old: str, new: str):
	"""Point the child rows of a renamed Single at its new name, so the Single does not read as empty.

	A Single's rows carry its own name as their parent. rename_doc changes their parenttype only.
	"""
	for child in get_table_doctypes(new):
		if not frappe.db.table_exists(child):
			continue
		table = frappe.qb.DocType(child)
		frappe.qb.update(table).set(table.parent, new).where(
			(table.parent == old) & (table.parenttype == new)
		).run()


def get_table_doctypes(doctype: str) -> set[str]:
	"""The child doctypes of *doctype*'s tables, its custom ones included."""
	fieldtypes = ("in", list(table_fields))
	options = frappe.get_all(
		"DocField", filters={"parent": doctype, "fieldtype": fieldtypes}, pluck="options"
	)
	options += frappe.get_all(
		"Custom Field", filters={"dt": doctype, "fieldtype": fieldtypes}, pluck="options"
	)
	return {option for option in options if option}


def move_passwords(old: str, new: str, is_single: bool):
	"""The encrypted passwords of the doctype's records. rename_doc moves only the DocType's own.

	A Single keeps its passwords under its own name as the record name, so that moves too.
	"""
	names = {"old": old, "new": new}
	if is_single:
		frappe.db.sql(
			"""delete from `__Auth` where doctype=%(old)s and name=%(old)s and fieldname in (
				select fieldname from (
					select fieldname from `__Auth` where doctype=%(new)s and name=%(new)s
				) as moved
			)""",
			names,
		)
		frappe.db.sql(
			"update `__Auth` set doctype=%(new)s, name=%(new)s where doctype=%(old)s and name=%(old)s", names
		)
		return
	frappe.db.sql(
		"""delete from `__Auth` where doctype=%(old)s and (name, fieldname) in (
			select name, fieldname from (select name, fieldname from `__Auth` where doctype=%(new)s) as moved
		)""",
		names,
	)
	frappe.db.sql("update `__Auth` set doctype=%(new)s where doctype=%(old)s", names)


def move_search_rows(old: str, new: str):
	"""The doctype's global search rows. rename_doc rebuilds the search of the DocType doctype instead."""
	names = {"old": old, "new": new}
	frappe.db.sql(
		"""delete from `__global_search` where doctype=%(old)s and name in (
			select name from (select name from `__global_search` where doctype=%(new)s) as moved
		)""",
		names,
	)
	frappe.db.sql("update `__global_search` set doctype=%(new)s where doctype=%(old)s", names)
	# The row that finds the DocType itself, when DocType search is on.
	frappe.db.sql(
		"""delete from `__global_search` where doctype='DocType' and name=%(old)s and exists (
			select 1 from (
				select name from `__global_search` where doctype='DocType' and name=%(new)s
			) as moved
		)""",
		names,
	)
	frappe.db.sql(
		"update `__global_search` set name=%(new)s, title=%(new)s where doctype='DocType' and name=%(old)s",
		names,
	)


def rename_deleted_documents():
	"""Let a deleted record of a renamed doctype be restored: its copy must name the new doctypes.

	The copies are read a page at a time in name order, because each holds a whole record.
	"""
	name_fields = get_name_fields()
	last_name = ""
	while rows := frappe.get_all(
		"Deleted Document",
		filters={"deleted_doctype": ("in", list(DOCTYPES)), "name": (">", last_name)},
		fields=["name", "deleted_doctype", "data"],
		order_by="name asc",
		limit=DELETED_DOCUMENTS_PAGE,
		as_list=True,
	):
		for name, doctype, data in rows:
			rename_deleted_document(name, doctype, data, name_fields)
		last_name = rows[-1][0]


def rename_deleted_document(name: str, doctype: str, data: str, name_fields):
	try:
		copy = rename_in_copy(json.loads(data), name_fields)
	except (TypeError, ValueError):
		copy = None
	values = {"deleted_doctype": DOCTYPES[doctype]}
	if copy is not None:
		values["data"] = json.dumps(copy)
	frappe.db.set_value("Deleted Document", name, values, update_modified=False)


def rename_in_copy(value, name_fields: dict[tuple[str, str], dict[str, str]]):
	"""A saved copy of a record with the new names: its doctype and its rows', renamed fields, and the
	values of fields that hold doctype or module names (a restore checks those links)."""
	if isinstance(value, list):
		return [rename_in_copy(item, name_fields) for item in value]
	if not isinstance(value, dict):
		return value
	doctype = DOCTYPES.get(value.get("doctype"), value.get("doctype"))
	fields = FIELDS.get(doctype, {})
	renamed = {}
	for key, item in value.items():
		names = DOCTYPES if key in ("doctype", "parenttype") else name_fields.get((doctype, key))
		if names and isinstance(item, str):
			item = names.get(item, item)
		renamed[fields.get(key, key)] = rename_in_copy(item, name_fields)
	return renamed
