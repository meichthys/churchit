# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

from unittest.mock import MagicMock, patch

import frappe
import requests

from churchit.church_scope import root_church
from churchit.cit_study import bible_catalog
from churchit.tests.helpers import RollbackEachTest, ensure_root_church, ensure_user, pop_logs


def entry(source_id, name, short_name, language):
	return {
		"id": source_id,
		"name": name,
		"shortName": short_name,
		"englishName": name,
		"language": language[:3].lower(),
		"languageEnglishName": language,
		"languageName": language,
		"numberOfBooks": 66,
		"sha256": "not kept",
	}


CATALOG = [
	entry("_TEST_SPA", "_Test Reina Valera", "_TRV", "Spanish"),
	{**entry("_TEST_ZZZ", "_Test Unnamed", "_TUN", "Zzz"), "languageEnglishName": None, "languageName": None},
	entry("_TEST_WEB", "_Test World Version", "_TWV", "English"),
	entry("_TEST_ASV", "_Test Standard Version", "_TSV", "English"),
	entry("_TEST_WEC", "_Test World Version Classic", "_TWV", "English"),
]


class TestBibleCatalog(RollbackEachTest):
	def setUp(self):
		super().setUp()
		ensure_root_church()
		bible_catalog.download_catalog.clear_cache()
		self.addCleanup(bible_catalog.download_catalog.clear_cache)
		response = MagicMock()
		response.json.return_value = {"translations": CATALOG}
		patcher = patch.object(bible_catalog.requests, "get", return_value=response)
		self.get = patcher.start()
		self.addCleanup(patcher.stop)

	def test_the_list_is_sorted_by_language_then_name_and_keeps_only_what_is_used(self):
		catalog = bible_catalog.get_catalog()
		self.assertEqual(
			[item["id"] for item in catalog],
			["_TEST_ASV", "_TEST_WEB", "_TEST_WEC", "_TEST_SPA", "_TEST_ZZZ"],
		)
		self.assertEqual(set(catalog[0]), {*bible_catalog.CATALOG_FIELDS, "recommended"})
		self.assertTrue(self.get.call_args.args[0].endswith("/available_translations.json"))

	def test_the_kjv_and_the_bsb_come_first_and_only_the_kjv_is_recommended(self):
		self.get.return_value.json.return_value = {
			"translations": [
				*CATALOG,
				entry("BSB", "Berean Standard Bible", "BSB", "English"),
				entry("eng_kjv", "King James (Authorized) Version", "KJAV", "English"),
			]
		}
		catalog = bible_catalog.get_catalog()
		self.assertEqual(
			[(item["id"], item["shortName"]) for item in catalog[:2]], [("eng_kjv", "KJV"), ("BSB", "BSB")]
		)
		self.assertEqual([item["recommended"] for item in catalog[:3]], [True, False, False])

	def test_the_list_is_downloaded_once_a_day(self):
		bible_catalog.get_catalog()
		bible_catalog.get_catalog()
		self.get.assert_called_once()

	def test_the_list_outlasts_a_full_cache_clear(self):
		"""The setup wizard clears the cache between showing the picker and adding the picks."""
		bible_catalog.get_catalog()
		frappe.clear_cache()
		bible_catalog.get_catalog()
		self.get.assert_called_once()

	def test_the_list_needs_permission_to_add_a_translation(self):
		frappe.set_user(ensure_user("_test_bible_reader@example.com", "Reader"))
		with self.assertRaises(frappe.PermissionError):
			bible_catalog.get_catalog()
		self.get.assert_not_called()

	def test_a_list_that_will_not_load_says_so_and_is_logged(self):
		self.get.side_effect = requests.ConnectionError
		with self.assertRaises(frappe.ValidationError):
			bible_catalog.get_catalog()
		self.assertTrue(pop_logs("Error Log", {"method": ("like", "%Free Use Bible API%")}))

	def test_only_the_picked_translations_are_added_and_the_default_downloads_now(self):
		with patch("frappe.enqueue_doc") as enqueue:
			bible_catalog.add_translations(CATALOG, ["_TEST_SPA", "_TEST_ASV"], default="_TEST_ASV")

		spanish = frappe.get_doc("Cit Bible Translation", {"source_id": "_TEST_SPA"})
		self.assertEqual(
			(spanish.abbreviation, spanish.translation, spanish.language, spanish.status),
			("_TRV", "_Test Reina Valera", "Spanish", "No Text"),
		)
		self.assertFalse(frappe.db.exists("Cit Bible Translation", {"source_id": "_TEST_WEB"}))
		self.assertEqual(frappe.db.get_value("Cit Bible Translation", "_TSV", "status"), "Downloading")
		enqueue.assert_called_once()
		self.assertEqual(enqueue.call_args.args[1], "_TSV")
		self.assertEqual(
			frappe.db.get_value("Cit Church", root_church(), "default_bible_translation"), "_TSV"
		)

	def test_without_a_default_the_first_pick_is_the_default(self):
		with patch("frappe.enqueue_doc"):
			bible_catalog.add_translations(CATALOG, ["_TEST_SPA", "_TEST_ASV"])
		self.assertEqual(
			frappe.db.get_value("Cit Church", root_church(), "default_bible_translation"), "_TRV"
		)

	def test_a_repeated_abbreviation_gets_a_number(self):
		with patch("frappe.enqueue_doc"):
			bible_catalog.add_translations(CATALOG, ["_TEST_WEB", "_TEST_WEC"])
		self.assertEqual(
			frappe.db.get_value("Cit Bible Translation", {"source_id": "_TEST_WEC"}, "abbreviation"), "_TWV 1"
		)

	def test_a_translation_already_added_is_kept(self):
		with patch("frappe.enqueue_doc"):
			bible_catalog.add_translations(CATALOG, ["_TEST_SPA"])
			bible_catalog.add_translations(CATALOG, ["_TEST_SPA", "_TEST_ASV"], default="_TEST_SPA")
		self.assertEqual(frappe.db.count("Cit Bible Translation", {"source_id": "_TEST_SPA"}), 1)
		self.assertEqual(
			frappe.db.get_value("Cit Church", root_church(), "default_bible_translation"), "_TRV"
		)

	def test_an_id_that_is_not_in_the_list_is_refused(self):
		with self.assertRaises(frappe.ValidationError):
			bible_catalog.add_translations(CATALOG, ["_TEST_SPA", "_TEST_GONE"])
		self.assertFalse(frappe.db.exists("Cit Bible Translation", {"source_id": "_TEST_SPA"}))

	def test_the_setup_wizard_without_picks_adds_nothing(self):
		before = frappe.db.count("Cit Bible Translation")
		bible_catalog.setup_wizard_complete(frappe._dict(create_sample_data=0))
		self.assertEqual(frappe.db.count("Cit Bible Translation"), before)
		self.get.assert_not_called()

	def test_a_language_with_no_name_goes_by_its_code(self):
		with patch("frappe.enqueue_doc"):
			bible_catalog.add_translations(CATALOG, ["_TEST_ZZZ"])
		self.assertEqual(frappe.db.get_value("Cit Bible Translation", "_TUN", "language"), "zzz")

	def test_the_setup_wizard_finishes_without_the_picks_when_the_list_will_not_load(self):
		self.get.side_effect = requests.ConnectionError
		before = frappe.db.count("Cit Bible Translation")
		bible_catalog.setup_wizard_complete(frappe._dict(bible_translations=["_TEST_ASV"]))
		self.assertEqual(frappe.db.count("Cit Bible Translation"), before)
		self.assertTrue(pop_logs("Error Log", {"method": ("like", "%ticked in the setup wizard%")}))

	def test_the_setup_wizard_adds_the_picks(self):
		with patch("frappe.enqueue_doc"):
			bible_catalog.setup_wizard_complete(
				frappe._dict(bible_translations=["_TEST_ASV"], default_bible_translation="_TEST_ASV")
			)
		self.assertEqual(
			frappe.db.get_value("Cit Church", root_church(), "default_bible_translation"), "_TSV"
		)
