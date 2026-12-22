# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Each translation in churchit/locale keeps the placeholders and markup of its English source.

Code fills a translated string with `.format()`, `__("...", [values])` or Jinja. A translation that
drops, renumbers or adds a `{0}` shows the wrong value or raises in that language only, and a broken
HTML tag or Jinja block breaks the page for those users. AGENTS.md "Translations" says how the files
are made.
"""

import io
import json
import os
import re
from collections import Counter

from babel.messages.pofile import read_po
from frappe.tests.utils import FrappeTestCase

from churchit.gettext_extractors import extract_form_tour, extract_print_format, extract_vue

LOCALE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "locale"))
KEPT = {
	"placeholder": re.compile(r"\{[A-Za-z0-9_]*\}|%(?:\([A-Za-z0-9_]+\))?[sd]"),
	"Jinja": re.compile(r"\{\{.*?\}\}|\{%.*?%\}", re.S),
	"HTML tag": re.compile(r"</?[A-Za-z][A-Za-z0-9]*"),
}


def po_files():
	return sorted(name for name in os.listdir(LOCALE_DIR) if name.endswith(".po"))


def get_differences(source: str, translation: str) -> list[str]:
	"""What *translation* loses or adds of the placeholders, Jinja and HTML tags in *source*."""
	return [
		f"{kind}: {sorted(Counter(pattern.findall(source)).elements())} became "
		f"{sorted(Counter(pattern.findall(translation)).elements())}"
		for kind, pattern in KEPT.items()
		if Counter(pattern.findall(source)) != Counter(pattern.findall(translation))
	]


class TestTranslations(FrappeTestCase):
	def test_the_app_ships_translations(self):
		self.assertTrue(os.path.exists(os.path.join(LOCALE_DIR, "main.pot")))
		self.assertTrue(po_files())

	def test_translations_keep_placeholders_and_markup(self):
		offenders = []
		for name in po_files():
			with open(os.path.join(LOCALE_DIR, name), "rb") as file:
				catalog = read_po(file)
			for message in catalog:
				if message.id and message.string:
					offenders.extend(
						f"{name}: {message.id[:80]!r}: {difference}"
						for difference in get_differences(message.id, message.string)
					)

		self.assertEqual(
			offenders, [], "Fix the translation so it keeps its source's placeholders and markup."
		)

	def test_a_dropped_placeholder_is_found(self):
		self.assertEqual(get_differences("{0} of {1}", "{1} de {0}"), [])
		self.assertTrue(get_differences("{0} belongs to {1}", "{0} pertenece"))
		self.assertTrue(get_differences("<b>{{ doc.name }}</b>", "<b>{{doc.name}}"))


def extracted(extractor, text: str) -> list[str]:
	return [
		message for _line, _function, message, _comments in extractor(io.BytesIO(text.encode()), [], [], {})
	]


class TestExtractors(FrappeTestCase):
	def test_a_print_format_gives_the_strings_of_its_jinja(self):
		print_format = {"doctype": "Print Format", "html": '<h1>{{ _("Collection Count Sheet") }}</h1>'}
		self.assertEqual(
			extracted(extract_print_format, json.dumps(print_format)), ["Collection Count Sheet"]
		)

	def test_other_json_and_an_empty_print_format_give_nothing(self):
		self.assertEqual(extracted(extract_print_format, json.dumps({"doctype": "Report", "html": "x"})), [])
		self.assertEqual(extracted(extract_print_format, json.dumps({"doctype": "Print Format"})), [])
		self.assertEqual(extracted(extract_print_format, json.dumps([{"doctype": "Print Format"}])), [])

	def test_a_form_tour_gives_its_titles_and_step_descriptions(self):
		tour = {
			"doctype": "Form Tour",
			"name": "Fund",
			"title": "Set Up a Fund",
			"steps": [{"title": "Fund", "description": "Name the <b>fund</b>."}],
		}
		self.assertEqual(
			extracted(extract_form_tour, json.dumps(tour)),
			["Set Up a Fund", "Fund", "Name the <b>fund</b>."],
		)

	def test_a_vue_call_over_several_lines_or_with_an_escaped_quote_is_read(self):
		vue = """
			<Button :label="__('I can\\'t this time')" />
			{{ __("Assigned by {0} through {1}", [
				item.assigned_by_name,
				item.group_name,
			]) }}
			const title = __(`Hello ${name}`);
		"""
		self.assertEqual(extracted(extract_vue, vue), ["I can't this time", "Assigned by {0} through {1}"])
