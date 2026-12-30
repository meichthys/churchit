# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Every doctype that hooks.py names exists, and every method it replaces is replaced under each of its names.

Frappe looks a hook up by the doctype at hand, so a hook keyed on a name that no doctype has never
runs and raises no error: a permission hook stops applying, a document event stops firing, a desk
script stops loading and a fixture stops exporting. It looks a replaced method up by the name that the caller
gave, and each module that imports the method gives it another one.
"""

import ast
from collections.abc import Iterator
from pathlib import Path

import frappe
from frappe.tests.utils import FrappeTestCase

from churchit import hooks

# Frappe's hooks that map a doctype to what runs for it.
DOCTYPE_KEYED_HOOKS = (
	"additional_timeline_content",
	"data_import_providers",
	"default_log_clearing_doctypes",
	"doc_events",
	"doctype_calendar_js",
	"doctype_js",
	"doctype_list_js",
	"doctype_tree_js",
	"extend_doctype_class",
	"has_permission",
	"has_website_permission",
	"override_doctype_class",
	"override_doctype_dashboards",
	"permission_query_conditions",
	"standard_queries",
	"webform_include_css",
	"webform_include_js",
)

# Frappe's hooks that list doctypes.
DOCTYPE_LIST_HOOKS = (
	"auto_cancel_exempted_doctypes",
	"calendars",
	"ignore_links_on_delete",
	"importable_doctypes",
	"treeviews",
	"website_generators",
)

FLOW = "Flow, Frappe's AI agents, is missing from an older Frappe, where these hooks never run"

# Doctypes that a site can lack, and why.
OPTIONAL_DOCTYPES = {
	"Payment Gateway": "the payments app is optional; online payments need it",
	"Flow Agent": FLOW,
	"Flow Knowledge Source": FLOW,
	"Flow Model": FLOW,
	"Flow Session": FLOW,
	"Flow Trigger": FLOW,
}


def get_fixture_doctypes() -> set[str]:
	"""The doctype of each fixture, and the doctypes whose fields and property setters its filters pick."""
	doctypes = set()
	for fixture in hooks.fixtures:
		if isinstance(fixture, str):
			doctypes.add(fixture)
			continue
		doctypes.add(fixture["dt"])
		for fieldname, operator, value in fixture.get("filters", []):
			if fieldname in ("dt", "doc_type"):
				doctypes.update(value if operator == "in" else [value])
	return doctypes


def get_named_doctypes() -> set[tuple[str, str]]:
	"""(hook, doctype) for each doctype that churchit's hooks.py names."""
	named = {
		(hook, doctype)
		for hook in DOCTYPE_KEYED_HOOKS
		for doctype in getattr(hooks, hook, {})
		if doctype != "*"
	}
	named |= {(hook, doctype) for hook in DOCTYPE_LIST_HOOKS for doctype in getattr(hooks, hook, [])}
	named |= {
		("global_search_doctypes", row["doctype"])
		for rows in hooks.global_search_doctypes.values()
		for row in rows
	}
	named |= {("user_data_fields", row["doctype"]) for row in hooks.user_data_fields}
	named |= {("fixtures", doctype) for doctype in get_fixture_doctypes()}
	return named


def get_other_names(app: str, methods: dict[str, str]) -> Iterator[tuple[str, str]]:
	"""(name, method) for each module of *app* that imports one of *methods*."""
	imports = {f"{method.split('.')[-2]} import" for method in methods}
	root = Path(frappe.get_app_path(app))
	for path in root.rglob("*.py"):
		if app not in ("frappe", "churchit") and path.name.startswith("test_"):
			continue
		text = path.read_text(encoding="utf-8")
		if not any(words in text for words in imports):
			continue
		module = ".".join((app, *path.relative_to(root).with_suffix("").parts))
		for node in ast.parse(text).body:
			for imported in node.names if isinstance(node, ast.ImportFrom) else ():
				method = f"{node.module}.{imported.name}"
				if method in methods:
					yield f"{module}.{imported.asname or imported.name}", method


class TestHooksHygiene(FrappeTestCase):
	def test_every_doctype_that_a_hook_names_exists(self):
		missing = sorted(
			f"{hook}: {doctype}"
			for hook, doctype in get_named_doctypes()
			if doctype not in OPTIONAL_DOCTYPES and not frappe.db.exists("DocType", doctype)
		)
		self.assertEqual(missing, [])

	def test_every_optional_doctype_is_named_by_a_hook(self):
		named = {doctype for _hook, doctype in get_named_doctypes()}
		self.assertEqual(sorted(set(OPTIONAL_DOCTYPES) - named), [])

	def test_a_replaced_method_is_replaced_under_each_of_its_names(self):
		"""A test of Churchit imports Churchit's version, or it adds a name for the one that is replaced."""
		apps = frappe.get_installed_apps()
		replaced = {
			method: replacement
			for method, replacement in hooks.override_whitelisted_methods.items()
			if method != replacement and method.split(".")[0] in set(apps) - {"churchit"}
		}
		self.assertIn("frappe.client.get", replaced)
		names = [name for app in apps for name in get_other_names(app, replaced)]
		self.assertTrue(names)
		self.assertEqual(
			[name for name, method in names if frappe.override_whitelisted_method(name) != replaced[method]],
			[],
		)
