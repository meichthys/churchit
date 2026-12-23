# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""A record found by a filter, only for someone who may read it.

Where Frappe takes the name of a record it also takes a filter: a dict, or a list such as ["amount", ">", 5000].
It finds the record first and checks the right to it afterwards, if at all, so its answer told whether a record
holds a value, and a private note could be read letter by letter. The Payments app does the same, and much of it is
open to visitors. `get` replaces the method that takes filters on purpose. `refuse_filters_as_names` and
`has_permission` refuse them everywhere else: in a request to the code of these two apps, and in a save, which looks
for the record under the name that it was sent. `read_login_as_text` covers the login, which comes before both.
Remove each once Frappe and Payments check the same.
"""

import json
from collections.abc import Iterator
from typing import Any

import frappe
from frappe import _, client
from frappe.boot import get_additional_filters_from_hooks
from frappe.core.doctype.server_script.server_script_utils import get_server_script_map
from frappe.database.operator_map import OPERATOR_MAP
from frappe.modules.utils import load_doctype_module
from frappe.utils import cstr

from churchit.ai.switch import MCP_PATH

FRAPPE, PAYMENTS = "frappe", "payments"
# What names a record in a request to one of the two apps, and in the records that the request carries.
NAME_FIELDS = ("name", "docname", "parent", "user", "app")
# The same in the pages and methods of the Payments app, always as text.
PAYMENT_FIELDS = (
	"reference_docname",
	"token",
	"order_id",
	"integration_request",
	"payment_gateway",
	"payer_name",
)
# Where a method takes a name or a list of names besides. A search can hand txt on as a name.
METHOD_ARGUMENTS = ("names", "docnames", "contacts", "dn", "fid", "txt", "client_id")
# The addresses of the desk. The browser writes the filters of a list there, and the server reads only the path.
DESK = ("desk", "app")


@frappe.whitelist(methods=["GET", "POST"])
def get(
	doctype: str,
	name: str | int | None = None,
	filters: str | list | dict[str, Any] | None = None,
	parent: str | None = None,
) -> dict:
	"""A record by its name, or the first one that matches filters. Reads only.

	It replaces `frappe.client.get` (override_whitelisted_methods), which `frappe.db.get_doc` and the programs
	that use Frappe's API call.
	"""
	conditions = frappe.parse_json(filters)
	if not name and isinstance(conditions, dict | list) and not frappe.get_meta(doctype).issingle:
		# Frappe's first match is the newest for a dict, and for a list the first in the doctype's own order.
		order_by = "creation desc" if isinstance(conditions, dict) else None
		found = frappe.get_list(
			doctype, filters=conditions, pluck="name", order_by=order_by, limit=1, parent_doctype=parent
		)
		if not found:
			frappe.throw(_("{0} {1} not found").format(_(doctype), conditions), frappe.DoesNotExistError)
		name = found[0]
	return client.get(doctype, name, filters, parent)


def has_permission(doc, **kwargs) -> bool:
	"""False for a record whose name is not one (has_permission of every doctype)."""
	return doc.name is None or isinstance(doc.name, str | int)


def refuse_filters_as_names() -> None:
	"""Refuse a request that gives Frappe or Payments a filter in the place of a name (before_request)."""
	method, arguments = get_call()
	apps = get_reading_apps(method)
	if not apps:
		return

	fields = NAME_FIELDS + PAYMENT_FIELDS if PAYMENTS in apps else NAME_FIELDS
	names = [*get_names(arguments, fields), *(get_names_for_method(arguments) if method else [])]
	is_wrong = any(map(is_filter, names)) or (PAYMENTS in apps and has_a_number_for_a_payment(arguments))
	if is_wrong or hands_on_a_guarded_method(arguments):
		frappe.throw(_("Invalid request arguments"))


def read_login_as_text() -> None:
	"""Read the user name as text, as the login runs before refuse_filters_as_names (before_login)."""
	frappe.form_dict.usr = cstr(frappe.form_dict.usr)


def get_call() -> tuple[str, dict]:
	"""The method that the request calls, "" for a page or a REST address, and its arguments."""
	path, arguments = frappe.request.path, frappe.form_dict
	if arguments.get("cmd"):
		return cstr(arguments.cmd), arguments
	if path.rstrip("/") == MCP_PATH:  # An AI app sends the call inside its message.
		call = get_dict(get_dict(arguments.get("params")).get("arguments"))
		return cstr(call.get("method")), {**call, **get_dict(call.get("args"))}
	address, _separator, method = path.partition("/method/")
	if address in ("/api", "/api/v1"):
		return method.partition("/")[0], arguments  # Frappe leaves out what follows, too.
	if address == "/api/v2":
		# A method of a doctype's own module can stand here by its short name, after the doctype.
		doctype, _separator, method = method.rstrip("/").rpartition("/")
		return f"{load_doctype_module(doctype).__name__}.{method}" if doctype else method, arguments
	if path.startswith("/api/") and arguments.get("data") is None and not frappe.request.is_json:
		# /api/resource reads such a body itself.
		arguments = {**arguments, "data": frappe.request.get_data(as_text=True)}
	return "", arguments


def get_reading_apps(method: str) -> set[str]:
	"""Which of the two apps reads the arguments of *method*, or of a page or a REST address. None of them when
	another app or a server script does."""
	if not method:
		root = frappe.request.path.split("/")[1]
		if root in DESK:
			return set()
		return {FRAPPE} if root == "api" else {FRAPPE, PAYMENTS}
	if method in get_server_script_map().get("_api", {}):
		return set()
	if method.partition(".")[0] not in frappe.get_installed_apps():
		return {FRAPPE}  # One of Frappe's short names, such as run_doc_method.
	try:
		function = frappe.get_attr(frappe.override_whitelisted_method(method))
	except (AttributeError, ImportError, ValueError):
		return {FRAPPE}  # Frappe refuses a wrong name itself.
	return {function.__module__.partition(".")[0]} & {FRAPPE, PAYMENTS}


def get_names(arguments: dict, fields: tuple[str, ...]) -> Iterator:
	"""What stands in these *fields* of *arguments* and of the records inside them."""
	values = [read_json(value) for key, value in arguments.items() if "filter" not in key]
	for value in [arguments, *values]:
		for record in value if isinstance(value, list) else [value]:
			yield from (read_json(get_dict(record).get(field)) for field in fields)


def get_names_for_method(arguments: dict) -> Iterator:
	"""What stands in the other arguments in which a method takes names."""
	yield from (read_json(arguments.get(key)) for key in METHOD_ARGUMENTS)
	# add_tags and delete_items take names where other methods take records or rows.
	yield read_json(arguments.get("docs")) if "tags" in arguments else None
	yield read_json(arguments.get("items")) if "doctype" in arguments else None


def is_filter(value) -> bool:
	"""Whether Frappe searches with *value* instead of taking it for a name or a list of names."""
	if not isinstance(value, list):
		return isinstance(value, dict)
	values = [item for item in value if item is not None]  # frappe.db leaves None out too.
	if len(values) in (3, 4) and isinstance(values[1], str):
		operator = values[1].lower()
		if operator in OPERATOR_MAP or operator in get_additional_filters_from_hooks():
			return True
	return any(isinstance(item, dict | list) for item in values)


def has_a_number_for_a_payment(arguments: dict) -> bool:
	"""MariaDB finds the secret name "7ab3" by the number 7, and by 0 each name that starts with a letter."""
	return not all(isinstance(arguments.get(field), str | None) for field in PAYMENT_FIELDS)


def hands_on_a_guarded_method(arguments: dict) -> bool:
	"""Whether a tree or a mapper is to call a method for which get_names can't see the names."""
	method = arguments.get("tree_method")
	if not method and arguments.keys() & {"source_name", "source_names"}:
		method = arguments.get("method")
	return isinstance(method, str) and not method.endswith(".get_children") and bool(get_reading_apps(method))


def read_json(value):
	"""*value*, read when it is the text of a list or a dict."""
	if isinstance(value, str) and value.lstrip().startswith(("[", "{")):
		try:
			return json.loads(value)
		except ValueError:
			return value  # A name can start with a bracket.
	return value


def get_dict(value) -> dict:
	return value if isinstance(value, dict) else {}
