# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Every doctype that hooks.py names exists.

Frappe looks a hook up by the doctype at hand, so a hook keyed on a name that no doctype has never
runs and raises no error: a permission hook stops applying, a document event stops firing, a desk
script stops loading and a fixture stops exporting.
"""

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
