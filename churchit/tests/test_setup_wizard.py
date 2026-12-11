# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

import re

import frappe
from frappe.desk.doctype.desktop_icon.desktop_icon import clear_every_users_desktop_icons
from frappe.desk.doctype.dock.dock import drop_dock_caches
from frappe.website.utils import clear_website_cache

from churchit.church_scope import root_church
from churchit.cit_setup.doctype.cit_features.cit_features import MODULE_FIELDS
from churchit.setup import setup_wizard
from churchit.tests.helpers import RollbackEachTest, ensure_root_church, force_single_church

SLIDES = frappe.get_app_path("churchit", "public", "js", "setup_wizard.js")


def church_slide_args(**values):
	"""The values of the Your Church slide as the wizard sends them, every module ticked."""
	return {
		"church_name": "Grace Baptist Church",
		"show_public_website": 0,
		**{fieldname: 1 for fieldname in setup_wizard.OFFERED_MODULES},
		**values,
	}


class TestYourChurchSlide(RollbackEachTest):
	def setUp(self):
		super().setUp()
		ensure_root_church()
		force_single_church()
		# These run after the rollback, so no cached church, dock or page outlives its rows.
		self.addCleanup(drop_dock_caches, None)
		self.addCleanup(clear_every_users_desktop_icons)
		self.addCleanup(clear_website_cache)
		self.addCleanup(frappe.clear_document_cache, "Cit Features", "Cit Features")
		self.addCleanup(frappe.clear_document_cache, "Cit Church", root_church())

	def get_church(self):
		return frappe.get_doc("Cit Church", root_church())

	def test_the_slide_names_the_church_and_gives_its_contact_details(self):
		setup_wizard.setup_wizard_complete(
			church_slide_args(church_email="office@grace.example", church_phone="555-0142")
		)

		church = self.get_church()
		self.assertEqual(church.church_name, "Grace Baptist Church")
		self.assertEqual(church.abbreviation, "GBC")
		self.assertEqual(church.email, "office@grace.example")
		self.assertTrue(church.phone)

	def test_blank_contact_details_keep_the_churchs_own(self):
		frappe.db.set_value("Cit Church", root_church(), {"email": "kept@grace.example", "phone": "555-0100"})

		setup_wizard.setup_wizard_complete(church_slide_args())

		church = self.get_church()
		self.assertEqual(church.email, "kept@grace.example")
		self.assertEqual(church.phone, "555-0100")

	def test_unticked_modules_are_turned_off(self):
		setup_wizard.setup_wizard_complete(church_slide_args(enable_missions=0, enable_operations=0))

		features = frappe.get_single("Cit Features")
		self.assertEqual(features.enable_missions, 0)
		self.assertEqual(features.enable_operations, 0)
		self.assertEqual(features.enable_people, 1)
		self.assertEqual(frappe.db.get_value("Workspace", "Missions", "is_hidden"), 1)

	def test_the_public_website_follows_its_tick(self):
		setup_wizard.setup_wizard_complete(church_slide_args(show_public_website=1))
		self.assertEqual(frappe.db.get_single_value("Cit Features", "disable_public_website"), 0)

		setup_wizard.setup_wizard_complete(church_slide_args(show_public_website=0))
		self.assertEqual(frappe.db.get_single_value("Cit Features", "disable_public_website"), 1)

	def test_another_apps_wizard_changes_nothing(self):
		before = self.get_church().church_name
		modified = frappe.db.get_single_value("Cit Features", "modified")

		setup_wizard.setup_wizard_complete({"create_sample_data": 0})
		setup_wizard.setup_wizard_complete(None)

		self.assertEqual(self.get_church().church_name, before)
		self.assertEqual(frappe.db.get_single_value("Cit Features", "modified"), modified)


class TestMissionariesSlide(RollbackEachTest):
	def setUp(self):
		super().setUp()
		ensure_root_church()
		force_single_church()
		self.addCleanup(drop_dock_caches, None)
		self.addCleanup(clear_every_users_desktop_icons)
		self.addCleanup(clear_website_cache)
		self.addCleanup(frappe.clear_document_cache, "Cit Features", "Cit Features")
		self.addCleanup(frappe.clear_document_cache, "Cit Church", root_church())

	def get_missionary(self, title):
		return frappe.get_doc("Cit Missionary", {"title": title})

	def test_each_row_with_a_name_becomes_an_unpublished_missionary(self):
		setup_wizard.setup_wizard_complete(
			church_slide_args(
				missionaries=[
					{
						"missionary_name": "_Test Garcia Family",
						"agency": "_Test Wizard Agency",
						"country": "Peru",
						"email": "garcias@field.example",
					},
					{
						"missionary_name": "_Test Closed Country",
						"agency": "_test wizard agency",
						"sensitive": 1,
					},
					{"agency": "_Test Nameless Agency", "email": "nobody@field.example"},
				]
			)
		)

		garcias = self.get_missionary("_Test Garcia Family")
		self.assertEqual(garcias.country, "Peru")
		self.assertEqual(garcias.publish, 0)
		self.assertEqual([row.email_address for row in garcias.emails], ["garcias@field.example"])
		self.assertEqual(garcias.emails[0].is_primary, 1)

		closed = self.get_missionary("_Test Closed Country")
		self.assertEqual(closed.sensitive, 1)
		self.assertEqual(closed.agency, garcias.agency)
		self.assertEqual(frappe.db.count("Cit Missionary Agency", {"agency_name": "_Test Wizard Agency"}), 1)
		self.assertFalse(frappe.db.exists("Cit Missionary Agency", {"agency_name": "_Test Nameless Agency"}))

	def test_a_value_the_missionary_refuses_is_left_out(self):
		setup_wizard.setup_wizard_complete(
			church_slide_args(
				missionaries=[
					{"missionary_name": "_Test Odd Values", "country": "Atlantis", "email": "not an email"}
				]
			)
		)

		missionary = self.get_missionary("_Test Odd Values")
		self.assertNotEqual(missionary.country, "Atlantis")
		self.assertEqual(missionary.emails, [])

	def test_a_name_already_on_the_site_adds_no_second_missionary(self):
		frappe.get_doc({"doctype": "Cit Missionary", "title": "_Test Already Here"}).insert()

		setup_wizard.setup_wizard_complete(
			church_slide_args(missionaries=[{"missionary_name": "_Test Already Here"}] * 2)
		)

		self.assertEqual(frappe.db.count("Cit Missionary", {"title": "_Test Already Here"}), 1)

	def test_rows_are_skipped_while_missions_is_off(self):
		setup_wizard.setup_wizard_complete(
			church_slide_args(enable_missions=0, missionaries=[{"missionary_name": "_Test Missions Off"}])
		)

		self.assertFalse(frappe.db.exists("Cit Missionary", {"title": "_Test Missions Off"}))


class TestAbbreviation(RollbackEachTest):
	def test_a_name_gives_its_initials(self):
		for name, abbreviation in (
			("Grace Baptist Church", "GBC"),
			("St. John's Lutheran Church", "SJLC"),
			("Calvary", "CALVARY"),
			("Iglesia Bautista la Nueva Esperanza de San Juan Bautista del Valle", "IBLNEDSJBD"),
		):
			with self.subTest(name=name):
				self.assertEqual(setup_wizard.get_abbreviation(name), abbreviation)


class TestSlideFields(RollbackEachTest):
	def test_the_slide_offers_each_module_the_server_reads(self):
		with open(SLIDES) as slides:
			fieldnames = set(re.findall(r'fieldname: "(enable_\w+)"', slides.read()))
		self.assertEqual(fieldnames, set(setup_wizard.OFFERED_MODULES))
		self.assertLessEqual(fieldnames, set(MODULE_FIELDS))
