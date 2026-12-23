# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

import gzip
import json
import re
import tempfile
import unicodedata
from pathlib import Path
from unittest.mock import MagicMock, patch

import frappe
from frappe.tests.utils import FrappeTestCase

from churchit import scripture
from churchit.tests.helpers import ensure_root_church, ensure_user, make_translation

JOHN = [
	("JHN", 3, 16, "For God so loved the world."),
	("John", 3, 17, "For God did not send His Son to condemn the world."),
	("JHN", 4, 1, "Now Jesus learned that the Pharisees had heard."),
]
PSALM = [("Psalms", 23, 1, "The LORD is my shepherd;\nI shall not want.")]


class TestReferences(FrappeTestCase):
	def test_typed_references_are_tidied_for_storage(self):
		self.assertEqual(scripture.format_reference("rom 8:28-30;ps 23"), "Romans 8:28-30; Psalms 23")
		self.assertEqual(scripture.format_reference("jn 3:16,18"), "John 3:16; John 3:18")
		self.assertEqual(scripture.format_reference("Jude 1:3"), "Jude 3")
		self.assertEqual(scripture.format_reference("Psalms 23:1 - Psalms 23:6 (KJV)"), "Psalms 23:1-6")
		self.assertIsNone(scripture.format_reference(None))
		self.assertEqual(scripture.format_reference(""), "")

	def test_a_whole_chapter_or_book_is_kept_short_not_expanded_into_verses(self):
		"""pythonbible's own formatter writes "Psalms 23:1-6"; what the user typed stays a chapter."""
		self.assertEqual(scripture.format_reference("Ps 23"), "Psalms 23")
		self.assertEqual(scripture.format_reference("Gen 1-2"), "Genesis 1-2")
		self.assertEqual(scripture.format_reference("Genesis - Exodus"), "Genesis - Exodus")
		self.assertEqual(scripture.format_reference("Jude"), "Jude")

	def test_several_passages_keep_the_order_they_were_typed_in(self):
		"""pythonbible's formatter sorts multiple passages into Bible order; this does not."""
		self.assertEqual(scripture.format_reference("jn 3:16; gen 1:1"), "John 3:16; Genesis 1:1")
		self.assertEqual(scripture.format_reference("eph 2:8-9;rom 3:23"), "Ephesians 2:8-9; Romans 3:23")

	def test_unknown_and_deuterocanonical_passages_are_refused(self):
		for text in ("not a verse", "John 30:1", "Tobit 1:1"):
			with self.assertRaises(frappe.ValidationError, msg=text):
				scripture.parse_reference(text)

	def test_a_passage_not_in_the_bible_is_refused_with_the_reason(self):
		"""pythonbible drops what it cannot read, so these used to be saved without the bad part."""
		for text, reason in (
			("Matthew 28:20; Mark 16:21", "Mark 16 has 20 verses."),
			("John 3:16, 99", "John 3 has 36 verses."),
			("John 20-25", "John has 21 chapters."),
			("Jude 5:1", "Jude has only one chapter."),
			("Psalm 151", "Psalms has 150 chapters."),
		):
			with self.assertRaises(frappe.ValidationError, msg=text) as raised:
				scripture.format_reference(text)
			self.assertIn(reason, str(raised.exception))

	def test_text_that_is_not_a_reference_is_named(self):
		for text, unread in (
			("Jn 3:16 blah", "blah"),
			("John 3:16 Hezekiah 2", "Hezekiah 2"),
			("<b>x</b> John 3:16", "&lt;b&gt;"),
		):
			with self.assertRaises(frappe.ValidationError, msg=text) as raised:
				scripture.format_reference(text)
			self.assertIn(unread, str(raised.exception))

	def test_any_dash_and_a_translation_in_brackets_are_read(self):
		en_dash = unicodedata.lookup("EN DASH")
		self.assertEqual(scripture.format_reference(f"John 3:16{en_dash}18"), "John 3:16-18")
		self.assertEqual(scripture.format_reference("John 3:16 (NIV); I John 4:8"), "John 3:16; 1 John 4:8")

	def test_a_reference_is_checked_without_raising(self):
		self.assertEqual(scripture.check_reference("jn 3:16; ps 23"), {"reference": "John 3:16; Psalms 23"})
		self.assertIn("Mark 16 has 20 verses.", scripture.check_reference("Mark 16:21")["problem"])

	def test_a_problem_comes_as_plain_text_and_as_html(self):
		result = scripture.check_reference("Mark 16:21")

		self.assertNotIn("<", result["problem"])
		self.assertIn("<", result["problem_html"])
		self.assertEqual(result["problem"], frappe.utils.strip_html(result["problem_html"]))

	def test_the_outline_has_every_book_with_its_names_and_verse_counts(self):
		outline = {book["title"]: book for book in scripture.get_reference_outline()}

		self.assertEqual(len(outline), 66)
		self.assertEqual(len(outline["John"]["verses"]), 21)
		self.assertEqual(outline["John"]["verses"][2], 36)
		self.assertIn("1 Jn", outline["1 John"]["names"])

	def test_every_reference_field_exists(self):
		"""The desk gives these fields suggestions; a renamed one would silently lose them."""
		for doctype, fieldnames in scripture.REFERENCE_FIELDS.items():
			for fieldname in fieldnames:
				field = frappe.get_meta(doctype).get_field(fieldname)
				self.assertIn(
					getattr(field, "fieldtype", None), ("Data", "Small Text"), f"{doctype}.{fieldname}"
				)

	def test_verses_are_grouped_by_chapter_in_reading_order(self):
		self.assertEqual(
			scripture.get_verses_by_chapter("John 3:35-4:2"),
			{("JHN", 3): [35, 36], ("JHN", 4): [1, 2]},
		)


class TestTextFiles(FrappeTestCase):
	def test_csv_names_books_by_id_or_by_name(self):
		books = scripture._from_csv("Book,Chapter,Verse,Text\nJHN,3,16,For God\n1 Cor,13,4,Love is patient\n")
		self.assertEqual((books["JHN"]["name"], books["1CO"]["name"]), ("John", "1 Corinthians"))
		self.assertEqual(
			books["1CO"]["chapters"][13], [{"type": "verse", "number": 4, "text": "Love is patient"}]
		)
		self.assertEqual(scripture.count_verses(books), 2)

	def test_csv_needs_its_columns_whole_rows_and_known_books(self):
		with self.assertRaisesRegex(frappe.ValidationError, "needs the columns"):
			scripture._from_csv("book,text\nJHN,x\n")
		with self.assertRaisesRegex(frappe.ValidationError, "Line 3"):
			scripture._from_csv("book,chapter,verse,text\nJHN,3,16,x\nJHN,three,17,y\n")
		with self.assertRaisesRegex(frappe.ValidationError, "Hezekiah"):
			scripture._from_csv("book,chapter,verse,text\nHezekiah,1,1,x\n")

	def test_free_use_json_keeps_each_chapter_as_published(self):
		content = [{"type": "heading", "text": "The Creation"}, {"type": "verse", "number": 1, "text": "In"}]
		books = scripture.from_free_use_json(free_use_bible([("GEN", "Genesis", 1, content)]))
		self.assertEqual(books, {"GEN": {"name": "Genesis", "chapters": {1: content}}})

	def test_free_use_json_drops_the_paragraph_mark_of_a_verse(self):
		content = [{"type": "verse", "number": 16, "text": "¶ For God so loved the world"}]
		books = scripture.from_free_use_json(free_use_bible([("JHN", "John", 3, content)]))
		self.assertEqual(books["JHN"]["chapters"][3][0]["text"], "For God so loved the world")

	def test_a_download_leaves_out_the_audio(self):
		data = published_bible([])
		data["books"][0]["chapters"][0].update(thisChapterAudioLinks={"a": "x"}, thisChapterAudioTimings={})
		response = MagicMock(json=MagicMock(return_value=data))
		with patch("churchit.scripture.requests.get", return_value=response) as get:
			chapter = scripture.download_free_use_bible("BSB")["books"][0]["chapters"][0]
		self.assertEqual(get.call_args.args[0], f"{scripture.FREE_USE_BIBLE_API_URL}/BSB/complete.json")
		self.assertNotIn("thisChapterAudioLinks", chapter)
		self.assertNotIn("thisChapterAudioTimings", chapter)

	def test_site_config_may_name_a_self_hosted_api(self):
		response = MagicMock(json=MagicMock(return_value=free_use_bible([])))
		with (
			patch.dict(frappe.conf, {"free_use_bible_api_url": "https://bible.example.org/api/"}),
			patch("churchit.scripture.requests.get", return_value=response) as get,
		):
			scripture.download_free_use_bible("BSB")
		self.assertEqual(get.call_args.args[0], "https://bible.example.org/api/BSB/complete.json")


class TestJoiningParts(FrappeTestCase):
	"""The API publishes a verse in parts, and trims the spaces that stood between them."""

	def download(self, *verses, footnotes=()):
		"""What a download makes of a chapter whose verses have these parts."""
		content = [
			{"type": "verse", "number": number, "content": list(parts)}
			for number, parts in enumerate(verses, 1)
		]
		response = MagicMock(json=MagicMock(return_value=published_bible(content, footnotes)))
		with patch("churchit.scripture.requests.get", return_value=response):
			data = scripture.download_free_use_bible("_TEST")
		return data["books"][0]["chapters"][0]["chapter"]["content"]

	def assert_joined(self, *verses):
		"""Each verse is its parts and the text that they make. Together they show how the text writes its signs."""
		joined = self.download(*(parts for parts, _text in verses))
		self.assertEqual([verse["text"] for verse in joined], [text for _parts, text in verses])

	def test_words_of_jesus_stand_apart_from_the_words_around_them(self):
		self.assert_joined(
			(["Jesus saith unto him,", of_jesus("I am the way.")], "Jesus saith unto him, I am the way."),
			([of_jesus("Follow me."), "And he arose, and went."], "Follow me. And he arose, and went."),
			([of_jesus("Go"), "said he", of_jesus("home.")], "Go said he home."),
		)

	def test_a_sign_stays_at_its_word(self):
		self.assert_joined(
			(["The man said, “I am (he)”, and he left."], "The man said, “I am (he)”, and he left."),
			(["He said, “", of_jesus("Rise"), ", and walk”; and"], "He said, “Rise, and walk”; and"),
			(["He said,", "“", of_jesus("Rise."), "”", "And he rose"], "He said, “Rise.” And he rose"),
			(["The Salt Sea", NOTE, "(the valley", NOTE, ")"], "The Salt Sea (the valley)"),
		)

	def test_an_apostrophe_in_a_word_closes_no_quotation(self):
		for sign in ("'", "\u2019"):
			with self.subTest(sign=sign):
				self.assert_joined(
					([f"The LORD{sign}s hand isn{sign}t short"], f"The LORD{sign}s hand isn{sign}t short"),
					([of_jesus(f"Rise{sign}"), "said he"], f"Rise{sign} said he"),
				)

	def test_a_number_says_nothing_about_a_sign(self):
		self.assert_joined(
			(["At 9:30 and 10:45 he said: Come"], "At 9:30 and 10:45 he said: Come"),
			(["He began:", of_jesus("Hear.")], "He began: Hear."),
		)

	def test_each_language_has_its_own_signs(self):
		"""“ closes a quotation in Serbian, a semicolon stands apart in French, and Chinese has no spaces."""
		self.assert_joined(
			(["И рече: „Дођи за мном“ и оде"], "И рече: „Дођи за мном“ и оде"),
			(["И рече: „", of_jesus("Дођи"), "“", "и оде"], "И рече: „Дођи“ и оде"),
		)
		self.assert_joined(
			(["Il dit : « Viens ; suis-moi »"], "Il dit : « Viens ; suis-moi »"),
			(["ce lieu Béthel", NOTE, "; mais"], "ce lieu Béthel ; mais"),
		)
		self.assert_joined(
			(["起初神创造天地。神说“要有光”。就有了光"], "起初神创造天地。神说“要有光”。就有了光"),
			(["耶稣说", of_jesus("“我就是道路”"), "。他就", NOTE, "去了"], "耶稣说“我就是道路”。他就去了"),
		)

	def test_a_dash_stands_as_it_does_elsewhere_in_the_text(self):
		dash = unicodedata.lookup("EM DASH")
		self.assert_joined(
			([f"the way{dash}and the life"], f"the way{dash}and the life"),
			([of_jesus("the way"), f"{dash}he said"], f"the way{dash}he said"),
		)
		self.assert_joined(
			([f"the way {dash} and the life"], f"the way {dash} and the life"),
			([of_jesus("the way"), f"{dash} he said"], f"the way {dash} he said"),
		)

	def test_a_space_that_a_part_brings_is_kept_and_not_doubled(self):
		self.assert_joined(
			(["He said, ", of_jesus("Come."), " And he came"], "He said, Come. And he came"),
		)

	def test_a_line_begins_at_a_line_break_and_where_the_indent_changes(self):
		self.assert_joined(
			(
				["He said,", poem(1, "Awake, my soul"), poem(2, "and sing"), "Selah"],
				"He said,\nAwake, my soul\nand sing\nSelah",
			),
			(
				[poem(1, "Awake"), NOTE, poem(1, ", my soul"), LINE, poem(1, "and sing")],
				"Awake, my soul\nand sing",
			),
			([LINE, "First.", LINE, NOTE, "Second.", LINE], "First.\nSecond."),
		)

	def test_the_places_in_a_verse_count_as_the_api_counts_them(self):
		"""In UTF-16, so a letter outside the basic plane is two."""
		note = {"noteId": 7, "caller": "+", "text": "Or Rock", "reference": {"chapter": 1, "verse": 1}}
		verse = self.download(
			[
				"\U00010330,",
				of_jesus("Come,"),
				{"noteId": 7},
				of_jesus("all"),
				{"lineBreak": True, "paragraph": "p"},
				{"heading": "A Song"},
				poem(1, "sing"),
				LINE,
				{"noteId": 8},
			],
			footnotes=[note, {**note, "noteId": 8}],
		)[0]
		self.assertEqual(
			verse,
			{
				"type": "verse",
				"number": 1,
				"text": "\U00010330, Come, all\nsing",
				"footnotes": [
					{"noteId": 7, "offset": 9, "text": "Or Rock", "caller": "+"},
					{"noteId": 8, "offset": 18, "text": "Or Rock", "caller": "+"},
				],
				"headings": [{"offset": 14, "text": "A Song"}],
				"paragraphs": [{"offset": 14, "style": "p"}],
				"wordsOfJesus": [{"start": 4, "end": 13}],
				"poem": [{"start": 14, "end": 18, "level": 1}],
			},
		)

	def test_what_stands_between_the_verses_keeps_its_shape(self):
		data = published_bible(
			[
				{"type": "heading", "content": ["The Way", "to the Father"]},
				{"type": "line_break", "paragraph": "p"},
				{"type": "hebrew_subtitle", "content": ["A Psalm,", of_jesus("a Song")]},
			]
		)
		response = MagicMock(json=MagicMock(return_value=data))
		with patch("churchit.scripture.requests.get", return_value=response):
			chapter = scripture.download_free_use_bible("_TEST")["books"][0]["chapters"][0]["chapter"]
		self.assertEqual(
			chapter["content"],
			[
				{"type": "heading", "text": "The Way to the Father"},
				{"type": "line_break", "paragraph": "p"},
				{
					"type": "hebrew_subtitle",
					"text": "A Psalm, a Song",
					"footnotes": [],
					"wordsOfJesus": [{"start": 9, "end": 15}],
				},
			],
		)


class TestShippedText(FrappeTestCase):
	def test_no_word_of_the_kjv_runs_into_the_sign_before_it(self):
		books = scripture.from_free_use_json(scripture.read_shipped_text("eng_kjv"))
		verses = {
			(book, chapter, item["number"]): item["text"]
			for book, details in books.items()
			for chapter, content in details["chapters"].items()
			for item in content
			if item["type"] == "verse"
		}
		self.assertEqual(len(verses), 31102)
		self.assertEqual([key for key, text in verses.items() if re.search(r"[,;:.?!][^\W\d_]", text)], [])
		self.assertEqual(
			verses["JHN", 14, 6],
			"Jesus saith unto him, I am the way, the truth, and the life: no man cometh unto the Father, but by me.",
		)
		self.assertEqual(
			verses["MAT", 4, 4],
			"But he answered and said, It is written, Man shall not live by bread alone, but by every word that "
			"proceedeth out of the mouth of God.",
		)
		self.assertEqual(
			verses["LUK", 9, 59],
			"And he said unto another, Follow me. But he said, Lord, suffer me first to go and bury my father.",
		)

	def test_a_shipped_text_is_made_without_its_notes_and_the_time(self):
		"""A time in the file would make it another file each time that somebody makes it."""
		verse = {"type": "verse", "number": 1, "text": "In the beginning"}
		data = free_use_bible([("GEN", "Genesis", 1, [{**verse, "footnotes": [NOTE]}])])
		data["books"][0]["chapters"][0]["numberOfVerses"] = 1
		with (
			tempfile.TemporaryDirectory() as folder,
			patch("frappe.get_app_path", return_value=folder),
			patch.object(scripture, "download_free_use_bible", return_value=data),
		):
			scripture.write_shipped_text("_TEST")
			content = Path(folder, "_TEST.json.gz").read_bytes()

		time_in_header = content[4:8]
		self.assertEqual(time_in_header, bytes(4))
		self.assertEqual(
			json.loads(gzip.decompress(content)), free_use_bible([("GEN", "Genesis", 1, [verse])])
		)


class TestReading(FrappeTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.free = make_translation(cls, "_TSF", JOHN + PSALM, free=True)
		cls.imported = make_translation(cls, "_TSI", JOHN)

	def tearDown(self):
		frappe.set_user("Administrator")

	def test_books_and_chapters_come_from_the_text(self):
		self.assertEqual(
			scripture.get_books(self.free),
			[{"id": "JHN", "name": "John", "chapters": 2}, {"id": "PSA", "name": "Psalms", "chapters": 1}],
		)
		self.assertEqual([item["number"] for item in scripture.get_chapter("jhn", 3, self.free)], [16, 17])
		self.assertEqual(scripture.get_chapter("JHN", 99, self.free), [])

	def test_a_passage_spans_chapters_and_leaves_out_verses_the_text_lacks(self):
		passage = scripture.get_passage("John 3:16-4:1", self.free)
		self.assertEqual(
			[(section["chapter"], len(section["verses"])) for section in passage], [(3, 2), (4, 1)]
		)

	def test_passage_text_is_one_numbered_line(self):
		text = scripture.get_passage_text("John 3:16-4:1", self.free)

		self.assertTrue(text.startswith("16 For God so loved the world."))
		self.assertIn(" 1 ", f" {text}")

	def test_a_single_verse_has_no_number(self):
		self.assertEqual(
			scripture.get_passage_text("Psalms 23:1", self.free),
			"The LORD is my shepherd; I shall not want.",
		)

	def test_passage_text_stops_after_its_limit(self):
		with patch.object(scripture, "get_chapter", wraps=scripture.get_chapter) as get_chapter:
			text = scripture.get_passage_text("John 3:16-4:1", self.free, limit=20)

		self.assertEqual(text, "16 For God so loved the world. ...")
		self.assertEqual(get_chapter.call_count, 1)

	def test_a_preview_reads_the_translation_given(self):
		preview = scripture.get_reference_preview("jn 3:16", translation=self.free)

		self.assertEqual(preview.reference, f"John 3:16 ({self.free})")
		self.assertEqual(preview.text, "For God so loved the world.")
		self.assertIn("Mark 16 has 20 verses.", scripture.get_reference_preview("Mark 16:21")["problem"])

	def test_a_preview_of_a_church_the_reader_cannot_open_uses_their_own(self):
		church = ensure_root_church()
		original = frappe.db.get_value("Cit Church", church, "default_bible_translation")
		frappe.db.set_value("Cit Church", church, "default_bible_translation", self.free)
		self.addCleanup(frappe.db.set_value, "Cit Church", church, "default_bible_translation", original)

		self.assertEqual(
			scripture.get_reference_preview("jn 3:16", "_Test No Such Church").reference,
			f"John 3:16 ({self.free})",
		)

	def test_guests_read_only_free_texts(self):
		frappe.set_user("Guest")
		self.assertTrue(scripture.get_chapter("JHN", 3, self.free))
		with self.assertRaises(frappe.PermissionError):
			scripture.get_chapter("JHN", 3, self.imported)
		readable = [translation.name for translation in scripture.get_readable_translations()]
		self.assertIn(self.free, readable)
		self.assertNotIn(self.imported, readable)

	def test_members_read_their_churchs_imported_texts(self):
		frappe.set_user(ensure_user("_test_bible_reader@example.com", "_Test Reader"))
		self.assertTrue(scripture.get_chapter("JHN", 3, self.imported))

	def test_a_translation_without_its_text_cannot_be_read(self):
		original = frappe.db.get_value("Cit Bible Translation", self.free, "status")
		frappe.db.set_value("Cit Bible Translation", self.free, "status", "Downloading")
		self.addCleanup(frappe.db.set_value, "Cit Bible Translation", self.free, "status", original)
		self.assertFalse(scripture.is_readable(self.free))
		self.assertFalse(scripture.is_readable(None))
		with self.assertRaises(frappe.PermissionError):
			scripture.get_books(self.free)

	def test_saving_an_import_drops_its_cached_text(self):
		scripture.get_books(self.imported)
		self.assertIsNotNone(frappe.cache.hget(f"bible_text:{self.imported}", "books"))
		frappe.get_doc("Cit Bible Translation", self.imported).save(ignore_permissions=True)
		self.assertIsNone(frappe.cache.hget(f"bible_text:{self.imported}", "books"))

	def test_a_free_text_with_its_own_file_is_cached_for_its_site_and_expires(self):
		key = f"bible_text:{self.free}"
		self.assertEqual(scripture.get_cache_key(self.free), (key, None))
		self.assertEqual(scripture.get_cache_key(self.imported), (f"bible_text:{self.imported}", None))

		scripture.get_books(self.free)
		self.assertGreater(frappe.cache.ttl(frappe.cache.make_key(key)), 0)
		frappe.get_doc("Cit Bible Translation", self.free).save(ignore_permissions=True)
		self.assertFalse(frappe.cache.exists(key))

	def test_a_text_file_never_uses_the_shared_cache_even_with_the_shipped_hash(self):
		"""A forged File content_hash must not let a site write text under the bench-wide name."""
		shipped_hash = scripture.get_shipped_text_hash("eng_kjv")
		text_file = frappe.db.get_value("Cit Bible Translation", self.free, "text_file")
		file = frappe.db.get_value("File", {"file_url": text_file}, "name")
		original_hash = frappe.db.get_value("File", file, "content_hash")
		frappe.db.set_value("File", file, "content_hash", shipped_hash)
		frappe.db.set_value("Cit Bible Translation", self.free, "source_id", "eng_kjv")
		self.addCleanup(frappe.db.set_value, "File", file, "content_hash", original_hash)
		self.addCleanup(frappe.db.set_value, "Cit Bible Translation", self.free, "source_id", "_TEST")
		self.addCleanup(scripture.clear_cache, self.free)
		scripture.clear_cache(self.free)

		with (
			patch.object(frappe.cache, "hget", wraps=frappe.cache.hget) as hget,
			patch.object(frappe.cache, "hset", wraps=frappe.cache.hset) as hset,
		):
			text = scripture.get_passage_text("John 3:16", self.free)

		self.assertEqual(text, "For God so loved the world.")
		self.assertEqual(scripture.get_cache_key(self.free), (f"bible_text:{self.free}", None))
		calls = hget.call_args_list + hset.call_args_list
		self.assertTrue(calls)
		self.assertFalse([call for call in calls if call.kwargs.get("shared")])
		self.assertFalse([call for call in calls if shipped_hash in call.args[0]])

	def test_the_church_default_is_read_first_and_answers_for_no_translation(self):
		with patch.object(scripture, "get_default_translation", return_value=self.imported):
			self.assertEqual(scripture.get_readable_translations()[0].name, self.imported)
			self.assertEqual(scripture.get_chapter("JHN", 4, None)[0]["number"], 1)
		with patch.object(scripture, "get_default_translation", return_value=None):
			with self.assertRaisesRegex(frappe.ValidationError, "Default Bible Translation"):
				scripture.get_books()

	def test_a_named_church_answers_with_its_own_default(self):
		root = ensure_root_church()
		original = frappe.db.get_value("Cit Church", root, "default_bible_translation")
		frappe.db.set_value("Cit Church", root, "default_bible_translation", self.free)
		self.addCleanup(frappe.db.set_value, "Cit Church", root, "default_bible_translation", original)
		self.assertEqual(scripture.get_default_translation(root), self.free)

	def seeded_translation(self, abbreviation):
		"""A free translation inserted the way the setup wizard adds one: no text yet, no job queued."""
		doc = frappe.get_doc(
			{
				"doctype": "Cit Bible Translation",
				"abbreviation": abbreviation,
				"translation": f"{abbreviation} Test Version",
				"source": scripture.FREE_USE_BIBLE_API,
				"source_id": "_TEST",
			}
		)
		doc.flags.skip_download = True
		doc.insert(ignore_permissions=True)
		self.addCleanup(
			frappe.delete_doc, "Cit Bible Translation", doc.name, force=True, ignore_permissions=True
		)
		self.addCleanup(scripture.clear_cache, doc.name)
		return doc

	def test_a_seeded_translation_waits_with_no_text_until_someone_reads_it(self):
		doc = self.seeded_translation("_TLZ")
		self.assertEqual(doc.status, "No Text")

		content = [{"type": "verse", "number": 16, "text": "For God so loved the world."}]
		data = free_use_bible([("JHN", "John", 3, content)])
		with patch.object(scripture, "download_free_use_bible", return_value=data) as download:
			self.assertTrue(scripture.is_readable(doc.name))
		download.assert_called_once_with("_TEST")
		self.addCleanup(frappe.get_doc("Cit Bible Translation", doc.name).remove_text_file)

		self.assertEqual(frappe.db.get_value("Cit Bible Translation", doc.name, "status"), "Ready")
		self.assertEqual(scripture.get_chapter("JHN", 3, doc.name), content)

	def test_listing_translations_does_not_download_an_unread_one(self):
		doc = self.seeded_translation("_TLL")
		with patch.object(scripture, "download_free_use_bible") as download:
			names = [translation.name for translation in scripture.get_readable_translations()]
		download.assert_not_called()
		self.assertIn(doc.name, names)

	def test_a_translation_that_is_downloading_or_failed_is_not_offered(self):
		doc = self.seeded_translation("_TLF")
		for status in ("Downloading", "Failed"):
			frappe.db.set_value("Cit Bible Translation", doc.name, "status", status)
			names = [translation.name for translation in scripture.get_readable_translations()]
			self.assertNotIn(doc.name, names, status)


NOTE = {"noteId": 0}
LINE = {"lineBreak": True}


def of_jesus(text):
	return {"text": text, "wordsOfJesus": True}


def poem(level, text):
	return {"text": text, "poem": level}


def published_bible(content, footnotes=()):
	"""A Free Use Bible API complete.json of one chapter, whose verses still have their parts."""
	data = free_use_bible([("JHN", "John", 14, content)])
	data["books"][0]["chapters"][0]["chapter"]["footnotes"] = list(footnotes)
	return data


def free_use_bible(books):
	"""The text of a translation as we store it, holding (id, name, chapter, content) chapters."""
	return {
		"translation": {"id": "_TEST"},
		"books": [
			{"id": book, "name": name, "chapters": [{"chapter": {"number": number, "content": content}}]}
			for book, name, number, content in books
		],
	}
