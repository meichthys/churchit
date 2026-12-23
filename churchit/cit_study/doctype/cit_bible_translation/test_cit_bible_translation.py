# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

from unittest.mock import patch

import frappe
import requests
from frappe.core.doctype.file.file import File
from frappe.handler import run_doc_method
from frappe.tests.utils import FrappeTestCase

from churchit import scripture
from churchit.cit_study.doctype.cit_bible_translation.cit_bible_translation import CitBibleTranslation
from churchit.patches.v2_0 import download_bible_texts_again, use_shipped_bible_texts
from churchit.tests.helpers import ensure_user, pop_logs
from churchit.tests.test_scripture import free_use_bible, of_jesus, published_bible

CHAPTER = [{"type": "verse", "number": 1, "text": "In the beginning."}]


class TestBibleTranslation(FrappeTestCase):
	def tearDown(self):
		frappe.set_user("Administrator")

	def free_translation(self, abbreviation="_TFU"):
		frappe.delete_doc("Cit Bible Translation", abbreviation, force=True, ignore_missing=True)
		with patch("frappe.enqueue_doc") as enqueue:
			doc = frappe.get_doc(
				{
					"doctype": "Cit Bible Translation",
					"abbreviation": abbreviation,
					"translation": "_Test Free Version",
					"source": scripture.FREE_USE_BIBLE_API,
					"source_id": "_TEST",
				}
			).insert(ignore_permissions=True)
		self.addCleanup(scripture.clear_cache, abbreviation)
		# A download writes a real file, which the rollback would leave on disk.
		self.addCleanup(doc.remove_text_file)
		return doc, enqueue

	def private_file(self, name, content, is_private=1):
		file = frappe.get_doc(
			{"doctype": "File", "file_name": name, "content": content, "is_private": is_private}
		).insert(ignore_permissions=True)
		self.addCleanup(frappe.delete_doc, "File", file.name, force=True, ignore_permissions=True)
		return file.file_url

	def test_a_free_translation_queues_its_download_on_insert(self):
		doc, enqueue = self.free_translation()
		self.assertEqual(doc.status, "Downloading")
		self.assertEqual(enqueue.call_args.args[2], "download_text")
		self.assertTrue(enqueue.call_args.kwargs["enqueue_after_commit"])

	def test_flags_skip_download_seeds_it_with_no_text_and_queues_nothing(self):
		frappe.delete_doc("Cit Bible Translation", "_TSK", force=True, ignore_missing=True)
		self.addCleanup(scripture.clear_cache, "_TSK")
		doc = frappe.get_doc(
			{
				"doctype": "Cit Bible Translation",
				"abbreviation": "_TSK",
				"translation": "_Test Skipped Version",
				"source": scripture.FREE_USE_BIBLE_API,
				"source_id": "_TEST",
			}
		)
		doc.flags.skip_download = True
		with patch("frappe.enqueue_doc") as enqueue:
			doc.insert(ignore_permissions=True)
		self.assertEqual(doc.status, "No Text")
		enqueue.assert_not_called()

	def test_a_download_attaches_a_private_file_and_fills_in_the_details(self):
		doc, _enqueue = self.free_translation()
		data = free_use_bible([("GEN", "Genesis", 1, CHAPTER)])
		data["translation"].update(
			languageEnglishName="English", textDirection="rtl", licenseUrl="https://example.com/license"
		)
		with patch.object(scripture, "download_free_use_bible", return_value=data):
			doc.download_text()

		doc.reload()
		self.assertEqual((doc.status, doc.verse_count, doc.language), ("Ready", 1, "English"))
		self.assertEqual((doc.text_direction, doc.license_url), ("rtl", "https://example.com/license"))
		self.assertTrue(frappe.db.get_value("File", {"file_url": doc.text_file}, "is_private"))
		self.assertEqual(scripture.get_chapter("GEN", 1, doc.name), CHAPTER)

	def test_downloading_again_replaces_the_file(self):
		doc, _enqueue = self.free_translation()
		for text in ("First.", "Second."):
			chapter = [{"type": "verse", "number": 1, "text": text}]
			with patch.object(
				scripture,
				"download_free_use_bible",
				return_value=free_use_bible([("GEN", "Genesis", 1, chapter)]),
			):
				doc.download_text()
		files = frappe.get_all(
			"File", filters={"attached_to_name": doc.name, "attached_to_field": "text_file"}
		)
		self.assertEqual(len(files), 1)
		self.assertEqual(scripture.get_passage_text("Genesis 1:1", doc.name), "Second.")

	def shipped_translation(self):
		"""A free translation of the KJV, whose text the app ships."""
		frappe.delete_doc("Cit Bible Translation", "_TSH", force=True, ignore_missing=True)
		with patch("frappe.enqueue_doc") as enqueue:
			doc = frappe.get_doc(
				{
					"doctype": "Cit Bible Translation",
					"abbreviation": "_TSH",
					"translation": "_Test Shipped Version",
					"source": scripture.FREE_USE_BIBLE_API,
					"source_id": "eng_kjv",
				}
			).insert(ignore_permissions=True)
		self.addCleanup(doc.remove_text_file)
		return doc, enqueue

	def test_a_shipped_text_is_read_from_the_app_without_a_download_or_a_file(self):
		with patch.object(scripture, "download_free_use_bible") as download:
			doc, enqueue = self.shipped_translation()
		download.assert_not_called()
		enqueue.assert_not_called()
		self.assertEqual((doc.status, doc.text_file, doc.verse_count), ("Ready", None, 31102))
		self.assertEqual(doc.website, "https://ebible.org/Scriptures/details.php?id=eng-kjv2006")
		self.assertTrue(
			scripture.get_passage_text("John 3:16", doc.name).startswith("For God so loved the world")
		)
		shipped_key = f"bible_text:{scripture.get_shipped_text_hash('eng_kjv')}"
		self.assertEqual(scripture.get_cache_key(doc.name), (shipped_key, "eng_kjv"))

	def test_download_again_fetches_the_api_copy_of_a_shipped_text(self):
		doc, _enqueue = self.shipped_translation()
		with patch("frappe.enqueue_doc") as enqueue:
			doc.download_again()
		self.assertTrue(enqueue.call_args.kwargs["from_api"])

		data = free_use_bible([("GEN", "Genesis", 1, CHAPTER)])
		with patch.object(scripture, "download_free_use_bible", return_value=data):
			doc.download_text(from_api=True)
		doc.reload()
		self.assertTrue(doc.text_file)
		self.assertEqual(scripture.get_chapter("GEN", 1, doc.name), CHAPTER)
		self.assertEqual(scripture.get_cache_key(doc.name), (f"bible_text:{doc.name}", None))

	def test_using_the_shipped_text_deletes_the_sites_copy(self):
		"""What the patch use_shipped_bible_texts does to a site that downloaded the KJV."""
		doc, _enqueue = self.shipped_translation()
		data = free_use_bible([("GEN", "Genesis", 1, CHAPTER)])
		with patch.object(scripture, "download_free_use_bible", return_value=data):
			doc.download_text(from_api=True)
		doc.reload()
		file = frappe.db.get_value("File", {"file_url": doc.text_file}, "name")

		doc.use_shipped_text()

		self.assertFalse(frappe.db.exists("File", file))
		self.assertEqual(
			frappe.db.get_value("Cit Bible Translation", doc.name, ["status", "text_file", "verse_count"]),
			("Ready", None, 31102),
		)
		verses = [item for item in scripture.get_chapter("GEN", 1, doc.name) if item["type"] == "verse"]
		self.assertEqual(len(verses), 31)

	def test_the_patch_drops_old_site_keys_and_uses_shipped_texts(self):
		shipped, _enqueue = self.shipped_translation()
		free, _enqueue = self.free_translation()
		for name in (shipped.name, free.name):
			frappe.cache.hset(f"bible_text:{name}", "books", [])

		with patch.object(CitBibleTranslation, "use_shipped_text", autospec=True) as use_shipped_text:
			use_shipped_bible_texts.execute()

		self.assertFalse(frappe.cache.exists(f"bible_text:{shipped.name}"))
		self.assertFalse(frappe.cache.exists(f"bible_text:{free.name}"))
		names = {call.args[0].name for call in use_shipped_text.call_args_list}
		self.assertIn(shipped.name, names)
		self.assertNotIn(free.name, names)

	def downloaded_translation(self, text):
		"""A free translation with a file of its own, which holds this text of Genesis 1:1."""
		doc, _enqueue = self.free_translation()
		with patch.object(scripture, "download_free_use_bible", return_value=genesis(text)):
			doc.download_text()
		return doc

	def run_patch(self, name, **answer):
		"""Run the patch, then the jobs that it queued for this translation, with this answer from the API.

		The other jobs don't run: a translation of the site itself would lose its file for good.
		"""
		with patch("frappe.enqueue_doc") as enqueue:
			download_bible_texts_again.execute()
		jobs = [call for call in enqueue.call_args_list if call.args[1] == name]
		with patch.object(scripture, "download_free_use_bible", **answer):
			for job in jobs:
				doctype, _name, method = job.args
				getattr(frappe.get_doc(doctype, name), method)(from_api=job.kwargs["from_api"])
		return len(jobs)

	def read_from_file(self, name):
		"""Genesis 1:1 as a reader gets it when nothing is cached."""
		scripture.clear_cache(name)
		return scripture.get_passage_text("Genesis 1:1", name)

	def test_the_patch_gets_a_new_text_and_the_old_one_is_read_until_then(self):
		doc = self.downloaded_translation("He said,Come.")

		def download(source_id):
			self.assertEqual(self.read_from_file(doc.name), "He said,Come.")
			return genesis("He said, Come.")

		self.assertEqual(self.run_patch(doc.name, side_effect=download), 1)
		self.assertEqual(self.read_from_file(doc.name), "He said, Come.")

	def test_running_the_patch_again_leaves_one_file(self):
		"""The second download is the same text, for which Frappe keeps one file on the disk."""
		doc = self.downloaded_translation("He said,Come.")
		for _run in range(2):
			self.run_patch(doc.name, return_value=genesis("He said, Come."))
		self.assertEqual(self.read_from_file(doc.name), "He said, Come.")
		self.assertEqual(frappe.db.count("File", {"attached_to_name": doc.name}), 1)

	def test_the_old_text_stays_when_the_patch_cannot_download_a_new_one(self):
		doc = self.downloaded_translation("He said,Come.")
		self.run_patch(doc.name, side_effect=requests.ConnectionError)
		self.assertTrue(pop_logs("Error Log", {"reference_name": doc.name}))
		self.assertEqual(self.read_from_file(doc.name), "He said,Come.")

	def test_the_old_text_stays_when_the_new_file_cannot_be_saved(self):
		doc = self.downloaded_translation("He said,Come.")
		with (
			patch.object(File, "check_max_file_size", side_effect=frappe.ValidationError),
			self.assertRaises(frappe.ValidationError),
		):
			self.run_patch(doc.name, return_value=genesis("He said, Come."))
		self.assertEqual(self.read_from_file(doc.name), "He said,Come.")

	def test_the_patch_downloads_the_api_copy_of_a_shipped_text(self):
		"""A site has that copy because somebody clicked Download Again."""
		doc, _enqueue = self.shipped_translation()
		self.assertFalse(self.run_patch(doc.name))
		with patch.object(scripture, "download_free_use_bible", return_value=genesis("He said,Come.")):
			doc.download_text(from_api=True)
		self.run_patch(doc.name, return_value=genesis("He said, Come."))
		self.assertEqual(self.read_from_file(doc.name), "He said, Come.")

	def test_the_patch_leaves_an_import_alone(self):
		url = self.private_file("_test_own.csv", "book,chapter,verse,text\nGEN,1,1,Come\n")
		doc = self.imported_translation(url)
		self.assertFalse(self.run_patch(doc.name))
		self.assertEqual(self.read_from_file(doc.name), "Come")

	def test_a_failed_download_is_marked_and_logged(self):
		doc, _enqueue = self.free_translation()
		with patch.object(scripture, "download_free_use_bible", side_effect=requests.ConnectionError):
			doc.download_text()
		self.assertEqual(frappe.db.get_value("Cit Bible Translation", doc.name, "status"), "Failed")
		self.assertTrue(pop_logs("Error Log", {"reference_name": doc.name}))

	def test_a_queued_download_leaves_a_translation_switched_to_import_alone(self):
		doc, _enqueue = self.free_translation()
		frappe.db.set_value("Cit Bible Translation", doc.name, "source", "User Import")
		with patch.object(scripture, "download_free_use_bible") as download:
			frappe.get_doc("Cit Bible Translation", doc.name).download_text()
		download.assert_not_called()

	def test_download_again_needs_write_permission_and_a_free_translation(self):
		doc, _enqueue = self.free_translation()
		frappe.set_user(ensure_user("_test_translation_reader@example.com", "_Test Reader"))
		with self.assertRaises(frappe.PermissionError):
			frappe.get_doc("Cit Bible Translation", doc.name).download_again()
		frappe.set_user("Administrator")
		frappe.db.set_value("Cit Bible Translation", doc.name, "source", "User Import")
		with self.assertRaisesRegex(frappe.ValidationError, "Free Use Bible API"):
			frappe.get_doc("Cit Bible Translation", doc.name).download_again()

	def test_download_again_reads_the_saved_translation(self):
		"""The form sends its own copy. One sent as Free Use must not lock an import in Downloading."""
		url = self.private_file("_test_saved.csv", "book,chapter,verse,text\nJHN,3,16,For God\n")
		copy = self.imported_translation(url).as_dict()
		copy.update(source=scripture.FREE_USE_BIBLE_API, source_id="_TEST")

		with patch("frappe.enqueue_doc") as enqueue:
			with self.assertRaisesRegex(frappe.ValidationError, "Free Use Bible API"):
				self.call_from_form("POST", docs=frappe.as_json(copy))

		enqueue.assert_not_called()
		self.assertEqual(frappe.db.get_value("Cit Bible Translation", copy.name, "status"), "Ready")

	def test_download_again_takes_a_post(self):
		"""Frappe checks the CSRF token only on a POST, and a GET from another site carries the session."""
		doc, _enqueue = self.free_translation()
		frappe.db.set_value("Cit Bible Translation", doc.name, "status", "Failed")

		with patch("frappe.enqueue_doc") as enqueue, self.assertRaises(frappe.PermissionError):
			self.call_from_form("GET", dt=doc.doctype, dn=doc.name)

		enqueue.assert_not_called()
		self.assertEqual(frappe.db.get_value("Cit Bible Translation", doc.name, "status"), "Failed")

	def call_from_form(self, http_method, **document):
		"""Run Download Again as the form's button does, through `run_doc_method`."""
		with patch.object(frappe.local, "request", frappe._dict(method=http_method), create=True):
			run_doc_method("download_again", **document)

	def test_an_import_is_read_on_save(self):
		url = self.private_file(
			"_test_import.csv", "book,chapter,verse,text\nJHN,3,16,For God\nJHN,3,17,For God did not\n"
		)
		doc = self.imported_translation(url)
		self.assertEqual((doc.status, doc.verse_count), ("Ready", 2))

	def test_an_import_reads_both_files_of_the_api(self):
		"""In complete.json a verse has its parts, in complete.simple.json it is one text."""
		parts = ["Jesus saith unto him,", of_jesus("I am the way.")]
		verse = {"type": "verse", "number": 6}
		for data, text in (
			(published_bible([{**verse, "content": parts}]), "Jesus saith unto him, I am the way."),
			(free_use_bible([("JHN", "John", 14, [{**verse, "text": "I am the way."}])]), "I am the way."),
		):
			doc = self.imported_translation(self.private_file("_test_api.json", frappe.as_json(data)))
			self.assertEqual(scripture.get_passage_text("John 14:6", doc.name), text)

	def test_an_import_refuses_a_json_file_of_another_kind(self):
		for chapter in (["In the beginning"], {"chapter": 1}, {"chapter": {"number": 1, "content": ["In"]}}):
			data = {"books": [{"id": "GEN", "chapters": [chapter]}]}
			url = self.private_file("_test_other.json", frappe.as_json(data))
			with (
				self.subTest(chapter=chapter),
				self.assertRaisesRegex(frappe.ValidationError, "Could not read"),
			):
				self.imported_translation(url)

	def test_an_import_needs_a_private_file_holding_verses(self):
		public = self.private_file("_test_public.csv", "book,chapter,verse,text\nJHN,3,16,x\n", is_private=0)
		with self.assertRaisesRegex(frappe.ValidationError, "private"):
			self.imported_translation(public)
		empty = self.private_file("_test_empty.csv", "book,chapter,verse,text\n")
		with self.assertRaisesRegex(frappe.ValidationError, "no verses"):
			self.imported_translation(empty)

	def test_an_import_without_its_file_waits_for_one(self):
		self.assertEqual(self.imported_translation(None).status, "No Text")

	def test_a_free_translation_needs_its_id(self):
		with self.assertRaisesRegex(frappe.ValidationError, "Free Use Bible API ID"):
			frappe.get_doc(
				{
					"doctype": "Cit Bible Translation",
					"abbreviation": "_TNI",
					"translation": "_Test No Id Version",
					"source": scripture.FREE_USE_BIBLE_API,
				}
			).insert(ignore_permissions=True)

	def imported_translation(self, text_file):
		frappe.delete_doc("Cit Bible Translation", "_TUI", force=True, ignore_missing=True)
		self.addCleanup(scripture.clear_cache, "_TUI")
		return frappe.get_doc(
			{
				"doctype": "Cit Bible Translation",
				"abbreviation": "_TUI",
				"translation": "_Test Imported Version",
				"source": "User Import",
				"text_file": text_file,
			}
		).insert(ignore_permissions=True)


def genesis(text):
	"""A Free Use Bible API text that holds only Genesis 1:1."""
	return free_use_bible([("GEN", "Genesis", 1, [{"type": "verse", "number": 1, "text": text}])])
