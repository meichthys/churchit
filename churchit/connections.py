# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""What is connected to a record, on a form's Connections and in its Links window, limited to the records
the reader may see."""

import frappe
from frappe.desk import notifications
from frappe.desk.form import linked_with


@frappe.whitelist(methods=["GET"])
@frappe.read_only()
def get_open_count(doctype: str, name: str | int, items: str | list[str] | None = None) -> dict:
	"""The counts on a form's Connections, of only the connected records the caller may read. Reads only.

	It replaces Frappe's `get_open_count` (override_whitelisted_methods), which the form asks with GET.
	Frappe counts with `get_all` and skips no doctype, so anyone who could open a person learned how many
	counseling cases, care requests or gifts point at them, in every church.
	"""
	links = frappe.get_meta(doctype).get_dashboard_data()
	if items is None:
		items = [item for group in links.transactions for item in group.get("items")]
	readable = [item for item in frappe.parse_json(items) if frappe.has_permission(item, "read")]
	plain = [item for item in readable if is_plain_external(item, links)]

	counts = notifications.get_open_count(doctype, name, [item for item in readable if item not in plain])
	if not counts["count"]:
		return counts

	for found in counts["count"]["external_links_found"]:
		# A count over several child tables already came from get_list, with the names it found.
		if found["count"] and found["count"] != "?" and "names" not in found:
			found["count"] = count_readable(found["doctype"], name, links)

	for item in plain:
		for fieldname in notifications.get_external_link_fieldnames(item, links):
			counts["count"]["external_links_found"].append(count_external(item, name, links, fieldname))
	return counts


@frappe.whitelist(methods=["GET", "POST"])
def get_linked_records(doctype: str, docname: str) -> dict:
	"""The records that link to a record, only those that the caller may read. Reads only.

	It replaces Frappe's `linked_with.get` (override_whitelisted_methods), which the Links window of a form posts.
	Frappe also says how many records it left out, so anyone who could open a person learned that a discipline
	case or a counseling case names them.
	"""
	linked = linked_with.get(doctype, docname)
	return {name: {**found, "hidden_count": 0} for name, found in linked.items() if found["docs"]}


def is_plain_external(link_doctype: str, links: dict) -> bool:
	"""Whether Frappe counts the doctype only by one link field of its own, so we count it once ourselves."""
	if links.get("internal_links", {}).get(link_doctype) or links.get("internal_and_external_links", {}).get(
		link_doctype
	):
		return False

	return all(
		len(notifications.get_child_doctypes_with_field(link_doctype, fieldname)) <= 1
		for fieldname in notifications.get_external_link_fieldnames(link_doctype, links)
	)


def count_external(link_doctype: str, name: str | int, links: dict, fieldname: str) -> dict:
	"""The entry Frappe's `get_external_links` returns, with the readable count and one query less."""
	found = {
		"doctype": link_doctype,
		"fieldname": fieldname,
		"count": count_readable(link_doctype, name, links, fieldname),
		"open_count": 0,
	}
	open_filters = notifications.get_filters_for(link_doctype)
	if found["count"] and open_filters:
		filters = notifications.get_dynamic_link_filters(link_doctype, links, fieldname) or {}
		found["open_count"] = notifications.get_doc_count(
			link_doctype, {**filters, fieldname: name, **open_filters}
		)
	return found


def count_readable(
	link_doctype: str, name: str | int, links: dict, fieldname: str | None = None
) -> int | str:
	"""Records of *link_doctype* pointing at *name* that the caller may read, up to Frappe's 100."""
	fieldname = fieldname or notifications.get_external_link_fieldname(link_doctype, links)
	filters = notifications.get_dynamic_link_filters(link_doctype, links, fieldname) or {}
	filters[fieldname] = name
	try:
		return len(
			frappe.get_list(
				link_doctype, filters=filters, limit=100, distinct=True, order_by=None, pluck="name"
			)
		)
	except Exception as e:
		if frappe.db.is_statement_timeout(e):
			return "?"
		raise
