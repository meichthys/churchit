# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

import frappe
from frappe.custom.doctype.property_setter.property_setter import make_property_setter
from frappe.desk.doctype.dock.dock import drop_dock_caches
from frappe.exceptions import ValidationError
from frappe.tests.utils import FrappeTestCase
from frappe.utils import now

from churchit.cit_setup.doctype.cit_features.cit_features import (
	ALWAYS_ON_MODULES,
	MODULE_FIELDS,
	apply_on_migrate,
)
from churchit.cit_website.pages import SHIPPED_PAGES, get_switched_off_pages
from churchit.tests.helpers import (
	RollbackEachTest,
	ensure,
	ensure_root_church,
	ensure_user,
	force_single_church,
	make_branch,
	make_person,
	set_multi_church,
)


def dock_flags(user=""):
	"""The hidden flag of each entry in the site's arrangement of the Churchit dock, or one user's."""
	name = frappe.db.get_value("Dock", {"app": "churchit", "standard": 0, "user": user})
	return {row.link_to: row.hidden for row in frappe.get_doc("Dock", name).items} if name else {}


class TestModuleSwitches(FrappeTestCase):
	def test_every_module_has_a_switch_or_a_reason_to_stay_on(self):
		shipped = set(frappe.get_module_list("churchit"))
		switched = {module for modules in MODULE_FIELDS.values() for module in modules}
		self.assertEqual(shipped, switched | set(ALWAYS_ON_MODULES))


class TestChurchFeatures(RollbackEachTest):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		features = frappe.get_single("Cit Features")
		for field in MODULE_FIELDS:
			features.set(field, 1)
		for row in features.website_pages:
			row.enabled = 1
		features.save()

	def setUp(self):
		super().setUp()
		# Runs after the rollback, so no cached dock layer outlives its rows.
		self.addCleanup(drop_dock_caches, None)

	def set_module(self, field, enabled):
		features = frappe.get_single("Cit Features")
		features.set(field, enabled)
		features.save()

	def test_disabling_a_module_hides_its_workspaces_and_dock_entry(self):
		self.set_module("enable_missions", 0)

		self.assertEqual(frappe.db.get_value("Workspace", "Missions", "is_hidden"), 1)
		self.assertEqual(frappe.db.get_value("Workspace", "Manual: Missions", "is_hidden"), 1)
		self.assertEqual(dock_flags()["Missions"], 1)
		self.assertEqual(dock_flags()["People"], 0)

	def test_a_save_drops_the_desk_and_page_caches_and_keeps_doctype_metadata(self):
		"""A full cache clear on every save made each doctype rebuild its metadata afterwards."""
		frappe.cache.hset("bootinfo", "Administrator", {"modules": "stale"})
		frappe.cache.hset("desktop_icons", "Administrator", [])
		frappe.cache.set_value("website_page::locations", {"en": "stale"})
		song = frappe.get_meta("Cit Song")

		self.set_module("enable_missions", 0)

		self.assertIsNone(frappe.cache.hget("bootinfo", "Administrator"))
		self.assertIsNone(frappe.cache.hget("desktop_icons", "Administrator"))
		self.assertIsNone(frappe.cache.get_value("website_page::locations"))
		self.assertIs(frappe.get_meta("Cit Song"), song)

	def test_re_enabling_restores_what_was_hidden(self):
		self.set_module("enable_missions", 0)
		self.set_module("enable_missions", 1)

		self.assertEqual(frappe.db.get_value("Workspace", "Missions", "is_hidden"), 0)
		self.assertEqual(dock_flags()["Missions"], 0)

	def test_a_users_own_dock_follows_the_modules(self):
		"""A user's own arrangement is laid over the site's and would otherwise keep the module."""
		roles = ("Church Manager", "Workspace Manager")  # sees every entry, so gets no arrangement by itself
		user = ensure_user("_test_dock_user@example.com", "Dock", roles=roles)
		frappe.get_doc(
			{
				"doctype": "Dock",
				"app": "churchit",
				"user": user,
				"items": [
					{"link_type": "Sidebar", "link_to": "Missions"},
					{"link_type": "Sidebar", "link_to": "People"},
				],
			}
		).insert(ignore_permissions=True)

		self.set_module("enable_missions", 0)
		self.assertEqual(dock_flags(user), {"Missions": 1, "People": 0})

		self.set_module("enable_missions", 1)
		self.assertEqual(dock_flags(user), {"Missions": 0, "People": 0})

	def test_an_entry_hidden_by_hand_stays_hidden(self):
		self.set_module("enable_missions", 0)
		dock = frappe.get_doc("Dock", {"app": "churchit", "standard": 0, "user": ""})
		next(row for row in dock.items if row.link_to == "Prayers").hidden = 1
		dock.save(ignore_permissions=True)

		self.set_module("enable_prayers", 0)
		self.set_module("enable_prayers", 1)

		self.assertEqual(dock_flags()["Prayers"], 1)

	def test_the_sites_dock_gains_entries_churchit_ships_later(self):
		"""A saved arrangement is the whole rail, so an entry it does not name would never show."""
		frappe.db.delete("Dock", {"app": "churchit", "standard": 0, "user": ""})
		frappe.get_doc(
			{"doctype": "Dock", "app": "churchit", "items": [{"link_type": "Sidebar", "link_to": "People"}]}
		).insert(ignore_permissions=True)

		apply_on_migrate()

		self.assertEqual(set(dock_flags()), {row.link_to for row in frappe.get_doc("Dock", "churchit").items})

	def test_migrate_stores_the_defaults_nobody_saved(self):
		"""Frappe gives a Single its defaults only while it stores nothing. A site that
		never saved this page held only managed_records after its first migrate, so
		every box loaded unchecked and the next migrate hid every module."""
		managed = frappe.db.get_single_value("Cit Features", "managed_records")
		frappe.db.delete("Singles", {"doctype": "Cit Features"})
		frappe.db.set_single_value("Cit Features", "managed_records", managed)

		apply_on_migrate()

		features = frappe.get_single("Cit Features")
		self.assertEqual(features.enable_missions, 1)
		self.assertEqual(features.enable_multi_church, 0)
		self.assertEqual(features.enable_payroll, 0)
		self.assertEqual(frappe.db.get_value("Workspace", "Missions", "is_hidden"), 0)
		self.assertEqual(dock_flags().get("Missions", 0), 0)

	def test_settings_survive_disabling_setup(self):
		self.set_module("enable_setup", 0)

		self.assertEqual(frappe.db.get_value("Workspace", "Summary", "is_hidden"), 1)
		self.assertEqual(frappe.db.get_value("Workspace", "Help", "is_hidden"), 1)
		self.assertEqual(frappe.db.get_value("Workspace", "Settings", "is_hidden"), 0)
		self.assertEqual(dock_flags()["Summary"], 1)
		self.assertEqual(dock_flags()["Settings"], 0)

	def test_migrate_gives_each_shipped_page_a_switch_and_keeps_its_setting(self):
		features = frappe.get_single("Cit Features")
		features.set(
			"website_pages",
			[
				{"route": "_test-gone", "label": "_Test Gone", "enabled": 0},
				{"route": "bulletins", "label": "_Test Old Label", "enabled": 0},
			],
		)
		features.save()

		apply_on_migrate()

		rows = frappe.get_single("Cit Features").website_pages
		self.assertEqual([row.route for row in rows], list(SHIPPED_PAGES))
		self.assertEqual({row.route: (row.label, row.enabled) for row in rows}["bulletins"], ("Bulletins", 0))
		self.assertEqual({row.route for row in rows if not row.enabled}, {"bulletins"})

		modified = frappe.db.get_single_value("Cit Features", "modified")
		apply_on_migrate()
		self.assertEqual(frappe.db.get_single_value("Cit Features", "modified"), modified)

	def test_a_module_switch_turns_off_its_website_pages(self):
		self.set_module("enable_finances", 0)
		self.assertTrue({"give", "statements", "pledge", "alms-request"} <= get_switched_off_pages())
		self.assertNotIn("bulletins", get_switched_off_pages())

	def test_turning_off_the_web_site_desk_tools_keeps_the_public_site(self):
		self.set_module("enable_website", 0)
		self.assertEqual(get_switched_off_pages(), set())


class TestMultiChurchSwitch(FrappeTestCase):
	def setUp(self):
		force_single_church()
		self.root = ensure_root_church()
		self.user = ensure_user("_test_scope_user@example.com", "Scope")
		self.person = make_person("_Test Scoped", "Person")
		self.collection = self.make_submitted_collection()

	def tearDown(self):
		# Deepest first: a nested set refuses to delete a church that still has branches.
		for name in frappe.get_all(
			"Cit Church", filters={"parent_church": ("is", "set")}, pluck="name", order_by="lft desc"
		):
			frappe.delete_doc("Cit Church", name, ignore_permissions=True, force=True)
		set_multi_church(False)

	def make_submitted_collection(self):
		fund = ensure("Cit Fund", {"fund": "_Test Switch Fund"})
		payment_type = ensure("Cit Payment Type", {"type": "Cash"})
		collection = frappe.get_doc({"doctype": "Cit Collection", "date": now(), "expected_total": 10})
		collection.append("donations", {"payment_type": payment_type, "fund": fund, "amount": 10})
		collection.insert(ignore_permissions=True)
		collection.submit()
		return collection

	def field_setter(self, doctype, fieldname, prop):
		return frappe.db.get_value(
			"Property Setter",
			{"doc_type": doctype, "field_name": fieldname, "property": prop},
			"value",
		)

	def church_setter(self, doctype, prop):
		return self.field_setter(doctype, "church", prop)

	def user_permission(self, user):
		return frappe.db.get_value(
			"User Permission",
			{"user": user, "allow": "Cit Church"},
			["name", "for_value", "hide_descendants", "is_default"],
			as_dict=True,
		)

	def test_enabling_reveals_the_field_and_backfills_records(self):
		self.assertFalse(frappe.db.get_value("Cit Person", self.person.name, "church"))

		set_multi_church(True)

		self.assertEqual(self.church_setter("Cit Person", "hidden"), "0")
		self.assertEqual(self.church_setter("Cit Event", "in_standard_filter"), "1")
		self.assertEqual(frappe.db.get_value("Cit Person", self.person.name, "church"), self.root)
		self.assertEqual(frappe.db.get_value("Cit Collection", self.collection.name, "church"), self.root)

	def test_enabling_adds_a_church_column_to_lists(self):
		set_multi_church(True)

		self.assertEqual(self.church_setter("Cit Event", "in_list_view"), "1")
		self.assertTrue(frappe.get_meta("Cit Event").get_field("church").in_list_view)
		self.assertIsNone(self.field_setter("Cit Song", "is_shared", "in_list_view"))

	def test_disabling_removes_the_church_column(self):
		set_multi_church(True)
		set_multi_church(False)

		self.assertIsNone(self.church_setter("Cit Event", "in_list_view"))

	def test_enabling_scopes_every_user_to_the_root(self):
		set_multi_church(True)

		permission = self.user_permission(self.user)
		self.assertEqual(permission.for_value, self.root)
		self.assertEqual(permission.hide_descendants, 1)
		self.assertEqual(permission.is_default, 1)
		self.assertIsNone(self.user_permission("Administrator"))

	def test_a_deleted_permission_is_not_recreated(self):
		set_multi_church(True)
		frappe.delete_doc("User Permission", self.user_permission(self.user).name, ignore_permissions=True)

		frappe.get_single("Cit Features").save()
		apply_on_migrate()

		self.assertIsNone(self.user_permission(self.user))

	def test_new_records_default_to_the_root_church(self):
		set_multi_church(True)
		person = make_person("_Test Defaulted", "Person")
		self.assertEqual(person.church, self.root)

	def test_enabling_reveals_who_shared_a_record(self):
		"""Without Shared By, a record the main church shared looked like the branch's own."""
		set_multi_church(True)

		self.assertEqual(self.field_setter("Cit Song", "is_shared", "hidden"), "0")
		self.assertEqual(self.field_setter("Cit Song", "shared_by_church", "hidden"), "0")
		self.assertEqual(self.field_setter("Cit Song", "shared_by_church", "in_standard_filter"), "1")

	def test_the_sharing_fields_are_only_revealed_where_sharing_is_offered(self):
		set_multi_church(True)

		self.assertIsNone(self.field_setter("Cit Person", "is_shared", "hidden"))
		self.assertIsNone(self.field_setter("Cit Person", "shared_by_church", "hidden"))

	def test_disabling_is_blocked_while_branches_exist(self):
		set_multi_church(True)
		make_branch("_Test Switch Branch", "SB")
		with self.assertRaises(ValidationError):
			set_multi_church(False)

	def test_disabling_removes_the_property_setters(self):
		set_multi_church(True)
		set_multi_church(False)
		self.assertIsNone(self.church_setter("Cit Person", "hidden"))
		self.assertIsNone(self.field_setter("Cit Song", "is_shared", "hidden"))
		self.assertIsNone(self.field_setter("Cit Song", "shared_by_church", "hidden"))

	def test_enabling_replaces_a_setter_that_hides_the_field(self):
		make_property_setter(
			"Cit Person", "church", "hidden", "1", "Check", validate_fields_for_doctype=False
		)

		set_multi_church(True)

		self.assertEqual(self.church_setter("Cit Person", "hidden"), "0")
		self.assertEqual(frappe.db.count("Property Setter", {"name": "Cit Person-church-hidden"}), 1)
		self.assertFalse(frappe.get_meta("Cit Person").get_field("church").hidden)
