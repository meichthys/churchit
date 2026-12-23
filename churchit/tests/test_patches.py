# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Install-time seeding must be safe to run again, and a patch must run on the schema it finds."""

from unittest import mock

import frappe
from frappe.modules.patch_handler import update_patch_log
from frappe.tests.utils import FrappeTestCase

from churchit.church_scope import is_multi_church
from churchit.cit_study.doctype.cit_bible_translation.cit_bible_translation import CitBibleTranslation
from churchit.patches import after_install
from churchit.tests.helpers import (
	RollbackEachTest,
)


class TestSetChurchBrand(RollbackEachTest):
	"""Frappe takes the brand from the last app installed, so the church's is stored as settings."""

	def test_blank_settings_get_the_church_brand_and_a_chosen_logo_is_kept(self):
		frappe.db.set_single_value("Website Settings", "favicon", None)
		frappe.db.set_single_value("Navbar Settings", "app_logo", "/files/_test_our_logo.png")

		after_install.set_church_brand()

		self.assertEqual(
			frappe.db.get_single_value("Website Settings", "favicon"), after_install.CHURCH_FAVICON
		)
		self.assertEqual(
			frappe.db.get_single_value("Navbar Settings", "app_logo"), "/files/_test_our_logo.png"
		)
		self.assertTrue(frappe.db.get_default("disable_standard_email_footer"))


class TestNewModule(FrappeTestCase):
	def test_a_migrate_finds_a_module_that_is_new_in_the_update(self):
		"""Frappe starts a migrate with the list that it kept from before the update."""
		self.addCleanup(frappe.setup_module_map)
		frappe.local.app_modules = {**frappe.local.app_modules, "churchit": ["cit_people"]}
		frappe.clear_cache()

		for hook in frappe.get_hooks("before_migrate", app_name="churchit"):
			frappe.get_attr(hook)()

		self.assertIn("cit_payroll", frappe.local.app_modules["churchit"])
		self.assertEqual(frappe.local.module_app["cit_payroll"], "churchit")


class TestErpnextLetterHead(RollbackEachTest):
	"""ERPNext makes its company letterhead the site default; a church site keeps the church's."""

	def make_erpnext_default(self):
		frappe.db.delete("Letter Head", {"name": ("in", after_install.ERPNEXT_LETTER_HEADS)})
		frappe.get_doc(
			{
				"doctype": "Letter Head",
				"letter_head_name": "Company Letterhead - Grey",
				"source": "HTML",
				"content": "<p>Company</p>",
				"is_default": 1,
			}
		).insert(ignore_permissions=True)

	def test_installing_erpnext_puts_the_church_letter_head_back(self):
		after_install.create_unsynced_records()
		frappe.get_doc("Letter Head", "Church Letter Head").update({"is_default": 1}).save(
			ignore_permissions=True
		)

		after_install.remember_letter_head("erpnext")
		self.make_erpnext_default()
		after_install.keep_church_letter_head("erpnext")

		self.assertTrue(frappe.db.get_value("Letter Head", "Church Letter Head", "is_default"))

	def test_a_letterhead_the_church_chose_stays_the_default(self):
		theirs = frappe.get_doc(
			{
				"doctype": "Letter Head",
				"letter_head_name": "_Test Church Chosen Letterhead",
				"source": "HTML",
				"content": "<p>Ours</p>",
				"is_default": 1,
			}
		).insert(ignore_permissions=True)

		after_install.remember_letter_head("erpnext")
		self.make_erpnext_default()
		after_install.keep_church_letter_head("erpnext")

		self.assertTrue(frappe.db.get_value("Letter Head", theirs.name, "is_default"))

	def test_installing_churchit_on_an_erpnext_site_makes_the_church_letter_head_default(self):
		frappe.db.delete("Letter Head", {"name": "Church Letter Head"})
		self.make_erpnext_default()

		after_install.create_unsynced_records()

		self.assertTrue(frappe.db.get_value("Letter Head", "Church Letter Head", "is_default"))


class TestUnsyncedDefaultRecords(FrappeTestCase):
	"""Letter Head and Email Template ship as JSON that Frappe's sync never imports."""

	TEMPLATES = ("Donation Acknowledgment", "Birthday Greeting", "New Member Welcome", "Visitor Follow-Up")

	def test_it_seeds_the_letterhead_and_the_email_templates(self):
		frappe.db.delete("Letter Head", {"name": "Church Letter Head"})
		frappe.db.delete("Email Template", {"name": ("in", self.TEMPLATES)})

		after_install.create_unsynced_records()

		self.assertTrue(frappe.db.exists("Letter Head", "Church Letter Head"))
		for template in self.TEMPLATES:
			self.assertTrue(frappe.db.exists("Email Template", template), template)

	def test_running_it_again_leaves_a_church_s_edits_alone(self):
		after_install.create_unsynced_records()
		frappe.db.set_value("Letter Head", "Church Letter Head", "content", "<p>Ours</p>")

		after_install.create_unsynced_records()

		self.assertEqual(frappe.db.get_value("Letter Head", "Church Letter Head", "content"), "<p>Ours</p>")

	def test_it_never_demotes_a_letterhead_the_church_already_made_default(self):
		frappe.db.delete("Letter Head", {"name": "Church Letter Head"})
		theirs = frappe.get_doc(
			{
				"doctype": "Letter Head",
				"letter_head_name": "_Test Church Own Letterhead",
				"source": "HTML",
				"content": "<p>Theirs</p>",
				"is_default": 1,
			}
		).insert(ignore_permissions=True)

		after_install.create_unsynced_records()

		self.assertTrue(frappe.db.get_value("Letter Head", theirs.name, "is_default"))
		self.assertFalse(frappe.db.get_value("Letter Head", "Church Letter Head", "is_default"))


class TestAfterInstall(FrappeTestCase):
	def test_execute_is_idempotent(self):
		after_install.execute()
		counts = self._lookup_counts()
		after_install.execute()
		self.assertEqual(self._lookup_counts(), counts)

		self.assertEqual(frappe.db.count("Cit Church", {"parent_church": ("is", "not set")}), 1)
		self.assertTrue(frappe.db.exists("Module Profile", "Church"))
		self.assertEqual(frappe.get_doc("Website Settings").home_page, "home")
		self.assertEqual(frappe.get_doc("Website Settings").website_theme, "Churchit")
		self.assertTrue(frappe.db.exists("Address Template", {"is_default": 1}))
		self.assertTrue(frappe.db.exists("Letter Head", "Church Letter Head"))

	def _lookup_counts(self):
		return {
			doctype: frappe.db.count(doctype)
			for doctype in (
				"Cit Church",
				"Cit Member Status",
				"Cit Marital Status",
				"Cit Membership Type",
				"Cit Event Type",
				"Cit Event Attendance Type",
				"Cit Position Type",
				"Cit Payment Type",
				"Cit Person Relation Type",
				"Cit Prayer Request Status",
				"Cit Prayer Request Type",
				"Cit Missionary Status",
				"Cit Missionary Support Frequency",
				"Cit Group Role",
				"Cit Group Status",
				"Cit Group Type",
				"Cit Bible Translation",
				"Web Page",
				"Cit Visit Type",
				"Cit Life Event Type",
				"Cit Case Type",
				"Cit Care Request Type",
				"Cit Email Type",
				"Cit Phone Type",
				"Cit Address Type",
				"Address Template",
			)
		}

	def test_portal_menu_items_are_seeded_once(self):
		after_install._setup_portal_settings()
		after_install._setup_portal_settings()
		menu = frappe.get_doc("Portal Settings").menu
		self.assertEqual([row.route for row in menu].count("memorize"), 1)
		self.assertEqual([row.route for row in menu].count("groups"), 1)
		self.assertEqual(next(row.role for row in menu if row.route == "groups"), "Church User")

	def test_install_adds_no_bible_translation(self):
		"""Not even on a site with none yet: the setup wizard adds the ones the church picks."""
		exists = frappe.db.exists

		def no_translation_yet(doctype, *args, **kwargs):
			return None if doctype == "Cit Bible Translation" else exists(doctype, *args, **kwargs)

		with (
			mock.patch.object(frappe.db, "exists", no_translation_yet),
			mock.patch.object(CitBibleTranslation, "db_insert") as insert,
		):
			after_install.execute()
		insert.assert_not_called()


class TestPreModelSync(RollbackEachTest):
	"""Pre-model-sync patches run on the schema of the version being upgraded."""

	PATCH = "churchit.patches.v2_0._test_pre_model_sync"

	def tearDown(self):
		super().tearDown()
		frappe.clear_cache(doctype="Cit Features")

	def record_a_patch(self):
		frappe.clear_cache(doctype="Cit Features")
		frappe.db.value_cache.pop("Cit Features", None)
		update_patch_log(self.PATCH)
		self.assertTrue(frappe.db.exists("Patch Log", {"patch": self.PATCH}))

	def test_a_patch_is_recorded_before_the_multi_church_switch_is_synced(self):
		frappe.db.delete("DocField", {"parent": "Cit Features", "fieldname": "enable_multi_church"})
		self.record_a_patch()
		self.assertFalse(is_multi_church())

	def test_a_patch_is_recorded_before_church_features_is_synced(self):
		frappe.db.delete("DocType", "Cit Features")
		self.record_a_patch()
		self.assertFalse(is_multi_church())
