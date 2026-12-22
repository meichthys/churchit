# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Each churchit DocType and module has a "Cit " name and an English label in translations/en.csv."""

import csv
import json
import os

import frappe
from babel.messages.pofile import read_po
from frappe import _
from frappe.tests.utils import FrappeTestCase

from churchit.cit_people.connected_sites import SCOPE_TITLES

APP_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
PREFIX = "Cit "


def read_labels() -> list[tuple[str, str]]:
	with open(os.path.join(APP_DIR, "translations", "en.csv"), newline="", encoding="utf-8") as handle:
		return [(row[0], row[1]) for row in csv.reader(handle)]


def read_module_names() -> list[str]:
	with open(os.path.join(APP_DIR, "modules.txt"), encoding="utf-8") as handle:
		return [line.strip() for line in handle if line.strip()]


def read_doctype_names() -> list[str]:
	"""Names in the DocType JSON files of every module folder."""
	names = []
	for folder, _folders, files in os.walk(APP_DIR):
		if os.path.basename(os.path.dirname(folder)) != "doctype":
			continue
		for filename in files:
			if filename.endswith(".json"):
				with open(os.path.join(folder, filename), encoding="utf-8") as handle:
					data = json.load(handle)
				if data.get("doctype") == "DocType":
					names.append(data["name"])
	return names


class TestDoctypeLabels(FrappeTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		frappe.clear_cache()
		cls.labels = read_labels()
		cls.keys = [key for key, _label in cls.labels]

	def test_every_doctype_has_the_prefix_and_one_label(self):
		names = read_doctype_names()

		self.assertTrue(names)
		for name in names:
			with self.subTest(name):
				self.assertTrue(name.startswith(PREFIX), f"{name} needs the {PREFIX!r} prefix")
				self.assertEqual(self.keys.count(name), 1, f"{name} needs exactly one row in en.csv")

	def test_every_module_has_the_prefix_and_one_label(self):
		for name in read_module_names():
			with self.subTest(name):
				self.assertTrue(name.startswith(PREFIX), f"{name} needs the {PREFIX!r} prefix")
				self.assertEqual(self.keys.count(name), 1, f"{name} needs exactly one row in en.csv")

	def test_en_csv_has_only_churchit_names(self):
		# The scope titles are msgids no other app uses, and only en.csv can give them English text.
		own = set(read_doctype_names()) | set(read_module_names()) | set(SCOPE_TITLES)

		self.assertEqual(sorted(set(self.keys) - own), [], "Unprefixed or unknown rows relabel other apps")

	def test_labels_are_plain_and_unique(self):
		labels = [label for _key, label in self.labels]

		self.assertTrue(all(labels), "A label is empty")
		self.assertEqual(len(labels), len(set(labels)), "Two names share one label")
		for label in labels:
			self.assertFalse(label.startswith(PREFIX), f"{label} keeps the prefix")

	def test_every_locale_translates_every_doctype_name(self):
		names = read_doctype_names()
		locale_dir = os.path.join(APP_DIR, "locale")

		for filename in sorted(os.listdir(locale_dir)):
			if not filename.endswith(".po"):
				continue
			with open(os.path.join(locale_dir, filename), "rb") as handle:
				catalog = read_po(handle)
			for name in names:
				message = catalog.get(name)
				with self.subTest(locale=filename, name=name):
					self.assertTrue(message and message.string, f"{filename} has no translation for {name}")

	def test_english_shows_the_label(self):
		# Names held in a dict, so that the string extractor does not add test-only msgids to the catalogs.
		labels = {"Cit Person": "Person", "Cit Event": "Church Event"}
		for name, label in labels.items():
			self.assertEqual(_(name, lang="en"), label)
