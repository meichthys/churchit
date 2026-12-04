# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Each old method path in churchit.moved_methods reaches its moved function, under that function's rules."""

import glob
import importlib
import os
import re

import frappe
from frappe.handler import execute_cmd
from frappe.tests.utils import FrappeTestCase

from churchit.moved_methods import MOVED_METHODS
from churchit.patches.v2_0.rename_map import DOCTYPES, MODULES

# The folder that each module and doctype had before the rename, and has now.
RENAMED_FOLDERS = {frappe.scrub(old): frappe.scrub(new) for old, new in {**MODULES, **DOCTYPES}.items()}
# The released folder of each new one, which comes before a develop folder in the map.
OLD_FOLDERS = {new: old for old, new in reversed(RENAMED_FOLDERS.items())}

REPO_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
# The scripts that a browser keeps across an upgrade: desk and website scripts, open website pages and the
# kiosk, web forms, workspace blocks and builds of the member app.
CACHED_SCRIPTS = (
	"churchit/public/js/**/*.js",
	"churchit/www/**/*.html",
	"churchit/www/**/*.js",
	"churchit/templates/**/*.html",
	"churchit/*/web_form/**/*.js",
	"churchit/fixtures/*.json",
	"frontend/src/**/*.vue",
	"frontend/src/**/*.ts",
)
# const LIST_ACTIONS = "churchit.cit_people.list_actions", also with the escaped quotes of a JSON fixture.
MODULE_CONSTANT = re.compile(r"""(?:const|let|var)\s+(\w+)\s*=\s*\\?["'](churchit\.[\w.]+?)\.?\\?["']""")
# `${LIST_ACTIONS}.${method}` or METHOD + method: the caller gives the name of the method.
NAME_FROM_CALLER = re.compile(r"\$\{(\w+)\}\.\$\{|\b(\w+) \+ [a-z_]")

STATE_NAMES = "churchit.church_people.address_states.get_state_names"
PUBLIC_MAP_MARKERS = "churchit.church_missions.doctype.missionary.missionary.get_public_map_markers"


def get_old_path(path: str) -> str:
	"""*path* with the name that each of its folders had before the rename."""
	return ".".join(OLD_FOLDERS.get(part, part) for part in path.split("."))


def get_modules_reached_by_name() -> set[str]:
	"""The modules to which a cached script adds a method name that its caller gives."""
	modules = set()
	for pattern in CACHED_SCRIPTS:
		for path in glob.glob(os.path.join(REPO_DIR, pattern), recursive=True):
			with open(path, encoding="utf-8") as handle:
				text = handle.read()
			constants = dict(MODULE_CONSTANT.findall(text))
			for match in NAME_FROM_CALLER.finditer(text):
				if (name := match.group(1) or match.group(2)) in constants:
					modules.add(constants[name])
	return modules


class TestMovedMethods(FrappeTestCase):
	def call(self, old_path: str, http_method: str, **form):
		"""Run *old_path* as Frappe runs a request to /api/method."""
		frappe.local.request = frappe._dict(method=http_method, headers={})
		frappe.local.form_dict = frappe._dict(form)
		try:
			return execute_cmd(old_path)
		finally:
			del frappe.local.request
			frappe.local.form_dict = frappe._dict()

	def test_each_old_path_is_the_path_its_method_had_before_the_rename(self):
		for old, new in MOVED_METHODS.items():
			self.assertEqual(".".join(RENAMED_FOLDERS.get(part, part) for part in old.split(".")), new)

	def test_each_old_path_leads_to_a_whitelisted_method(self):
		for old, new in MOVED_METHODS.items():
			self.assertEqual(frappe.override_whitelisted_method(old), new)
			self.assertIn(frappe.get_attr(new), frappe.whitelisted, new)

	def test_each_method_of_a_module_that_a_cached_script_reaches_by_name_keeps_its_old_path(self):
		"""The Family list gives get_household_emails to the cached people_actions.js, which adds it to
		the old module path. Such a script can ask for any method of its module."""
		moved = {module for module in get_modules_reached_by_name() if get_old_path(module) != module}
		for module in moved:
			importlib.import_module(module)
		old_paths = {
			get_old_path(f"{method.__module__}.{method.__name__}")
			for method in frappe.whitelisted
			if method.__module__ in moved
		}

		self.assertIn("churchit.cit_people.list_actions", moved)
		self.assertEqual(sorted(old_paths - set(MOVED_METHODS)), [])

	def test_no_old_path_is_a_live_function(self):
		for old in MOVED_METHODS:
			with self.assertRaises((ImportError, AttributeError), msg=old):
				frappe.get_attr(old)

	def test_an_old_path_keeps_the_methods_own_rules(self):
		self.assertIn("New York", self.call(STATE_NAMES, "GET", country="United States"))
		with self.assertRaises(frappe.PermissionError):
			self.call(STATE_NAMES, "POST", country="United States")

		frappe.set_user("Guest")
		self.addCleanup(frappe.set_user, "Administrator")
		with self.assertRaises(frappe.PermissionError):
			self.call(STATE_NAMES, "GET", country="United States")
		self.assertIn("markers", self.call(PUBLIC_MAP_MARKERS, "GET"))
