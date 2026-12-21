# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

r"""Rename churchit to the "Cit " names (issue #301): its doctypes, modules, Event records and fields.

The old and new names come from churchit/patches/v2_0/rename_map.py, which the rename patch reads too.
The script moves folders and files with `git mv` and rewrites each reference to an old name in Python,
JavaScript, TypeScript and Vue code, doctype and record JSON, Jinja templates, docs/*.py, and the code
spans and paths of Markdown. It also changes the word Function to Event in user-facing text: labels,
descriptions, messages and the text of templates. A string that only looks like an old name stays: a
label, a plain Select value, the name of another record, a role name or prose. EXCLUDED lists the paths
that other changes own.

Each rule matches an old name only, and no new name is an old name, so a second run changes nothing.

	python scripts/rename_to_cit.py                  # rewrite this checkout
	python scripts/rename_to_cit.py --check          # exit 1 when anything would change
	python scripts/rename_to_cit.py --root PATH --log DIR

Each changed record gets the same `modified` (STAMP, or --now), so that runs on different branches agree.

The bare field name `function` is also a JavaScript keyword and an English word, so the script renames
it only where it can tell the field, and lists each other use for a person to check (review.csv in
--log). The API names follow the doctype: a compound field name such as function_name or function_type
changes everywhere, in report filters, method parameters, response keys and template variables too, and
so do the member page function-sign-up, the ?function= parameter of a link and the naming series FUNC-
and FSU-. No rule can tell `function` of the church in a key, a variable or a helper name such as
make_function from the JavaScript keyword, so check a converted branch by hand for each line that this
lists:

	git grep -n -i -P 'functions?(?!\s*\*?\s*[\w$]*\s*\()' -- . ':!churchit/locale'

After a run, format the changed files with ruff and prettier.

It needs only the standard library and git.
"""

import argparse
import ast
import csv
import glob
import importlib.util
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tokenize
from collections import Counter, defaultdict

SCRIPT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MAP_PATH = "churchit/patches/v2_0/rename_map.py"
STAMP = "2026-12-03 02:01:55.636506"

# Other units own these, or they must keep the old names.
EXCLUDED = (
	"churchit/patches/v1_0/",
	"churchit/patches.txt",
	MAP_PATH,
	"scripts/rename_to_cit.py",
	"churchit/locale/",
	"churchit/public/manual/",
	"manual/",
	"README.md",
)
BINARY = (".webp", ".png", ".jpg", ".ico", ".woff2", ".svg", ".cho", ".lock", ".usr", ".gitkeep", ".po")
# Workspaces that docs/build_manuals.py writes from manual/: only their module changes here.
MANUAL_WORKSPACE = re.compile(r"/workspace/(manual:_[a-z_]+|help)/")
CODE_FILES = (".js", ".ts", ".vue", ".mjs")
TEMPLATE_FILES = (".html", ".zpl", ".xml")
FILE_SUFFIXES = ("_list", "_dashboard", "_calendar", "_tree", "_kanban")
# The files of a doctype or record folder named after it, which move with it.
MOVED_EXTENSIONS = (".py", ".js", ".json", ".md", ".css", ".html")
RECORD_FOLDERS = {
	"Report": "report",
	"Number Card": "number_card",
	"Notification": "notification",
	"Form Tour": "form_tour",
	"Onboarding Step": "onboarding_step",
}
# The keys of a record that can hold its own name, besides `name`.
RECORD_NAME_KEYS = {"Report": ("report_name",), "Form Tour": ("title",), "Number Card": ("label",)}


def scrub(name: str) -> str:
	return name.replace(" ", "_").replace("-", "_").lower()


def class_name(name: str) -> str:
	return name.replace(" ", "").replace("-", "")


def slug(name: str) -> str:
	return name.lower().replace(" ", "-")


def reverse_names(names: dict[str, str]) -> dict[str, str]:
	"""{new name or develop name: released name}, the names that the keep lists use.

	A doctype that develop named twice has its released name first in the map, then its develop name.
	"""
	released = {}
	for old, new in names.items():
		released.setdefault(new, old)
		if released[new] != old:
			released[old] = released[new]
	return released


def alternation(names) -> str:
	"""A regex that matches any of *names*, longest first, or nothing when there are none."""
	return "|".join(re.escape(name) for name in sorted(names, key=len, reverse=True)) or "(?!)"


# ---------------------------------------------------------------------------------------------- names


class Names:
	"""The old and new names, the folder, class and route forms of each, and the patterns that find them."""

	def __init__(self, rename_map):
		self.doctypes = dict(rename_map.DOCTYPES)
		self.modules = dict(rename_map.MODULES)
		self.records = {kind: dict(names) for kind, names in rename_map.RECORDS.items()}
		self.read_fields(rename_map.FIELDS)
		olds = set(self.doctypes) | set(self.modules) | {o for m in self.records.values() for o in m}
		news = set(self.doctypes.values()) | set(self.modules.values())
		news |= {n for m in self.records.values() for n in m.values()}
		assert not olds & news, f"a new name is also an old name: {sorted(olds & news)}"
		self.folders = {scrub(old): scrub(new) for old, new in self.doctypes.items()}
		self.module_folders = {scrub(old): scrub(new) for old, new in self.modules.items()}
		self.record_folders = {
			kind: {scrub(old): scrub(new) for old, new in names.items()}
			for kind, names in self.records.items()
		}
		self.classes = {class_name(old): class_name(new) for old, new in self.doctypes.items()}
		self.slugs = {slug(old): slug(new) for old, new in self.doctypes.items()}
		self.record_names = {old: new for names in self.records.values() for old, new in names.items()}
		self.folder_doctype = {scrub(old): old for old in self.doctypes}
		self.record_folders_by_path = {
			RECORD_FOLDERS[kind]: folders for kind, folders in self.record_folders.items()
		}
		self.compile()

	def read_fields(self, fields_by_new_doctype: dict) -> None:
		"""`fields`: old fieldname to new. `owners`: old fieldname to the doctypes, old and new, that have it."""
		old_names = defaultdict(set)
		for old, new in self.doctypes.items():
			old_names[new].add(old)
		self.fields, self.owners = {}, defaultdict(set)
		for new_doctype, renames in fields_by_new_doctype.items():
			for old, new in renames.items():
				assert self.fields.setdefault(old, new) == new, f"{old} has two new names"
				self.owners[old] |= {new_doctype, *old_names[new_doctype]}
		self.compound = {old: new for old, new in self.fields.items() if "_" in old}

	def fields_of(self, doctype: str | None) -> dict:
		"""The renamed fields of *doctype* (an old or a new name), old to new."""
		return {old: new for old, new in self.fields.items() if doctype in self.owners[old]}

	def compile(self) -> None:
		doctypes, folders = alternation(self.doctypes), alternation(self.folders)
		modules = alternation(set(self.module_folders) | set(self.module_folders.values()))
		self.quoted = re.compile(r"(?P<q>['\"])(?P<n>" + doctypes + r")(?P=q)")
		self.tab = re.compile(r"(?<![A-Za-z0-9_])tab(?P<n>" + doctypes + r")(?![\w-])")
		# module/doctype/folder, then the folder's own file and the controller class in a dotted path.
		self.doctype_path = re.compile(
			r"(?<![\w])(?P<m>" + modules + r")(?P<s>[./])doctype(?P=s)(?P<f>" + folders + r")"
			r"(?P<file>(?P=s)(?P<test>test_)?(?P=f)(?P<suffix>" + "|".join(FILE_SUFFIXES) + r")?"
			r"(?:\.(?P<cls>" + alternation(self.classes) + r")(?!\w))?)?(?![a-z0-9_])"
		)
		self.record_paths = {
			kind: re.compile(
				r"(?<![\w])(?P<m>" + modules + r")(?P<s>[./])" + RECORD_FOLDERS[kind] + r"(?P=s)"
				r"(?P<f>" + alternation(folders_of_kind) + r")(?P<file>(?P=s)(?P<test>test_)?(?P=f))?"
				r"(?![a-z0-9_])"
			)
			for kind, folders_of_kind in self.record_folders.items()
		}
		old_modules = alternation(self.module_folders)
		self.module_path = re.compile(r"churchit(?P<s>[./])(?P<m>" + old_modules + r")(?![a-z0-9_])")
		self.bare_module_path = re.compile(r"(?<![\w./-])(?P<m>" + old_modules + r")(?=[/.][A-Za-z_])")
		self.quoted_module_folder = re.compile(r"(?P<q>['\"])(?P<m>" + old_modules + r")(?P=q)")
		self.quoted_module = re.compile(r"(?P<q>['\"])(?P<n>" + alternation(self.modules) + r")(?P=q)")
		# A desk route, with or without its leading slash: "/desk/person" or "desk/person".
		self.route = re.compile(
			r"(?P<p>(?:/|(?<![\w./-]))(?:desk|app)/)(?P<sl>" + alternation(self.slugs) + r")(?![\w-])"
		)
		# A REST path: /api/resource/Person, /api/resource/Person%20Note or, in prose, /api/resource/Person Note.
		encoded = {name.replace(" ", "%20") for name in self.doctypes}
		self.rest = re.compile(
			r"(?P<p>/api/resource/)(?P<n>" + alternation(set(self.doctypes) | encoded) + r")(?![\w%-])"
		)
		# The key of a doctype's user settings or link titles: "Family::<user>".
		self.doctype_key = re.compile(r"(?<![\w -])(?P<n>" + doctypes + r")(?=::)")
		self.moved_file = re.compile(
			r"(?P<test>test_)?(?P<f>" + folders + r")(?P<rest>(?:" + "|".join(FILE_SUFFIXES) + r")?"
			r"\.(?:" + "|".join(extension[1:] for extension in MOVED_EXTENSIONS) + r"))"
		)
		self.property_setter = re.compile(
			r"(?P<n>" + doctypes + r")-(?P<field>[a-z_][a-z0-9_]*)-(?P<property>[a-z_]+)"
		)
		only_records = [name for name in self.record_names if name not in self.doctypes]
		self.quoted_record = re.compile(r"(?P<q>['\"])(?P<n>" + alternation(only_records) + r")(?P=q)")
		self.compound_word = re.compile(r"(?<![\w])(?P<n>" + alternation(self.compound) + r")(?![\w])")
		self.doc_field = re.compile(r"(?<![\w])(?P<o>doc\.)(?P<n>" + alternation(self.fields) + r")(?![\w])")


# ---------------------------------------------------------------------------------------------- log


class Log:
	"""What the run changed: a row per edit, the counts by kind, the user-facing strings, and the uses of
	`function` left for a person to check."""

	def __init__(self):
		self.rows, self.counts, self.wording, self.review = [], Counter(), {}, []

	def edit(self, path: str, kind: str, old: str, new: str) -> None:
		self.counts[kind] += 1
		self.rows.append((path, kind, old, new))

	def text(self, old: str, new: str) -> None:
		"""A user-facing string that changed, for carrying its translations over."""
		self.wording[old] = new

	def to_review(self, path: str, line: int, kind: str, text: str) -> None:
		self.review.append((path, line, kind, text.strip()))


# ---------------------------------------------------------------------------------------------- text rules


ARTICLE = re.compile(r"\b(?P<a>[Aa]) (?=['\"]?[Ff]unctions?(?![\w-]))")
FUNCTION_WORD = re.compile(r"(?<![\w/.=-])(?P<w>[Ff]unctions?)(?![\w-])")
EVENT_WORDS = {"Function": "Event", "Functions": "Events", "function": "event", "functions": "events"}
# Phrases that the new words make read wrong.
EVENT_PHRASES = {
	"this event is a rule, not an event": "this event is a rule that creates events, not an event itself"
}
# Jinja, HTML tags and code spans hold code, not words.
PROTECTED = re.compile(r"(\{\{.*?\}\}|\{%.*?%\}|\{#.*?#\}|<[^<>]*>|`[^`\n]*`)", re.S)
# The member page, the query parameter of a link and the naming series, which follow the doctype too.
PUBLIC_NAMES = {"function-sign-up": "event-sign-up", "function=": "event=", "FUNC-": "EVT-", "FSU-": "ESU-"}
PUBLIC_NAME = re.compile(r"(?<![\w-])function-sign-up(?![\w-])|(?<=[?&])function=|(?<![\w-])(?:FUNC|FSU)-")


# A title such as "Check-Ins by Function": a label kept in code outside _(), which changes with the labels.
TITLE_WORD = r"(?:[A-Z][\w()-]*|by|of|the|and|for|to|an?|in|on|at|\(\d+d\))"
TITLE = re.compile(TITLE_WORD + r"(?: " + TITLE_WORD + r")*")


def is_title(text: str) -> bool:
	"""Whether *text* is a title of two words or more with the word Function, such as "Check-Ins by Function"."""
	return " " in text and bool(TITLE.fullmatch(text) and re.search(r"\bFunctions?\b", text))


def to_event_words(text: str) -> str:
	"""*text* with the church sense of Function in Event words, outside Jinja, tags and code spans."""
	parts = PROTECTED.split(text)
	for index in range(0, len(parts), 2):
		part = ARTICLE.sub(lambda match: match.group("a") + "n ", parts[index])
		part = FUNCTION_WORD.sub(lambda match: EVENT_WORDS[match.group("w")], part)
		for old, new in EVENT_PHRASES.items():
			part = part.replace(old, new)
		parts[index] = part
	return "".join(parts)


class Rules:
	"""The text rules that every file type shares, logging each edit."""

	def __init__(self, names: Names, log: Log):
		self.names, self.log = names, log

	def wording(self, path: str, text: str) -> str:
		new = to_event_words(text)
		if new != text:
			self.log.edit(path, "wording", text, new)
			self.log.text(text, new)
		return new

	def code(self, path: str, text: str, kind: str, keep=None) -> str:
		"""Code held in a string or a code file: table names, quoted doctype names, paths and routes."""
		names = self.names

		def tab(match):
			self.log.edit(path, kind + ":tab", match.group(0), "tab" + names.doctypes[match.group("n")])
			return "tab" + names.doctypes[match.group("n")]

		def quoted(match):
			if keep and keep(text, match):
				self.log.counts[kind + ":quoted_kept"] += 1
				return match.group(0)
			new = match.group("q") + names.doctypes[match.group("n")] + match.group("q")
			self.log.edit(path, kind + ":quoted", match.group(0), new)
			return new

		def doctype_key(match):
			self.log.edit(path, kind + ":doctype_key", match.group(0), names.doctypes[match.group("n")])
			return names.doctypes[match.group("n")]

		text = names.tab.sub(tab, text)
		text = names.quoted.sub(quoted, text)
		text = names.doctype_key.sub(doctype_key, text)
		return self.paths(path, text, kind)

	def paths(self, path: str, text: str, kind: str) -> str:
		"""Dotted and slash paths of doctype, record and module folders, desk routes and PUBLIC_NAMES."""
		names = self.names
		text = PUBLIC_NAME.sub(lambda m: self.public_name(path, kind, m), text)
		text = names.doctype_path.sub(lambda m: self.doctype_path(path, kind, m), text)
		for record_kind, pattern in names.record_paths.items():
			text = pattern.sub(lambda m, k=record_kind: self.record_path(path, kind, k, m), text)
		text = names.module_path.sub(
			lambda m: self.module_path(path, kind, m, "churchit" + m.group("s")), text
		)
		text = names.bare_module_path.sub(lambda m: self.module_path(path, kind, m, ""), text)
		text = names.rest.sub(lambda m: self.rest_path(path, kind, m), text)
		return names.route.sub(lambda m: self.route(path, kind, m), text)

	def doctype_path(self, path, kind, match) -> str:
		names, sep = self.names, match.group("s")
		module = names.module_folders.get(match.group("m"), match.group("m"))
		folder = names.folders[match.group("f")]
		new = f"{module}{sep}doctype{sep}{folder}"
		if match.group("file"):
			new += sep + (match.group("test") or "") + folder + (match.group("suffix") or "")
		if match.group("cls"):
			new += "." + names.classes[match.group("cls")]
		self.log.edit(path, kind + ":doctype_path", match.group(0), new)
		return new

	def record_path(self, path, kind, record_kind, match) -> str:
		names, sep = self.names, match.group("s")
		module = names.module_folders.get(match.group("m"), match.group("m"))
		folder = names.record_folders[record_kind][match.group("f")]
		new = f"{module}{sep}{RECORD_FOLDERS[record_kind]}{sep}{folder}"
		if match.group("file"):
			new += sep + (match.group("test") or "") + folder
		self.log.edit(path, kind + ":record_path", match.group(0), new)
		return new

	def module_path(self, path, kind, match, prefix) -> str:
		new = prefix + self.names.module_folders[match.group("m")]
		self.log.edit(path, kind + ":module_path", match.group(0), new)
		return new

	def public_name(self, path, kind, match) -> str:
		new = PUBLIC_NAMES[match.group(0)]
		self.log.edit(path, kind + ":public_name", match.group(0), new)
		return new

	def route(self, path, kind, match) -> str:
		new = match.group("p") + self.names.slugs[match.group("sl")]
		self.log.edit(path, kind + ":route", match.group(0), new)
		return new

	def rest_path(self, path, kind, match) -> str:
		"""The new name, with its spaces as %20 unless the old name was written with a space."""
		old = match.group("n")
		new = self.names.doctypes[old.replace("%20", " ")]
		new = match.group("p") + (new if " " in old else new.replace(" ", "%20"))
		self.log.edit(path, kind + ":rest_path", match.group(0), new)
		return new

	def modules(self, path: str, text: str, kind: str) -> str:
		"""Quoted module names and module folder names in code."""
		names = self.names

		def module(match):
			new = match.group("q") + names.modules[match.group("n")] + match.group("q")
			self.log.edit(path, kind + ":module", match.group(0), new)
			return new

		def folder(match):
			new = match.group("q") + names.module_folders[match.group("m")] + match.group("q")
			self.log.edit(path, kind + ":module_folder", match.group(0), new)
			return new

		text = names.quoted_module.sub(module, text)
		return names.quoted_module_folder.sub(folder, text)

	def records(self, path: str, text: str, kind: str) -> str:
		"""Quoted names of renamed records that no doctype shares, such as "Function Reminder 24h"."""

		def record(match):
			new = match.group("q") + self.names.record_names[match.group("n")] + match.group("q")
			self.log.edit(path, kind + ":record", match.group(0), new)
			return new

		return self.names.quoted_record.sub(record, text)

	def js_edit(self, path: str, match, new: str) -> str:
		self.log.edit(path, "js:field", match.group(0), new)
		return new

	def compound_fields(self, path: str, text: str, kind: str, kept: frozenset = frozenset()) -> str:
		"""Each whole compound field name, such as function_name, in code held in *text*, but those *kept*."""

		def rename(match):
			if match.group("n") in kept:
				return match.group(0)
			new = self.names.compound[match.group("n")]
			self.log.edit(path, kind + ":field", match.group(0), new)
			return new

		return self.names.compound_word.sub(rename, text)

	def doc_fields(self, path: str, text: str, kind: str, doctype: str | None) -> str:
		"""`doc.<field>` in an expression about a record of *doctype*."""
		fields = self.names.fields_of(doctype)

		def rename(match):
			if match.group("n") not in fields:
				return match.group(0)
			new = match.group("o") + fields[match.group("n")]
			self.log.edit(path, kind + ":doc_field", match.group(0), new)
			return new

		return self.names.doc_field.sub(rename, text) if fields else text


def is_plain_word_comparison(text: str, match) -> bool:
	"""Whether the quoted name is compared with a Select field whose values are plain words, or is a label."""
	before = text[max(0, match.start() - 40) : match.start()]
	if re.search(r"\b(send_to|kind|trigger|module_profile|statement_grouping)\s*[!=]==?\s*$", before):
		return True
	return bool(re.search(r"\b(label|title|description)[\"']?\s*:\s*$", before))


# ---------------------------------------------------------------------------------------------- python

LABEL_CALLS = {"_", "_lt", "N_", "frappe._", "frappe._lt"}
# Fields whose values are plain words or record names, though some of them equal a doctype name.
PLAIN_WORD_FIELDS = {
	"send_to",
	"kind",
	"trigger",
	"source",
	"statement_grouping",
	"label",
	"title",
	"app_name",
	"module_profile_name",
	"module_profile",
	"reason",
	"code",
	"description",
}
# (path with the old folder names, constant): a constant that holds a plain word, another record's name, a
# CSV column's header or a timeline heading.
KEEP_CONSTANTS = {
	("churchit/church_people/followup.py", "CONNECTION_CARD"),
	("churchit/church_people/doctype/connection_card/connection_card.py", "CONNECTION_CARD"),
	("churchit/church_communications/doctype/church_email/church_email.py", "GROUP"),
	("churchit/church_communications/doctype/bulletin/bulletin.py", "PRINT_FORMAT"),
	("churchit/church_finances/doctype/giving_statement/giving_statement.py", "EMAIL_TEMPLATE"),
	("churchit/church_people/group_api.py", "JOIN_REQUEST_TEMPLATE"),
	("churchit/church_ministries/sign_up_amounts.py", "GROUP"),
	("churchit/tests/test_onboarding_hygiene.py", "TOURS_OUT_OF_ORDER"),
	("churchit/church_finances/imports/test_giving.py", "HEADER"),
	("churchit/church_people/test_history.py", "EVERY_KIND"),
}
# (path with the old folder names, function or None for the whole file, string): a string that equals an
# old name but is a Web Template's name, a word in a prompt or in test data, a CSV column's header or a label.
KEEP_STRINGS = {
	("churchit/church_website/blocks.py", None, "Church Ministries"),
	("churchit/church_website/test_blocks.py", None, "Church Ministries"),
	("churchit/church_finances/ai.py", "suggest_expense_type", "Vendor"),
	("churchit/ai/test_model_check.py", "test_the_prompts_are_the_ones_the_features_send", "Church"),
	("churchit/church_finances/imports/test_giving.py", "row", "Fund"),
	("churchit/church_finances/imports/test_giving.py", "row", "Payment Type"),
	(
		"churchit/church_finances/imports/test_giving.py",
		"test_an_unknown_fund_or_payment_type_blocks_the_import",
		"Fund",
	),
	(
		"churchit/church_finances/imports/test_giving.py",
		"test_an_unknown_fund_or_payment_type_blocks_the_import",
		"Payment Type",
	),
	(
		"churchit/church_finances/imports/test_giving.py",
		"test_a_non_cash_payment_type_blocks_the_row",
		"Payment Type",
	),
	(
		"churchit/church_people/test_merge.py",
		"test_the_choices_are_the_fields_where_both_people_differ",
		"Family",
	),
	(
		"churchit/church_communications/test_push.py",
		"test_a_long_body_in_any_script_fits_one_push_message",
		"Prayer",
	),
	(
		"churchit/church_ministries/doctype/function/test_function_schedule.py",
		"test_the_default_rows_hold_no_team_details",
		"Prayer",
	),
	# The same test after its move to test_event_schedule.py.
	(
		"churchit/church_ministries/doctype/function/test_event_schedule.py",
		"test_the_default_rows_hold_no_team_details",
		"Prayer",
	),
	(
		"churchit/church_people/report/people_data_quality/test_people_data_quality.py",
		"test_both_people_in_an_open_possible_duplicate_are_listed",
		"Possible Duplicate",
	),
	(
		"churchit/church_ministries/doctype/function_sign_up/test_sign_up_guests.py",
		"test_the_job_adds_a_visitor_with_the_sign_up_source_when_nobody_matches",
		"Person",
	),
	# Labels and plain words in starter data: a Contact Us topic and a Case Type.
	("churchit/patches/after_install/__init__.py", "_setup_contact_us_settings", "Prayer Request"),
	("churchit/patches/after_install/__init__.py", "_create_default_case_types", "Family"),
	# Messages that show a doctype through its English label.
	(
		"churchit/ai/test_flow_switch.py",
		"test_ai_on_warns_about_a_trigger_on_text_that_guests_write",
		"Prayer Request",
	),
	(
		"churchit/ai/test_flow_switch.py",
		"test_a_system_manager_sees_each_enabled_trigger_to_check",
		"Prayer Request",
	),
	(
		"churchit/ai/test_private_doctypes.py",
		"test_removing_a_recommended_doctype_saves_with_an_orange_warning",
		"Care Request",
	),
	(
		"churchit/church_finances/doctype/alms_request/test_alms_request.py",
		"test_a_reader_cannot_create_an_expense",
		"Alms Request",
	),
	(
		"churchit/church_ministries/doctype/function/test_function_schedule.py",
		"test_the_default_rows_hold_no_team_details",
		"Song",
	),
	(
		"churchit/church_ministries/doctype/function/test_event_schedule.py",
		"test_the_default_rows_hold_no_team_details",
		"Song",
	),
	# A Person source value, not the doctype.
	(
		"churchit/church_people/test_matching.py",
		"test_a_visitor_staff_add_keeps_staff_as_its_maker",
		"Connection Card",
	),
	# A module name that the test keeps old on purpose: a site that has not migrated yet.
	(
		"churchit/church_setup/test_app_clashes.py",
		"test_an_unmigrated_record_in_a_module_that_keeps_its_old_name_is_refused",
		"Church Operations",
	),
}
# (path with the old folder names, text, new text): edits after the other rules, where no rule can tell. Each
# must match once in its file, or a run made it already; a file that is not there is skipped. A new text is
# written as ruff and prettier leave it, so that a second run finds it.
CODE_EDITS = (
	# Code that puts a doctype name into an AI prompt, whose words must stay "person" or "prayer request".
	(
		"churchit/church_people/ai_actions.py",
		"subject=doctype.lower()",
		'subject=doctype.removeprefix("Cit ").lower()',
	),
	(
		"churchit/church_people/ai_actions.py",
		"NOTE_INSTRUCTIONS.format(\n\t\tdoctype=doctype,",
		'NOTE_INSTRUCTIONS.format(\n\t\tdoctype=doctype.removeprefix("Cit "),',
	),
	(
		"churchit/ai/triage.py",
		"source=doc.source_type.lower(),",
		'source=doc.source_type.removeprefix("Cit ").lower(),',
	),
	(
		"churchit/ai/triage.py",
		"wrap(sent, doc, doc.source_type.lower())",
		"wrap(sent, doc, doc.source_type.removeprefix('Cit ').lower())",  # inside an f-string
	),
	# Function no longer clashes with Frappe Learning's doctype, and the clash test names the new doctype.
	(
		"churchit/church_setup/test_app_clashes.py",
		'self.assertRaisesRegex(frappe.ValidationError, "Function")',
		'self.assertRaisesRegex(frappe.ValidationError, "Cit Event")',
	),
	(
		"churchit/church_setup/test_app_clashes.py",
		"def test_frappe_learning_shares_function(self):",
		"def test_frappe_learning_shares_no_record(self):",
	),
	(
		"churchit/church_setup/test_app_clashes.py",
		'self.assertEqual(get_record_names("lms") & get_record_names("churchit"), {("DocType", "Cit Event")})',
		'self.assertFalse(get_record_names("lms") & get_record_names("churchit"))',
	),
	# Desk routes without their /desk/ prefix; the Web Form keeps /connection-card.
	(
		"churchit/church_people/doctype/person/test_person.py",
		'f"/family/{existing.name}"',
		'f"/cit-family/{existing.name}"',
	),
	(
		"churchit/ai/test_card_capture.py",
		'"/connection-card/new", result',
		'"/cit-connection-card/new", result',
	),
	# A code example in a docstring.
	(
		"churchit/tests/helpers.py",
		'assert_scoped(self, "Prayer Request",',
		'assert_scoped(self, "Cit Prayer Request",',
	),
	# A module filter that a LIKE pattern holds, which the module rule cannot read as a name.
	("churchit/tests/test_one_name_per_page.py", '("like", "Church %")', '("like", "Cit %")'),
	# A starter attendance type that the wording rule does not reach.
	(
		"churchit/patches/after_install/__init__.py",
		'"Unknown": "Attendance was not tracked for this function."',
		'"Unknown": "Attendance was not tracked for this event."',
	),
)
# Assertions whose second argument is a pattern for a message's words, not a doctype.
REGEX_ASSERTIONS = {"assertRaisesRegex", "assertRegex", "assertNotRegex", "assertWarnsRegex"}
# Variables that hold a message: `"Background Check" in warning` and `assertIn("Care Request", text)` look for
# words in it.
MESSAGE_NAMES = {"w", "warning", "message", "msg", "text", "html", "content"}
# Methods that look for words in a message: `text.count("Care Request")`.
SEARCH_METHODS = {"count", "find", "rfind", "index", "startswith", "endswith"}
# Calls whose arguments are words, which may equal a doctype name: a person's names, a CSV column's header.
NAME_ARGUMENT_CALLS = {"make_person", "column"}
# Helpers that take a doctype first, as a frappe call does.
DOCTYPE_CALLS = {"ensure"}
# Record doctypes whose records may share a doctype's name: the second argument of a frappe call about one.
OTHER_RECORDS = {
	"Email Template",
	"Print Format",
	"Module Profile",
	"Web Template",
	"Module Onboarding",
	"Workspace",
	"Sidebar",
	"Role",
	"Role Profile",
	"Dashboard Chart",
	"Dashboard",
	"Kanban Board",
	"Letter Head",
	"Custom HTML Block",
	"Page",
	"Web Page",
	"Web Form",
	*RECORD_FOLDERS,
}
# (path with the old folder names, function, name): a parameter or variable that holds a record.
VARIABLE_DOCTYPES = {
	(
		"churchit/church_ministries/member_ministry_team.py",
		"get_pending_replacement",
		"assignment",
	): "Ministry Team Assignment",
	(
		"churchit/church_ministries/member_ministry_team.py",
		"get_candidates",
		"assignment",
	): "Ministry Team Assignment",
	("churchit/church_ministries/sign_up_amounts.py", "get_discount", "sign_up"): "Function Sign-Up",
	("churchit/church_ministries/sign_up_amounts.py", "get_subtotal", "sign_up"): "Function Sign-Up",
	(
		"churchit/church_ministries/doctype/check_in_settings/check_in_settings.py",
		"render_name_tags",
		"doc",
	): "Function Check-In",
	("churchit/www/register.py", "get_calendar_link", "sign_up"): "Function Sign-Up",
	("churchit/portal/events.py", "get_function_facts", "row"): "Function Sign-Up",
}
# (path with the old folder names, function): the doctype whose records the dicts of the function hold, as
# values for a new record, filters or a JSON form.
RECORD_DICT_FUNCTIONS = {
	("churchit/setup/sample_data.py", "_create_function_sign_ups"): "Function Sign-Up",
	("churchit/setup/sample_data.py", "_create_room_bookings"): "Room Booking",
	("churchit/church_ministries/test_auto_schedule.py", "assigned_people"): "Ministry Team Assignment",
	(
		"churchit/church_ministries/doctype/ministry_team_assignment/test_ministry_team_assignment.py",
		"setUpClass",
	): "Ministry Team Assignment",
	(
		"churchit/church_ministries/test_replacement.py",
		"test_an_ask_reads_with_locks_after_the_function_lock",
	): "Ministry Team Assignment",
	(
		"churchit/church_communications/doctype/bulletin/test_bulletin.py",
		"test_only_the_functions_church_makes_its_bulletin_or_moves_one",
	): "Bulletin",
	(
		"churchit/church_ministries/doctype/function_check_in/test_function_check_in.py",
		"test_only_the_functions_church_checks_people_in_or_moves_a_check_in",
	): "Function Check-In",
	(
		"churchit/church_ministries/doctype/function_sign_up/test_function_sign_up.py",
		"test_only_the_functions_church_signs_people_up_or_moves_a_sign_up",
	): "Function Sign-Up",
}
DOC_CALLS = {"get_doc", "get_cached_doc", "new_doc", "get_last_doc", "get_single"}
ROW_CALLS = {"get_value"}
LIST_CALLS = {"get_all", "get_list", "get_values"}
# Calls whose filters, fields and values name the fields of the doctype in their first argument.
QUERY_CALLS = {
	"get_value",
	"get_values",
	"set_value",
	"exists",
	"count",
	"delete",
	"get_all",
	"get_list",
	"get_cached_value",
	"get_doc",
	"get_last_doc",
	"new_doc",
	"get_cached_doc",
}
SAVE_CALLS = {"insert", "save", "submit", "reload"}
FIELD_METHODS = {"get", "set", "db_set", "has_value_changed", "get_value"}
FIELD_KEYWORDS = {"filters", "or_filters", "fields", "fieldname", "pluck", "order_by", "group_by"}


def dotted(node) -> str:
	if isinstance(node, ast.Name):
		return node.id
	if isinstance(node, ast.Attribute):
		return dotted(node.value) + "." + node.attr
	return ""


def text_of(node) -> str | None:
	return node.value if isinstance(node, ast.Constant) and isinstance(node.value, str) else None


def is_as_dict(node) -> bool:
	return any(k.arg == "as_dict" and getattr(k.value, "value", False) for k in node.keywords)


class ColumnMap:
	"""Converts the byte columns of `ast` into the character columns of `tokenize`."""

	def __init__(self, source: str):
		self.lines = source.splitlines(keepends=True)

	def char(self, line: int, byte_col: int) -> int:
		text = self.lines[line - 1] if line <= len(self.lines) else ""
		return len(text.encode("utf-8")[:byte_col].decode("utf-8", errors="ignore"))


class Scope:
	"""What the names in one function hold, each as a (doctype, kind) type or None when two disagree."""

	def __init__(self, parent=None):
		self.types, self.parent = {}, parent

	def bind(self, name: str, value) -> None:
		if name in self.types and self.types[name] != value:
			self.types[name] = None
		else:
			self.types[name] = value

	def lookup(self, name: str):
		scope = self
		while scope:
			if name in scope.types:
				return scope.types[name]
			scope = scope.parent
		return None


class Types:
	"""What an expression holds, as (doctype, kind) when a literal or a known name tells it.

	The kind is doc (a document), table (a query builder table), row (a query result) or rows. A doc, a
	table and a row have the fields as attributes.
	"""

	def __init__(self, ctx, tree=None, path: str = ""):
		self.ctx, self.path = ctx, path
		self.constants = module_constants(tree) if tree else {}  # the module's own constants, such as SIGN_UP
		self.attributes = [{}]  # the record attributes (self.x) of each class being visited
		self.local, self.imported = set(), set()
		for node in ast.walk(tree) if tree else ():
			if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
				self.local.add(node.name)
			elif isinstance(node, ast.ImportFrom):
				self.imported.update(alias.asname or alias.name for alias in node.names)

	def helper_doctype(self, node) -> str | None:
		"""The doctype of the record a helper returns: one of this file, or one it imports by name."""
		if isinstance(node.func, ast.Name) and node.func.id in self.local:
			return self.ctx.doc_helpers.get((self.path, node.func.id))
		if isinstance(node.func, ast.Name) and node.func.id in self.imported:
			return self.ctx.shared_doc_helpers.get(node.func.id)
		if dotted(node.func.value if isinstance(node.func, ast.Attribute) else node) in ("self", "cls"):
			return (
				self.ctx.doc_helpers.get((self.path, node.func.attr))
				if node.func.attr in self.local
				else None
			)
		return None

	def text(self, node) -> str | None:
		"""The string of a literal, or of a constant that names a doctype, such as SIGN_UP."""
		if isinstance(node, ast.Name):
			return self.constants.get(node.id) or self.ctx.doctype_constants.get(node.id)
		return text_of(node)

	def of(self, node, scope: Scope):
		if isinstance(node, ast.Name):
			return scope.lookup(node.id)
		if isinstance(node, ast.Attribute):
			return self.of_attribute(node, scope)
		if isinstance(node, ast.Subscript):
			rows = self.of(node.value, scope)
			return (rows[0], ITEM_KINDS[rows[1]]) if rows and rows[1] in ITEM_KINDS else None
		if isinstance(node, ast.Call):
			return self.of_call(node, scope)
		return None

	def of_attribute(self, node, scope: Scope):
		"""`self.sign_up` that a method of the class sets, or a record's child table such as
		`ministry.recurring_functions`."""
		if isinstance(node.value, ast.Name) and node.value.id in ("self", "cls"):
			found = self.attributes[-1].get(node.attr)
			if found:
				return found
		owner = self.of(node.value, scope)
		child = self.ctx.child_tables.get((owner[0], node.attr)) if owner and owner[1] == "doc" else None
		return (child, "children") if child else None

	def of_call(self, node, scope: Scope):
		func = dotted(node.func)
		tail = func.rsplit(".", 1)[-1]
		if isinstance(node.func, ast.Attribute) and tail in (*SAVE_CALLS, "get_doc_before_save"):
			return self.of(node.func.value, scope)
		if isinstance(node.func, ast.Attribute) and tail == "get" and node.args:
			owner = self.of(node.func.value, scope)
			child = (
				self.ctx.child_tables.get((owner[0], text_of(node.args[0])))
				if owner and owner[1] == "doc"
				else None
			)
			if child:
				return child, "children"
		if func == "frappe.copy_doc" and node.args:
			return self.of(node.args[0], scope)
		if not func.startswith("frappe."):
			doctype = self.helper_doctype(node)
			return (doctype, "doc") if doctype else None
		doctype = self.doctype_of_call(node)
		if not doctype:
			return None
		if func == "frappe.qb.DocType":
			return doctype, "table"
		if tail in DOC_CALLS:
			return doctype, "doc"
		if tail in ROW_CALLS and is_as_dict(node):
			return doctype, "row"
		if tail in LIST_CALLS:
			return doctype, "rows"
		return None

	def doctype_of_call(self, node) -> str | None:
		"""The doctype that a call names in its first argument, its `doctype` keyword or a doc dict."""
		first = (
			node.args[0] if node.args else next((k.value for k in node.keywords if k.arg == "doctype"), None)
		)
		if self.text(first):
			return self.text(first)
		if isinstance(first, ast.Dict):
			return self.dict_doctype(first)
		if isinstance(first, ast.Call) and dotted(first.func) == "dict":
			return next((self.text(k.value) for k in first.keywords if k.arg == "doctype"), None)
		return None

	def dict_doctype(self, node) -> str | None:
		for key, value in zip(node.keys, node.values, strict=False):
			if text_of(key) == "doctype":
				return self.text(value)
		return None

	def bind_body(self, body, scope: Scope) -> None:
		"""Bind each name that *body* assigns a known type to, in source order, outside nested functions."""
		for node in sorted(walk_body(body), key=source_order):
			if isinstance(node, ast.Assign | ast.AnnAssign) and node.value is not None:
				value = self.of(node.value, scope)
				for target in node.targets if isinstance(node, ast.Assign) else [node.target]:
					if isinstance(target, ast.Name) and value:
						scope.bind(target.id, value)
			elif isinstance(node, ast.For | ast.comprehension) and isinstance(node.target, ast.Name):
				rows = self.of(node.iter, scope)
				if rows and rows[1] in ITEM_KINDS:
					scope.bind(node.target.id, (rows[0], ITEM_KINDS[rows[1]]))

	def class_attributes(self, node, module: Scope) -> dict:
		"""{attribute: type} for each `self.x = ...` or `cls.x = ...` in the methods of the class *node*."""
		found = Scope()
		for method in node.body:
			if not isinstance(method, ast.FunctionDef | ast.AsyncFunctionDef):
				continue
			scope = Scope(module)
			self.bind_body(method.body, scope)
			for statement in walk_body(method.body):
				if isinstance(statement, ast.Assign):
					for target in statement.targets:
						if isinstance(target, ast.Attribute) and dotted(target.value) in ("self", "cls"):
							found.bind(target.attr, self.of(statement.value, scope))
		return {name: value for name, value in found.types.items() if value}

	def return_type(self, node, module: Scope):
		"""The type that the function *node* returns, when each of its returns gives the same known type."""
		scope = Scope(module)
		self.bind_body(node.body, scope)
		found = {
			self.of(r.value, scope) for r in walk_body(node.body) if isinstance(r, ast.Return) and r.value
		}
		return found.pop() if len(found) == 1 else None


# What one item of a list holds: a query's rows are rows, a record's child table rows are records.
ITEM_KINDS = {"rows": "row", "children": "doc"}


def module_constants(tree) -> dict[str, str]:
	"""{name: value} for each module-level `NAME = "text"`."""
	return {
		target.id: node.value.value
		for node in tree.body
		if isinstance(node, ast.Assign) and text_of(node.value) is not None
		for target in node.targets
		if isinstance(target, ast.Name)
	}


def source_order(node) -> tuple[int, int]:
	"""Where *node* starts; a comprehension, which has no position, starts at its target."""
	located = node if hasattr(node, "lineno") else getattr(node, "target", None)
	return getattr(located, "lineno", 0), getattr(located, "col_offset", 0)


def walk_body(body):
	"""The nodes of *body*, without the bodies of nested functions, classes and lambdas."""
	stack = list(body)
	while stack:
		node = stack.pop()
		yield node
		for child in ast.iter_child_nodes(node):
			if not isinstance(child, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef | ast.Lambda):
				stack.append(child)


class PythonPlan(ast.NodeVisitor):
	"""What to change in one Python file, keyed by the (line, column) where each token starts."""

	def __init__(self, ctx, path: str, source: str, tree):
		self.ctx, self.names, self.path, self.tree, self.source = ctx, ctx.names, path, tree, source
		self.old_path = ctx.old_path(path)
		self.columns = ColumnMap(source)
		self.parents = {child: parent for parent in ast.walk(tree) for child in ast.iter_child_nodes(parent)}
		self.label_ranges = []  # (start, end) of each _() argument: its strings are labels, however split
		self.strings = {}  # position: "docstring", "keep" or the new value of a string token
		self.tokens = {}  # position: the new text of a name token
		self.no_compound = set()  # positions whose compound field names stay
		self.kept_names = kept_names(self.old_path)
		self.import_lines, self.imported, self.classes = set(), set(), set()
		self.doctype_modules = set()  # names of imported controller modules, such as online_donation
		self.types = Types(ctx, tree, self.old_path)
		self.scope = self.module_scope = Scope()
		self.function_names = []
		self.self_doctype = self.get_self_doctype()

	def position(self, node) -> tuple[int, int]:
		return node.lineno, self.columns.char(node.lineno, node.col_offset)

	def end_position(self, node, length: int) -> tuple[int, int]:
		return node.end_lineno, self.columns.char(node.end_lineno, node.end_col_offset) - length

	def role(self, position) -> str | None:
		"""What the string token at *position* is: label, docstring, keep, its new value or None."""
		if any(start <= position < end for start, end in self.label_ranges):
			return "label"
		return self.strings.get(position)

	def type_of(self, node):
		return self.types.of(node, self.scope)

	def get_self_doctype(self) -> str | None:
		"""The doctype of `self` in a module of a doctype folder, which holds its controller and mixins."""
		parts = self.old_path.split("/")
		if len(parts) == 5 and parts[2] == "doctype" and not parts[4].startswith("test_"):
			return self.names.folder_doctype.get(parts[3])
		return None

	def build(self):
		for node in ast.walk(self.tree):
			if (
				isinstance(node, ast.Module | ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef)
				and node.body
			):
				first = node.body[0]
				if isinstance(first, ast.Expr) and text_of(first.value) is not None:
					self.strings[self.position(first.value)] = "docstring"
		self.types.bind_body(self.tree.body, self.module_scope)
		self.visit(self.tree)
		return self

	# -- imports, classes and functions

	def visit_Import(self, node) -> None:
		self.import_lines.update(range(node.lineno, node.end_lineno + 1))
		self.imported.update((alias.asname or alias.name).split(".")[0] for alias in node.names)

	def visit_ImportFrom(self, node) -> None:
		self.import_lines.update(range(node.lineno, node.end_lineno + 1))
		self.imported.update(alias.asname or alias.name for alias in node.names)
		if node.module and ".doctype." in node.module:
			self.classes.update(alias.name for alias in node.names if alias.name in self.names.classes)
			folder = node.module.rsplit(".", 1)[-1]
			self.doctype_modules.update(
				alias.asname or alias.name for alias in node.names if alias.name == folder
			)

	def visit_ClassDef(self, node) -> None:
		parts = self.old_path.split("/")
		is_controller = len(parts) == 5 and parts[2] == "doctype" and parts[4] == parts[3] + ".py"
		if is_controller:
			# The released or the develop class name of the folder's doctype.
			new_class = self.names.classes.get(class_name(self.names.folder_doctype.get(parts[3], "")))
			if new_class and self.names.classes.get(node.name) == new_class:
				self.classes.add(node.name)
		self.types.attributes.append(self.types.class_attributes(node, self.module_scope))
		self.generic_visit(node)
		self.types.attributes.pop()

	def mark_annotation(self, annotation) -> None:
		"""A string annotation names a class: a controller's new class name, or nothing to change."""
		value = text_of(annotation)
		if value is not None:
			renamed = self.names.classes.get(value) if value in self.classes else None
			self.strings[self.position(annotation)] = renamed or "keep"

	def visit_arg(self, node) -> None:
		if node.annotation is not None:
			self.mark_annotation(node.annotation)
		self.generic_visit(node)

	def visit_AnnAssign(self, node) -> None:
		self.mark_annotation(node.annotation)
		self.generic_visit(node)

	def visit_FunctionDef(self, node) -> None:
		if node.returns is not None:
			self.mark_annotation(node.returns)
		outer = self.scope
		self.scope = Scope(outer)
		self.function_names.append(node.name)
		arguments = [argument.arg for argument in [*node.args.posonlyargs, *node.args.args]]
		if arguments and arguments[0] == "self" and self.self_doctype:
			self.scope.bind("self", (self.self_doctype, "doc"))
		hook_doctype = self.ctx.hook_doctype(self.old_path, node.name)
		if arguments and hook_doctype:
			self.scope.bind(arguments[0], (hook_doctype, "doc"))
		self.types.bind_body(node.body, self.scope)
		for (path, function, name), doctype in VARIABLE_DOCTYPES.items():
			if path == self.old_path and function == node.name:
				self.scope.types[name] = (doctype, "doc")
		self.generic_visit(node)
		self.function_names.pop()
		self.scope = outer

	visit_AsyncFunctionDef = visit_FunctionDef

	# -- calls

	def visit_Call(self, node) -> None:
		func = dotted(node.func)
		if func in LABEL_CALLS:
			for argument in node.args:
				if isinstance(argument, ast.Constant | ast.JoinedStr):
					end = (
						argument.end_lineno,
						self.columns.char(argument.end_lineno, argument.end_col_offset),
					)
					self.label_ranges.append((self.position(argument), end))
			self.generic_visit(node)
			return
		self.mark_record_arguments(node, func)
		self.mark_name_arguments(node, func)
		self.mark_folder_sequence(node.args)
		self.mark_query_fields(node, func)
		self.mark_field_methods(node)
		self.mark_forwarded_keywords(node, func)
		self.mark_record_argument_fields(node)
		self.generic_visit(node)

	def mark_record_argument_fields(self, node) -> None:
		"""A call with a record and one of its fields: refuse_another_churches_parent(self, "function")."""
		owner = self.type_of(node.args[0]) if node.args else None
		if owner and owner[1] == "doc":
			fields = self.names.fields_of(owner[0])
			for argument in node.args[1:]:
				if text_of(argument) in fields:
					self.mark_field_string(argument, fields)

	def mark_record_arguments(self, node, func: str) -> None:
		"""The second argument of a frappe call about another record: its name, which may equal a doctype."""
		kind = text_of(node.args[0]) if node.args else None
		value = text_of(node.args[1]) if len(node.args) > 1 else None
		if not func.startswith("frappe.") or kind not in OTHER_RECORDS or value is None:
			return
		new = self.names.records.get(kind, {}).get(value)
		self.strings[self.position(node.args[1])] = new if new else "keep"

	def mark_name_arguments(self, node, func: str) -> None:
		if func.rsplit(".", 1)[-1] in NAME_ARGUMENT_CALLS:
			for argument in node.args:
				if text_of(argument) in self.names.doctypes:
					self.strings[self.position(argument)] = "keep"

	def mark_folder_sequence(self, elements) -> None:
		"""("doctype", "person", "person.js") or ("report", "functions") as path parts: the moved folder
		and file."""
		texts = [text_of(element) for element in elements]
		for index in range(1, len(elements)):
			folders = self.names.folders if texts[index - 1] == "doctype" else None
			for record_kind, folder in RECORD_FOLDERS.items():
				if texts[index - 1] == folder:
					folders = self.names.record_folders[record_kind]
			old = texts[index]
			if not folders or old not in folders:
				continue
			self.strings[self.position(elements[index])] = folders[old]
			file = texts[index + 1] if index + 1 < len(elements) else None
			if file and re.fullmatch(r"(test_)?" + re.escape(old) + r"(_[a-z]+)?\.[a-z]+", file):
				self.strings[self.position(elements[index + 1])] = file.replace(old, folders[old], 1)

	def mark_query_fields(self, node, func: str) -> None:
		"""The fields named in a frappe call's filters, fields and values, when it names their doctype."""
		tail = func.rsplit(".", 1)[-1]
		if not func.startswith("frappe.") or tail not in QUERY_CALLS:
			return
		fields = self.names.fields_of(self.types.doctype_of_call(node))
		if not fields:
			return
		for argument in node.args[1:]:
			self.mark_fields_in(argument, fields)
		for keyword in node.keywords:
			if keyword.arg in FIELD_KEYWORDS:
				self.mark_fields_in(keyword.value, fields)
			elif tail == "new_doc" and keyword.arg in fields:
				self.rename_keyword(keyword, fields)
		if node.args and isinstance(node.args[0], ast.Dict):
			self.mark_dict_keys(node.args[0], fields)

	def mark_fields_in(self, node, fields: dict) -> None:
		"""Field names in a filters dict, a filters or fields list, or a field name string."""
		if isinstance(node, ast.Dict):
			self.mark_dict_keys(node, fields)
		elif isinstance(node, ast.List | ast.Tuple | ast.Set):
			elements = node.elts
			first, second = (text_of(e) for e in [*elements[:2], None, None][:2])
			if first in self.names.doctypes and second is not None:
				self.mark_field_string(elements[1], fields)
			elif first in fields and second in OPERATORS:
				self.mark_field_string(elements[0], fields)
			else:
				for element in elements:
					self.mark_fields_in(element, fields)
		elif text_of(node) is not None:
			self.mark_field_string(node, fields)

	def mark_field_string(self, node, fields: dict) -> None:
		"""A field in a filter, a field list or an expression such as "function.function_name as title"."""
		value = text_of(node)
		if value is None:
			return
		# The alias after "as" is a key of the result, not a field.
		new = re.sub(
			r"(?<![\w.])(?<!as )(" + alternation(fields) + r")(?![\w])", lambda m: fields[m.group(1)], value
		)
		if new != value:
			self.strings[self.position(node)] = self.names.compound_word.sub(
				lambda match: self.names.compound[match.group("n")], new
			)

	def mark_dict_keys(self, node, fields: dict) -> None:
		for key in node.keys:
			if text_of(key) in fields:
				self.strings[self.position(key)] = fields[text_of(key)]

	def rename_keyword(self, keyword, fields: dict) -> None:
		self.tokens[(keyword.lineno, self.columns.char(keyword.lineno, keyword.col_offset))] = fields[
			keyword.arg
		]

	def mark_field_methods(self, node) -> None:
		"""doc.get("function"), doc.set("function", ...), doc.db_set(...) and doc.update({...})."""
		if not isinstance(node.func, ast.Attribute) or not node.args:
			return
		owner = self.type_of(node.func.value)
		if not owner or owner[1] not in ("doc", "row"):
			return
		fields = self.names.fields_of(owner[0])
		if node.func.attr in FIELD_METHODS:
			self.mark_field_string(node.args[0], fields)
			if isinstance(node.args[0], ast.Dict):
				self.mark_dict_keys(node.args[0], fields)
		elif node.func.attr == "update" and isinstance(node.args[0], ast.Dict):
			self.mark_dict_keys(node.args[0], fields)
		elif node.func.attr == "append" and len(node.args) > 1 and isinstance(node.args[1], ast.Dict):
			child = self.ctx.child_tables.get((owner[0], text_of(node.args[0])))
			self.mark_dict_keys(node.args[1], self.names.fields_of(child))

	def mark_forwarded_keywords(self, node, func: str) -> None:
		"""Keywords of a helper that passes its keywords on to a new record, and dict(doctype=..., ...)."""
		doctype = self.ctx.forwarders.get(func.rsplit(".", 1)[-1])
		if func == "dict":
			doctype = next((text_of(k.value) for k in node.keywords if k.arg == "doctype"), None)
		fields = self.names.fields_of(doctype)
		for keyword in node.keywords:
			if keyword.arg in fields:
				self.rename_keyword(keyword, fields)

	# -- attributes, dicts and plain words

	def visit_Attribute(self, node) -> None:
		if node.attr in self.names.fields and node.attr not in self.names.compound:
			self.rename_attribute(node)
		elif node.attr in self.names.classes and dotted(node.value) in self.doctype_modules:
			self.tokens[self.end_position(node, len(node.attr))] = self.names.classes[node.attr]
		self.generic_visit(node)

	def rename_attribute(self, node) -> None:
		"""`doc.function` of a record, a query's row or a query builder table."""
		owner = self.type_of(node.value)
		if not owner or owner[1] not in ("doc", "row", "table"):
			if not owner and not self.is_test_attribute(node):
				self.ctx.log.to_review(self.path, node.lineno, "py:attribute", ast.unparse(node))
			return
		fields = self.names.fields_of(owner[0])
		if node.attr in fields:
			self.tokens[self.end_position(node, len(node.attr))] = fields[node.attr]

	def is_test_attribute(self, node) -> bool:
		"""`self.function` in a test: the test's own attribute, which a test class sets, not a field."""
		return dotted(node.value) in ("self", "cls") and "/test_" in self.path

	def record_dict_fields(self) -> dict:
		"""The fields of the doctype whose records this function's dicts hold, from RECORD_DICT_FUNCTIONS."""
		function = self.function_names[-1] if self.function_names else None
		return self.names.fields_of(RECORD_DICT_FUNCTIONS.get((self.old_path, function)))

	def visit_Subscript(self, node) -> None:
		fields = self.record_dict_fields()
		if text_of(node.slice) in fields:
			self.mark_field_string(node.slice, fields)
		self.generic_visit(node)

	def visit_Dict(self, node) -> None:
		self.mark_dict_keys(
			node, self.names.fields_of(self.types.dict_doctype(node)) or self.record_dict_fields()
		)
		self.generic_visit(node)

	def visit_Constant(self, node) -> None:
		value = text_of(node)
		if value is None:
			return
		position = self.position(node)
		if position in self.strings:
			return
		if value == "Church%" and self.is_module_filter(node):
			self.strings[position] = "Cit%"
		elif self.is_kept_string(node, value) or (value in self.names.doctypes and self.is_plain_word(node)):
			self.strings[position] = "keep"
		elif value == "function":
			context = ast.get_source_segment(self.source, self.parents.get(node, node)) or value
			self.ctx.log.to_review(self.path, node.lineno, "py:string", context.split("\n")[0])

	def is_kept_string(self, node, value: str) -> bool:
		"""A string of KEEP_STRINGS, unless it is a doctype by its place."""
		if self.is_doctype_place(node):
			return False
		function = self.function_names[-1] if self.function_names else None
		return (self.old_path, None, value) in KEEP_STRINGS or (
			self.old_path,
			function,
			value,
		) in KEEP_STRINGS

	def is_doctype_place(self, node) -> bool:
		"""The first argument of a frappe call or of DOCTYPE_CALLS, or the value of a `doctype` keyword or key."""
		parent = self.parents.get(node)
		if isinstance(parent, ast.Call) and parent.args[:1] == [node]:
			func = dotted(parent.func)
			return func.startswith("frappe.") or func.rsplit(".", 1)[-1] in DOCTYPE_CALLS
		if isinstance(parent, ast.keyword):
			return parent.arg == "doctype"
		if isinstance(parent, ast.Dict) and node in parent.values:
			return text_of(parent.keys[parent.values.index(node)]) == "doctype"
		return False

	def is_module_filter(self, node) -> bool:
		parent = self.parents.get(node)
		if isinstance(parent, ast.List | ast.Tuple):
			if any(text_of(e) == "module" for e in parent.elts):
				return True
			grand = self.parents.get(parent)
			if isinstance(grand, ast.Dict):
				return any(
					text_of(k) == "module" and v is parent
					for k, v in zip(grand.keys, grand.values, strict=False)
				)
		return False

	def is_plain_word(self, node) -> bool:
		"""Whether a string equal to a doctype name holds a plain word or another record's name."""
		parent, child = self.parents.get(node), node
		while isinstance(
			parent, ast.BinOp | ast.JoinedStr | ast.FormattedValue | ast.List | ast.Tuple | ast.Set
		):
			child, parent = parent, self.parents.get(parent)
		if isinstance(parent, ast.keyword):
			return parent.arg in PLAIN_WORD_FIELDS
		if isinstance(parent, ast.Dict) and child in parent.values:
			key = parent.keys[parent.values.index(child)]
			return text_of(key) in PLAIN_WORD_FIELDS
		if (
			isinstance(parent, ast.Call)
			and child in parent.args
			and is_word_argument(parent, parent.args.index(child))
		):
			return True
		if isinstance(parent, ast.Compare):
			return is_word_comparison(parent, child)
		if isinstance(parent, ast.Assign) and any(
			isinstance(target, ast.Attribute) and target.attr in PLAIN_WORD_FIELDS
			for target in parent.targets
		):
			return True
		assignment = self.enclosing_assignment(node)
		return bool(assignment and any(self.is_kept_constant(target, node) for target in assignment.targets))

	def enclosing_assignment(self, node):
		while node is not None and not isinstance(node, ast.Assign | ast.stmt):
			node = self.parents.get(node)
		return node if isinstance(node, ast.Assign) else None

	def is_kept_constant(self, target, node=None) -> bool:
		"""A target of KEEP_CONSTANTS, or in `A, B = "a", "b"` the target whose value *node* is."""
		if isinstance(target, ast.Tuple) and node is not None:
			value = self.parents.get(node)
			if isinstance(value, ast.Tuple) and node in value.elts and len(value.elts) == len(target.elts):
				target = target.elts[value.elts.index(node)]
		return isinstance(target, ast.Name) and (self.old_path, target.id) in KEEP_CONSTANTS

	def visit_List(self, node) -> None:
		self.mark_folder_sequence(node.elts)
		self.generic_visit(node)

	visit_Tuple = visit_List


def is_word_argument(call, index: int) -> bool:
	"""Whether argument *index* of *call* holds words: a message pattern, words looked for in a message, the
	print format of get_print, or the value after a plain-word field's name."""
	func = dotted(call.func)
	tail = func.rsplit(".", 1)[-1]
	if tail in REGEX_ASSERTIONS:
		return index == 1
	if tail in ("assertIn", "assertNotIn"):
		return index == 0 and len(call.args) > 1 and dotted(call.args[1]) in MESSAGE_NAMES
	if isinstance(call.func, ast.Attribute) and tail in SEARCH_METHODS:
		return dotted(call.func.value) in MESSAGE_NAMES
	if func.endswith(("get_print", "utils.print")):
		return index == 2
	return index > 0 and text_of(call.args[index - 1]) in PLAIN_WORD_FIELDS


def is_word_comparison(compare, child) -> bool:
	"""`"Person" in message`, or a comparison with a plain-word field such as `doc.send_to == "Group"`."""
	if isinstance(compare.ops[0], ast.In | ast.NotIn) and compare.left is child:
		if dotted(compare.comparators[0]) in MESSAGE_NAMES:
			return True
	others = [compare.left, *compare.comparators]
	names = {dotted(other).rsplit(".", 1)[-1] for other in others if other is not child}
	return bool(names & PLAIN_WORD_FIELDS) or any(
		isinstance(other, ast.Call) and "statement_grouping" in ast.unparse(other) for other in others
	)


OPERATORS = {
	"=",
	"!=",
	"<",
	">",
	"<=",
	">=",
	"in",
	"not in",
	"like",
	"not like",
	"is",
	"between",
	"descendants of",
}
# (path with the old folder names, name): a compound field name that names a Python function there.
KEEP_NAMES = {
	("churchit/tests/test_doc_method_hygiene.py", "function_name"),
	("churchit/tests/test_skill_hygiene.py", "function_name"),
}
FSTRING_MIDDLE = getattr(tokenize, "FSTRING_MIDDLE", -1)


def kept_names(old_path: str) -> frozenset:
	"""The compound field names that KEEP_NAMES keeps in the file at *old_path*."""
	return frozenset(name for path, name in KEEP_NAMES if path == old_path)


SUBMODULE_IMPORT = re.compile(
	r"(?P<head>from churchit\.[a-z_]+\.(?P<kind>doctype|report|number_card|notification)\.(?P<new>[a-z0-9_]+)"
	r" import \(?\s*)(?P<old>[a-z0-9_]+)\b(?P<alias> as [a-z_]+)?"
)


def rewrite_python(ctx, path: str, source: str) -> str:
	try:
		tree = ast.parse(source)
	except SyntaxError:
		ctx.log.counts["py:unparsable"] += 1
		return source
	plan = PythonPlan(ctx, path, source, tree).build()
	edits = []
	for token in tokenize.generate_tokens(io.StringIO(source).readline):
		new = python_token(ctx, plan, path, token)
		if new is not None and new != token.string:
			edits.append((token.start, token.end, new))
	out = apply_edits(source, edits)
	out = ctx.rules.paths(path, out, "py")
	return SUBMODULE_IMPORT.sub(lambda match: alias_submodule(ctx, path, match), out)


def python_token(ctx, plan, path: str, token) -> str | None:
	if token.type == tokenize.NAME:
		return python_name(ctx, plan, path, token)
	if token.type == tokenize.COMMENT:
		return ctx.rules.compound_fields(path, token.string, "py-comment", plan.kept_names)
	if token.type == tokenize.STRING:
		return python_string(ctx, plan, path, token)
	if token.type == FSTRING_MIDDLE:
		return python_code(ctx, plan, path, token.string, token.start)
	return None


def python_name(ctx, plan, path: str, token) -> str | None:
	names, name, position = ctx.names, token.string, token.start
	if position in plan.tokens:
		ctx.log.edit(path, "py:field", name, plan.tokens[position])
		return plan.tokens[position]
	if name in plan.classes:
		ctx.log.edit(path, "py:class", name, names.classes[name])
		return names.classes[name]
	if name in names.compound and is_compound_renamed(plan, position, name):
		ctx.log.edit(path, "py:field", name, names.compound[name])
		return names.compound[name]
	return None


def is_compound_renamed(plan, position, name: str) -> bool:
	return (
		position[0] not in plan.import_lines
		and name not in plan.imported
		and position not in plan.no_compound
		and name not in plan.kept_names
	)


def python_string(ctx, plan, path: str, token) -> str | None:
	text, position = token.string, token.start
	role = plan.role(position)
	if role == "docstring" and position not in plan.no_compound:
		return ctx.rules.compound_fields(path, text, "py-docstring", plan.kept_names)
	if role in ("docstring", "keep"):
		return None
	if role == "label":
		return ctx.rules.wording(path, text)
	try:
		value = ast.literal_eval(text)
	except (ValueError, SyntaxError):
		value = None
	if not isinstance(value, str):
		return python_code(ctx, plan, path, text, position)
	is_name = value in ctx.names.doctypes or value in ctx.names.record_names
	if not is_name and (is_title(value) or ctx.is_message_part(value)):
		return ctx.rules.wording(path, text)  # a label kept outside _(), or a test's expected message
	new = role or exact_rename(ctx, plan, value, position)
	if new is None:
		return python_code(ctx, plan, path, text, position)
	ctx.log.edit(path, "py:exact", value, new)
	prefix = re.match(r"[a-zA-Z]*", text).group(0)
	quote = (
		text[len(prefix) : len(prefix) + 3]
		if text[len(prefix) :].startswith(('"""', "'''"))
		else text[len(prefix)]
	)
	return prefix + quote + new + quote


def exact_rename(ctx, plan, value: str, position) -> str | None:
	"""The new form of a string that is exactly an old name, or None."""
	names = ctx.names
	if value in names.doctypes:
		return names.doctypes[value]
	if value in names.modules:
		return names.modules[value]
	if value in names.module_folders:
		return names.module_folders[value]
	if value in names.compound and is_compound_renamed(plan, position, value):
		return names.compound[value]
	if value in names.record_names and value not in names.doctypes:
		return names.record_names[value]
	return qualified_name(ctx, value) or moved_file_name(names, value) or property_setter_name(names, value)


def moved_file_name(names, value: str) -> str | None:
	"""A doctype's own file that moves with its folder: "person.json" in `FORM_FOLDER / "person.json"`."""
	match = names.moved_file.fullmatch(value)
	if not match:
		return None
	return (match.group("test") or "") + names.folders[match.group("f")] + match.group("rest")


def property_setter_name(names, value: str) -> str | None:
	"""A Property Setter's name, "<doctype>-<field>-<property>"."""
	match = names.property_setter.fullmatch(value)
	if not match:
		return None
	field = names.fields_of(match.group("n")).get(match.group("field"), match.group("field"))
	return f"{names.doctypes[match.group('n')]}-{field}-{match.group('property')}"


def qualified_name(ctx, value: str) -> str | None:
	"""A string such as "Bulletin.section_break_sections" or "ChurchEmail.get_preview": the renamed owner.

	"Missionary.add_family" names the class, because add_family is no field of Missionary.
	"""
	names = ctx.names
	owner, dot, member = value.rpartition(".")
	if not dot or not re.fullmatch(r"[a-z_][a-z0-9_]*", member):
		return None
	is_field = member in ctx.doctype_fields.get(owner, ())
	if owner in names.doctypes and (is_field or owner not in names.classes):
		return f"{names.doctypes[owner]}.{names.fields_of(owner).get(member, member)}"
	if owner in names.classes:
		return f"{names.classes[owner]}.{member}"
	return None


def python_code(ctx, plan, path: str, text: str, position) -> str:
	"""A string or f-string part that is not exactly a name: SQL, Jinja, paths and routes inside it."""
	new = ctx.rules.code(path, text, "py", keep=is_plain_word_comparison)
	new = ctx.rules.modules(path, new, "py")
	new = FRAPPE_CALL_KEY.sub(lambda match: js_owned_key(ctx, path, match), new)
	if position not in plan.no_compound:
		new = ctx.rules.compound_fields(path, new, "py", plan.kept_names)
	return new


def apply_edits(source: str, edits: list) -> str:
	"""*source* with each (start, end, text) token edit applied; start and end are (line, column)."""
	offsets = [0]
	for line in source.splitlines(keepends=True):
		offsets.append(offsets[-1] + len(line))
	out = source
	for start, end, text in sorted(edits, reverse=True):
		begin, finish = offsets[start[0] - 1] + start[1], offsets[end[0] - 1] + end[1]
		out = out[:begin] + text + out[finish:]
	return out


def alias_submodule(ctx, path: str, match) -> str:
	"""`from ...doctype.cit_person import person`: import the moved module under its old local name."""
	old, new, kind = match.group("old"), match.group("new"), match.group("kind")
	folders = ctx.names.folders if kind == "doctype" else ctx.names.record_folders_by_path[kind]
	if folders.get(old) != new:
		return match.group(0)
	ctx.log.edit(path, "py:submodule_import", old, new)
	return match.group("head") + new + (match.group("alias") or f" as {old}")


# ---------------------------------------------------------------------------------------------- js, ts, vue

JS_LABEL = re.compile(r"__\(\s*(?P<q>[\"'`])(?P<body>(?:\\.|(?!(?P=q)).)*)(?P=q)", re.S)
JS_STRING = re.compile(r"(?P<q>[\"'])(?P<text>[^\"'\n]*)(?P=q)")
FORM_FIELD_CALLS = (
	"set_query|set_value|toggle_display|toggle_reqd|toggle_enable|set_df_property|get_field|refresh_field"
	"|add_fetch"
)
# `function:` in the values or filters of a call, or a route's list filters, about a doctype with the field.
FRAPPE_RECORD_CALL = re.compile(
	r"(?P<head>frappe\s*\.\s*(?:db\s*\.\s*)?(?:new_doc|count|get_list|get_value|exists)\(\s*"
	r"[\"'](?P<dt>[^\"']+)[\"']\s*,\s*\{(?:\s*filters\s*:\s*\{)?[^{}]*?)\bfunction(?P<tail>\s*:)"
)
LIST_ROUTE = re.compile(
	r"(?P<head>set_route\(\s*[\"'](?:list|List)[\"']\s*,\s*[\"'](?P<dt>[^\"']+)[\"']\s*,\s*\{[^{}]*?)\bfunction"
	r"(?P<tail>\s*:)"
)
ROUTE_OPTIONS = re.compile(
	r"(?P<head>frappe\.route_options\s*=\s*\{[^{}]*?)\bfunction(?P<tail>\s*:[^{}]*\}\s*;?\s*"
	r"frappe\.set_route\(\s*[\"'](?:list|List)[\"']\s*,\s*[\"'](?P<dt>[^\"']+)[\"'])"
)
# The same in Jinja or code held in a string, where keys are quoted: frappe.get_all("DT", {"function": ...}).
FRAPPE_CALL_KEY = re.compile(
	r"(?P<head>frappe\.(?:db\.)?(?:get_all|get_list|get_value|count|exists|get_doc)\(\s*"
	r"[\"'](?P<dt>[^\"']+)[\"']\s*,\s*(?:filters\s*=\s*)?\{[^{}]*?(?P<q>[\"']))function(?P<tail>(?P=q)\s*:)"
)
DOC_OBJECT = re.compile(r"\{[^{}]*\bdoctype\s*:\s*[\"'](?P<dt>[^\"']+)[\"'][^{}]*\}")
QR_CARD_PATTERN = r"/\/contact-verification\/([^/]+)$/"
QR_CARD_BOTH = r"/\/(?:cit-)?contact-verification\/([^/]+)$/"


def rewrite_js(ctx, path: str, source: str) -> str:
	"""Names, paths, routes and fields in the code; Event words in the __() labels."""
	parts, last = [], 0
	for match in JS_LABEL.finditer(source):
		parts.append(js_code(ctx, path, source[last : match.start()]))
		parts.append(ctx.rules.wording(path, match.group(0)))
		last = match.end()
	parts.append(js_code(ctx, path, source[last:]))
	out = js_function_field(ctx, path, "".join(parts))
	if QR_CARD_PATTERN in out:
		ctx.log.edit(path, "js:qr_card_route", QR_CARD_PATTERN, QR_CARD_BOTH)
		out = out.replace(QR_CARD_PATTERN, QR_CARD_BOTH)
	list_js_function_uses(ctx, path, out)
	return out


def list_js_function_uses(ctx, path: str, text: str) -> None:
	"""Log each use of `function` that may be the field and that no rule renamed, for a person to check."""
	labels = [match.span() for match in JS_LABEL.finditer(text)]
	for match in re.finditer(r"\.function\b|\bfunction\s*:|[\"']function[\"']", text):
		if any(start <= match.start() < end for start, end in labels):
			continue
		line_start = text.rfind("\n", 0, match.start()) + 1
		line_end = text.find("\n", match.end())
		ctx.log.to_review(
			path, text.count("\n", 0, match.start()) + 1, "js:function", text[line_start:line_end]
		)


def js_code(ctx, path: str, text: str) -> str:
	names = ctx.names

	def quoted(match):
		before = text[max(0, match.start() - 12) : match.start()]
		if re.match(r"\s*:", text[match.end() : match.end() + 3]) and not re.search(r"[\[(,]\s*$", before):
			ctx.log.to_review(path, 0, "js:object_key", text[match.start() - 30 : match.end() + 30])
			return match.group(0)
		window = text[max(0, match.start() - 60) : match.start()]
		if is_plain_word_comparison(text, match) or re.search(r"\bsend_to:\s*$", before):
			ctx.log.counts["js:plain_kept"] += 1
			return match.group(0)
		if re.search(r"print\([^)]*,\s*$", window):
			ctx.log.counts["js:print_format_kept"] += 1
			return match.group(0)
		if is_select_option(text, match.start()):
			ctx.log.counts["js:select_option_kept"] += 1
			return match.group(0)
		new = match.group("q") + names.doctypes[match.group("n")] + match.group("q")
		ctx.log.edit(path, "js:quoted", match.group(0), new)
		return new

	text = names.quoted.sub(quoted, text)
	text = names.tab.sub(lambda m: "tab" + names.doctypes[m.group("n")], text)
	text = JS_STRING.sub(lambda match: js_title(ctx, path, match), text)
	text = ctx.rules.records(path, text, "js")
	text = ctx.rules.modules(path, text, "js")
	text = ctx.rules.paths(path, text, "js")
	return ctx.rules.compound_fields(path, text, "js")


def js_title(ctx, path: str, match) -> str:
	"""A title in a plain string, such as a menu item, gets the Event words as the labels do."""
	if not is_title(match.group("text")):
		return match.group(0)
	return match.group("q") + ctx.rules.wording(path, match.group("text")) + match.group("q")


def is_select_option(text: str, start: int) -> bool:
	"""Whether *start* is inside an `options: [...]` array, the plain values of a Select. An option given as
	{value, label} holds a doctype in its value, which changes."""
	opening = text.rfind("[", 0, start)
	return (
		opening >= 0
		and "]" not in text[opening:start]
		and bool(re.search(r"options\s*:\s*$", text[:opening]))
		and not re.search(r"\bvalue\s*:\s*$", text[:start])
	)


def js_function_field(ctx, path: str, text: str) -> str:
	"""The bare field `function` where the code shows it is the field, listed for review elsewhere."""
	names = ctx.names
	owner = names.folder_doctype.get(ctx.old_path(path).split("/")[3]) if "/doctype/" in path else None
	if owner and "function" in names.fields_of(owner):
		text = re.sub(
			r"\b(frm\.doc|doc)\.function\b", lambda m: ctx.rules.js_edit(path, m, m.group(1) + ".event"), text
		)
		text = re.sub(
			r"\b(" + FORM_FIELD_CALLS + r")\(\s*([\"'])function\2",
			lambda m: ctx.rules.js_edit(path, m, f"{m.group(1)}({m.group(2)}event{m.group(2)}"),
			text,
		)
		text = re.sub(
			r"\bfields_dict\.function\b", lambda m: ctx.rules.js_edit(path, m, "fields_dict.event"), text
		)
		text = re.sub(
			r"(?m)^(\s*)function\(frm\)",
			lambda m: ctx.rules.js_edit(path, m, m.group(1) + "event(frm)"),
			text,
		)
	for pattern in (FRAPPE_RECORD_CALL, LIST_ROUTE, ROUTE_OPTIONS):
		text = pattern.sub(lambda match: js_owned_key(ctx, path, match), text)
	return DOC_OBJECT.sub(lambda match: js_doc_object(ctx, path, match), text)


def js_doc_object(ctx, path: str, match) -> str:
	"""`{doctype: "Room Booking", function: ...}`: the field keys of an object that names its doctype."""
	if "function" not in ctx.names.fields_of(match.group("dt")):
		return match.group(0)
	new = re.sub(r"(^|[{,]|\n)(\s*)function(\s*:)", r"\1\2event\3", match.group(0))
	if new != match.group(0):
		ctx.log.edit(path, "js:field", match.group(0), new)
	return new


def js_owned_key(ctx, path: str, match) -> str:
	"""`function:` in the values or filters of a call about a doctype that has the field."""
	if "function" not in ctx.names.fields_of(match.group("dt")):
		return match.group(0)
	new = match.group("head") + "event" + match.group("tail")
	ctx.log.edit(path, "js:field", match.group(0), new)
	return new


# ---------------------------------------------------------------------------------------------- json

JSON_STRING = re.compile(r'"(?:[^"\\]|\\.)*"')
# Keys whose value names a doctype.
DOCTYPE_KEYS = {
	"link_doctype",
	"ref_doctype",
	"reference_doctype",
	"document_type",
	"parent_document_type",
	"doc_type",
	"report_ref_doctype",
	"reference_document",
	"report_reference_doctype",
	"child_doctype",
	"dt",
	"allow",
	"doctype",
	"parenttype",
	"parent",
	"source_type",
	"recipient_type",
	"slide_type",
	"item_type",
	"sends",
}
# Keys whose value is code: an expression, Jinja, HTML, SQL, a path or a route.
CODE_KEYS = {
	"depends_on",
	"mandatory_depends_on",
	"read_only_depends_on",
	"collapsible_depends_on",
	"condition",
	"message",
	"subject",
	"response",
	"response_html",
	"html",
	"javascript",
	"query",
	"script",
	"template",
	"next_step_condition",
	"cc",
	"bcc",
	"url",
	"home_page",
	"route",
	"path",
	"order_by",
	"value",
	"custom_options",
	"method",
	"main_section",
	"main_section_html",
}
# Keys whose value a person reads, where Function becomes Event.
DISPLAY_KEYS = {
	"label",
	"description",
	"title",
	"subtitle",
	"success_message",
	"success_title",
	"action_label",
	"group",
	"message",
	"subject",
	"response",
	"response_html",
	"html",
	"introduction_text",
	"button_label",
	"meta_title",
	"meta_description",
	"intro",
	"placeholder",
	"header",
}
# Keys of a record that name a field of the doctype the record is about.
SUBJECT_FIELD_KEYS = {
	"title_field",
	"sort_field",
	"image_field",
	"timeline_field",
	"sender_field",
	"subject_field",
	"date_changed",
	"value_changed",
	"set_property_after_alert",
	"receiver_by_document_field",
	"aggregate_function_based_on",
	"based_on",
	"value_based_on",
	"group_by_based_on",
	"field_name",
}
# The child tables whose rows' `fieldname` is a field of the record's doctype.
FIELD_ROWS = {"fields", "steps", "web_form_fields", "recipients"}
# The key that tells which doctype a record is about.
SUBJECT_KEYS = {
	"DocType": "name",
	"Report": "ref_doctype",
	"Number Card": "document_type",
	"Dashboard Chart": "document_type",
	"Notification": "document_type",
	"Print Format": "doc_type",
	"Web Form": "doc_type",
	"Form Tour": "reference_doctype",
	"Kanban Board": "reference_doctype",
}
# Record keys that name another record, by the doctype of that record.
RECORD_KEYS = {"report_name": "Report", "number_card_name": "Number Card", "card": "Number Card"}
RECORD_KEYS |= {"step": "Onboarding Step", "form_tour": "Form Tour", "reference_report": "Report"}


def json_strings(value):
	"""Every string in *value*, keys included, in the order they appear in its JSON text."""
	if isinstance(value, dict):
		for key, item in value.items():
			yield key
			yield from json_strings(item)
	elif isinstance(value, list):
		for item in value:
			yield from json_strings(item)
	elif isinstance(value, str):
		yield value


def patch_json(raw: str, old, new) -> str:
	"""*raw* with each string that differs between *old* and *new* replaced in place, layout kept."""
	spans = [match.span() for match in JSON_STRING.finditer(raw)]
	olds, news = list(json_strings(old)), list(json_strings(new))
	assert len(spans) == len(olds) == len(news), "the JSON text and its data do not line up"
	out, last = [], 0
	for (start, end), before, after in zip(spans, olds, news, strict=False):
		if before == after:
			continue
		token = raw[start:end]
		ensure_ascii = "\\u" in token or (raw.isascii() and not re.search(r"[^\x00-\x7f]", after))
		out += [raw[last:start], json.dumps(after, ensure_ascii=ensure_ascii)]
		last = end
	return "".join(out) + raw[last:]


def rewrite_json(ctx, path: str, raw: str) -> str:
	try:
		data = json.loads(raw)
	except ValueError:
		ctx.log.counts["json:unparsable"] += 1
		return raw
	records = data if isinstance(data, list) else [data]
	new_records = []
	for record in records:
		new = JsonRewriter(ctx, path, record).run() if isinstance(record, dict) else record
		if new != record and isinstance(new, dict) and "modified" in new and new.get("doctype") != "DocType":
			new["modified"] = ctx.now
			ctx.log.counts["json:modified"] += 1
		new_records.append(new)
	new_data = new_records if isinstance(data, list) else new_records[0]
	return raw if new_data == data else patch_json(raw, data, new_data)


class JsonRewriter:
	"""Rewrites one record of a JSON file by key: names, fields, records and the words a person reads."""

	def __init__(self, ctx, path: str, record: dict):
		self.ctx, self.names, self.path, self.root = ctx, ctx.names, path, record
		self.kind = record.get("doctype")
		self.is_manual = bool(MANUAL_WORKSPACE.search(path))
		subject_key = SUBJECT_KEYS.get(self.kind) or ("document_type" if "document_type" in record else None)
		self.subject = record.get(subject_key) if subject_key else None
		self.own_fields = {}
		if self.kind == "DocType":
			self.own_fields = {f.get("fieldname"): f for f in record.get("fields", []) if isinstance(f, dict)}

	def run(self) -> dict:
		return self.value(self.root, None, None, ())

	def value(self, value, key, parent, path: tuple):
		if isinstance(value, dict) and key == "column_widths":
			fields = self.names.fields_of(self.subject)
			return {self.edit("field", k, fields.get(k, k)): v for k, v in value.items()}
		if isinstance(value, dict):
			return {k: self.value(v, k, value, (*path, k)) for k, v in value.items()}
		if isinstance(value, list):
			return self.list_value(value, key, parent, path)
		if isinstance(value, str):
			return self.string(value, key, parent, path)
		return value

	def edit(self, kind: str, old: str, new: str) -> str:
		if new != old:
			self.ctx.log.edit(self.path, "json:" + kind, old, new)
		return new

	# -- lists

	def list_value(self, value: list, key, parent, path: tuple) -> list:
		if self.is_filter(value):
			return self.filter_row(value)
		if key == "fields" and len(value) == 2 and all(isinstance(v, str) for v in value):
			if value[1] in self.names.doctypes:
				doctype = value[1]
				field = self.names.fields_of(doctype).get(value[0], value[0])
				return [
					self.edit("report_field", value[0], field),
					self.edit("doctype", doctype, self.names.doctypes[doctype]),
				]
		if key == "field_order" and self.kind == "DocType":
			fields = self.names.fields_of(self.subject)
			return [
				self.edit("field", item, fields.get(item, item)) if isinstance(item, str) else item
				for item in value
			]
		return [self.value(item, key, parent, path) for item in value]

	def is_filter(self, value: list) -> bool:
		"""[doctype, field, operator, ...] about a churchit doctype, or about DocType, as the link_filters of a
		Link to DocType are."""
		doctypes = self.names.doctypes
		return (
			len(value) >= 3
			and isinstance(value[0], str)
			and (value[0] in doctypes or value[0] in doctypes.values() or value[0] == "DocType")
			and isinstance(value[1], str)
			and re.fullmatch(r"[a-z_][a-z0-9_]*", value[1]) is not None
		)

	def filter_row(self, value: list) -> list:
		"""[doctype, field, operator, value, ...]: the doctype, the field and doctype or module values."""
		doctype, field = value[0], value[1]
		fields = self.names.fields_of(doctype)
		new = [self.edit("filter_doctype", doctype, self.names.doctypes.get(doctype, doctype))]
		new.append(self.edit("filter_field", field, fields.get(field, field)))
		rest = value[2:]
		if doctype == "DocType":
			rest = [self.doctype_values(item) for item in rest]
		if field == "module":
			rest = [self.edit("module_filter", item, "Cit%") if item == "Church%" else item for item in rest]
		return new + [
			self.value(item, None, None, ()) if isinstance(item, list | dict) else item for item in rest
		]

	def doctype_values(self, item):
		if isinstance(item, list):
			return [self.doctype_values(element) for element in item]
		if isinstance(item, str) and item in self.names.doctypes:
			return self.edit("filter_value", item, self.names.doctypes[item])
		return item

	# -- strings

	def string(self, value: str, key, parent, path: tuple) -> str:
		if self.is_manual:
			return self.module(value, key)
		top = parent is self.root
		new = self.own_name(value, key, top)
		if new is not None:
			return new
		if key == "module":
			return self.module(value, key)
		if value in self.names.record_names and (key in RECORD_KEYS or key == "link_to"):
			new = self.record_reference(value, key, parent)
			if new != value:
				return new
		if value in self.names.doctypes:
			return self.doctype_name(value, key, parent, top)
		nested = self.nested(value, key)
		if nested is not None:
			return nested
		new = self.field_name(value, key, parent, path, top)
		if new is not None:
			return new
		return self.text(value, key, parent)

	def own_name(self, value: str, key, top: bool) -> str | None:
		"""The record's own name: a renamed record, or a doctype's name."""
		if not top:
			return None
		names = self.names
		if self.kind in names.records and key in ("name", *RECORD_NAME_KEYS.get(self.kind, ())):
			if value in names.records[self.kind]:
				return self.edit("record_name", value, names.records[self.kind][value])
		if self.kind == "DocType" and key == "name" and value in names.doctypes:
			return self.edit("doctype_name", value, names.doctypes[value])
		return None

	def module(self, value: str, key) -> str:
		if key == "module" and value in self.names.modules:
			return self.edit("module", value, self.names.modules[value])
		return value

	def doctype_name(self, value: str, key, parent, top: bool) -> str:
		new = self.names.doctypes[value]
		fieldtype = parent.get("fieldtype") if isinstance(parent, dict) else None
		if key == "options" and fieldtype in ("Link", "Table", "Table MultiSelect"):
			return self.edit("options", value, new)
		if key == "default" and fieldtype == "Link" and parent.get("options") == "DocType":
			return self.edit("default", value, new)
		if key == "link_to" and isinstance(parent, dict):
			if (parent.get("link_type") or parent.get("type")) == "DocType":
				return self.edit("link_to", value, new)
			self.ctx.log.counts["json:kept:link_to"] += 1
			return value
		if key in DOCTYPE_KEYS and not (top and key == "name"):
			return self.edit(key, value, new)
		self.ctx.log.counts[f"json:kept:{key}"] += 1
		is_display = key in DISPLAY_KEYS and not (top and self.is_named_by(key))
		return self.ctx.rules.wording(self.path, value) if is_display else value

	def record_reference(self, value: str, key, parent) -> str:
		kind = RECORD_KEYS.get(key)
		if key == "link_to" and isinstance(parent, dict):
			kind = parent.get("link_type") or parent.get("type")
		new = self.names.records.get(kind, {}).get(value)
		return self.edit("record_reference", value, new) if new else value

	def nested(self, value: str, key) -> str | None:
		"""A string that holds JSON: rewrite its strings and keep its layout."""
		stripped = value.strip()
		if not (stripped[:1] in "[{" and stripped[-1:] in "]}"):
			return None
		try:
			inner = json.loads(stripped)
		except ValueError:
			return None
		new = self.value(inner, key, None, ())
		return value if new == inner else patch_json(value, inner, new)

	def field_name(self, value: str, key, parent, path: tuple, top: bool) -> str | None:
		"""A string that names a field: the record's own, or the field of a doctype it names."""
		subject_fields = self.names.fields_of(self.subject)
		if key == "fieldname" and len(path) >= 2 and path[0] in FIELD_ROWS:
			return self.edit("field", value, subject_fields.get(value, value))
		if top and key in SUBJECT_FIELD_KEYS:
			return self.edit("field", value, subject_fields.get(value, value))
		if top and key == "search_fields" and subject_fields:
			pattern = r"(?<![\w])(" + alternation(subject_fields) + r")(?![\w])"
			return self.edit("field", value, re.sub(pattern, lambda m: subject_fields[m.group(1)], value))
		if key == "link_fieldname" and isinstance(parent, dict):
			return self.edit(
				"field", value, self.names.fields_of(parent.get("link_doctype")).get(value, value)
			)
		if key == "fetch_from" and "." in value:
			return self.edit("fetch_from", value, self.fetch_from(value))
		if key == "options" and isinstance(parent, dict) and parent.get("fieldtype") == "Dynamic Link":
			return self.edit("field", value, subject_fields.get(value, value))
		if key == "options" and isinstance(parent, dict) and parent.get("fieldtype") == "Select":
			return self.select_options(value, parent)
		if key in ("depends_on", "mandatory_depends_on", "read_only_depends_on") and value in subject_fields:
			return self.edit("field", value, subject_fields[value])
		return None

	def fetch_from(self, value: str) -> str:
		link, field = value.split(".", 1)
		target = (self.own_fields.get(link) or {}).get("options")
		new_link = self.names.fields_of(self.subject).get(link, link)
		return new_link + "." + self.names.fields_of(target).get(field, field)

	def select_options(self, value: str, parent: dict) -> str:
		"""A Select that stores doctype names (GL Account Mapping's mapping_for) gets the new names."""
		if not (self.subject == "GL Account Mapping" and parent.get("fieldname") == "mapping_for"):
			return value
		return self.edit(
			"select_options", value, "\n".join(self.names.doctypes.get(o, o) for o in value.split("\n"))
		)

	def text(self, value: str, key, parent) -> str:
		rules, new = self.ctx.rules, value
		if key in ("script", "javascript"):
			new = rewrite_js(self.ctx, self.path, new)
		elif key in CODE_KEYS and ("{{" in new or "{%" in new):
			new = self.jinja(new)
		elif key in CODE_KEYS:
			new = rules.code(self.path, new, "json", keep=is_plain_word_comparison)
			new = rules.modules(self.path, new, "json")
			new = rules.compound_fields(self.path, new, "json")
			new = rules.doc_fields(self.path, new, "json", self.subject)
		else:
			new = rules.paths(self.path, new, "json")
		if key in DISPLAY_KEYS and not (
			parent is self.root and key in ("name", "title", "label") and self.is_named_by(key)
		):
			new = rules.wording(self.path, new)
		return new

	def jinja(self, text: str) -> str:
		"""HTML and Jinja: the code in the Jinja blocks, the labels in them kept."""
		out = JINJA.sub(lambda m: jinja_code(self.ctx, self.path, m.group(0), self.subject), text)
		out = DATA_ATTRIBUTE.sub(lambda match: data_attribute(self.ctx, self.path, match), out)
		return self.ctx.rules.paths(self.path, out, "json")

	def is_named_by(self, key: str) -> bool:
		"""Whether *key* holds the record's name, which only a record rename changes."""
		return (self.kind, key) in {("Workspace", "label"), ("Workspace", "title"), ("Form Tour", "title")}


# ---------------------------------------------------------------------------------------------- templates

JINJA = re.compile(r"\{\{.*?\}\}|\{%.*?%\}", re.S)
JINJA_LABEL = re.compile(r"\b_\(\s*(?P<q>[\"'])(?P<body>(?:\\.|(?!(?P=q)).)*)(?P=q)", re.S)
SCRIPT = re.compile(r"(?P<open><script\b[^>]*>)(?P<body>.*?)(?P<close></script>)", re.S | re.I)
SCRIPT_OR_STYLE = re.compile(r"(<script\b.*?</script>|<style\b.*?</style>)", re.S | re.I)
DATA_ATTRIBUTE = re.compile(r"(?P<open>data-(?:live|doctype)=(?P<q>[\"']))(?P<n>[^\"']+)(?P=q)")
# (path with the old folder names): the doctype of `doc` in a print template that its Print Format names.
TEMPLATE_DOCTYPES = {
	"churchit/templates/print_formats/name_tag.html": "Function Check-In",
	"churchit/templates/print_formats/name_tag.zpl": "Function Check-In",
	"churchit/templates/print_formats/volunteer_name_tag.html": "Ministry Team Assignment",
	"churchit/templates/print_formats/bulletin.html": "Bulletin",
}


def rewrite_template(ctx, path: str, source: str, doctype: str | None = None) -> str:
	"""Jinja and HTML: the code in Jinja and scripts, data attributes, and the words of the text."""
	doctype = doctype or TEMPLATE_DOCTYPES.get(ctx.old_path(path)) or sibling_doctype(ctx, path)
	out = JINJA.sub(lambda match: jinja_code(ctx, path, match.group(0), doctype), source)
	out = SCRIPT.sub(
		lambda m: m.group("open") + rewrite_js(ctx, path, m.group("body")) + m.group("close"), out
	)
	out = DATA_ATTRIBUTE.sub(lambda match: data_attribute(ctx, path, match), out)
	parts = SCRIPT_OR_STYLE.split(out)
	for index in range(0, len(parts), 2):
		parts[index] = ctx.rules.wording(path, parts[index])
	return ctx.rules.paths(path, "".join(parts), "html")


def sibling_doctype(ctx, path: str) -> str | None:
	"""The document_type in the JSON beside a notification template, the doctype of its `doc`."""
	sibling = os.path.join(ctx.root, os.path.splitext(path)[0] + ".json")
	if not os.path.exists(sibling):
		return None
	with open(sibling, encoding="utf-8") as file:
		data = json.load(file)
	return data.get("document_type") if isinstance(data, dict) else None


def jinja_code(ctx, path: str, code: str, doctype: str | None) -> str:
	"""One Jinja block: names and fields in its code, Event words in its labels."""
	parts, last = [], 0
	for match in JINJA_LABEL.finditer(code):
		parts.append(jinja_expression(ctx, path, code[last : match.start()], doctype))
		parts.append(ctx.rules.wording(path, match.group(0)))
		last = match.end()
	parts.append(jinja_expression(ctx, path, code[last:], doctype))
	return "".join(parts)


def jinja_expression(ctx, path: str, code: str, doctype: str | None) -> str:
	rules = ctx.rules
	code = rules.code(path, code, "jinja", keep=is_plain_word_comparison)
	code = rules.modules(path, code, "jinja")
	code = rules.compound_fields(path, code, "jinja")
	code = FRAPPE_CALL_KEY.sub(lambda match: js_owned_key(ctx, path, match), code)
	return rules.doc_fields(path, code, "jinja", doctype)


def data_attribute(ctx, path: str, match) -> str:
	"""data-doctype="Person", or data-live="Sermon,Sermon Series" that lists doctypes with commas."""
	doctypes = ctx.names.doctypes
	item = r"[^,\s](?:[^,]*[^,\s])?"  # one name of the list, without the spaces around it
	listed = re.sub(item, lambda name: doctypes.get(name.group(0), name.group(0)), match.group("n"))
	if listed == match.group("n"):
		return match.group(0)
	new = match.group("open") + listed + match.group("q")
	ctx.log.edit(path, "html:attribute", match.group(0), new)
	return new


# ---------------------------------------------------------------------------------------------- markdown

FENCE = re.compile(r"^\s*(```|~~~)")
INLINE_CODE = re.compile(r"``.+?``|`[^`\n]+`")


def rewrite_markdown(ctx, path: str, source: str) -> str:
	"""Code only: fenced blocks and inline code get the code rules, and paths change everywhere."""
	lines, is_fenced = [], False
	for line in source.split("\n"):
		if FENCE.match(line):
			is_fenced = not is_fenced
		elif is_fenced:
			line = markdown_code(ctx, path, line)
		else:
			line = INLINE_CODE.sub(lambda match: markdown_code(ctx, path, match.group(0)), line)
		lines.append(line)
	return ctx.rules.paths(path, "\n".join(lines), "md")


def markdown_code(ctx, path: str, code: str) -> str:
	code = ctx.rules.code(path, code, "md", keep=is_plain_word_comparison)
	code = ctx.rules.modules(path, code, "md")
	return ctx.rules.compound_fields(path, code, "md", kept_names(ctx.old_path(path)))


def is_notification_template(path: str) -> bool:
	parts = path.split("/")
	return path.endswith(".md") and len(parts) >= 2 and parts[-1] == parts[-2] + ".md"


# ---------------------------------------------------------------------------------------------- moves


def plan_moves(ctx) -> list[tuple[str, str]]:
	"""Each (old path, new path) that `git mv` makes, inner moves first, for the paths that exist."""
	names, moves = ctx.names, []
	for module in sorted(set(names.module_folders) | set(names.module_folders.values())):
		base = f"churchit/{module}"
		for old, new in sorted(names.folders.items()):
			moves += folder_moves(ctx, f"{base}/doctype", old, new, ("", "test_"), FILE_SUFFIXES)
		for kind, folder in RECORD_FOLDERS.items():
			for old, new in sorted(names.record_folders[kind].items()):
				moves += folder_moves(ctx, f"{base}/{folder}", old, new, ("", "test_"), ())
	for old, new in sorted(names.module_folders.items()):
		if os.path.isdir(os.path.join(ctx.root, f"churchit/{old}/{old}_dashboard")):
			moves.append((f"churchit/{old}/{old}_dashboard", f"churchit/{old}/{new}_dashboard"))
	for old, new in sorted(names.folders.items()):
		if os.path.exists(os.path.join(ctx.root, f"churchit/fixtures/{old}.json")):
			moves.append((f"churchit/fixtures/{old}.json", f"churchit/fixtures/{new}.json"))
	for old, new in sorted(names.module_folders.items()):
		if os.path.isdir(os.path.join(ctx.root, f"churchit/{old}")):
			moves.append((f"churchit/{old}", f"churchit/{new}"))
	return moves


def folder_moves(ctx, base: str, old: str, new: str, prefixes, suffixes) -> list[tuple[str, str]]:
	"""Move *base*/*old* to *base*/*new*, and its own files named after it."""
	folder = os.path.join(ctx.root, base, old)
	if not os.path.isdir(folder):
		return []
	moves = [(f"{base}/{old}", f"{base}/{new}")]
	for file in sorted(os.listdir(folder)):
		stem, extension = os.path.splitext(file)
		for prefix in prefixes:
			for suffix in ("", *suffixes):
				if stem == f"{prefix}{old}{suffix}" and extension in MOVED_EXTENSIONS:
					moves.append((f"{base}/{new}/{file}", f"{base}/{new}/{prefix}{new}{suffix}{extension}"))
	return moves


def git_mv(root: str, source: str, target: str) -> None:
	"""`git mv` *source* to *target*; a target left over as bytecode caches only is removed first."""
	full = os.path.join(root, target)
	if os.path.isdir(full) and all(
		"__pycache__" in path.split(os.sep) for path, _dirs, files in os.walk(full) for _file in files
	):
		shutil.rmtree(full)
	if os.path.exists(full):
		raise SystemExit(f"{target} exists already, so {source} cannot move there")
	# Static git argv, no shell, no interpolated user input: reviewed safe.
	subprocess.run(["git", "-C", root, "mv", source, target], check=True)  # nosemgrep: frappe-subprocess-exec


# ---------------------------------------------------------------------------------------------- run


class Context:
	"""One run: the names, the rules, the log, the tree to rewrite and what the hooks say."""

	def __init__(self, root: str, rename_map, now: str):
		self.root, self.now = root, now
		self.names = Names(rename_map)
		self.log = Log()
		self.rules = Rules(self.names, self.log)
		self.reverse = self.reverse_folders()
		self.hooks = self.read_doc_event_hooks()
		self.forwarders, self.doctype_constants, self.label_texts = {}, {}, set()
		self.doc_helpers, self.shared_doc_helpers = {}, {}  # by (path, name), and by name where one doctype
		self.read_doctypes()

	def read_labels(self, sources: dict[str, str]) -> None:
		"""`label_texts`: the user-facing strings that hold the word Function, from _() and __() and the
		display keys of JSON, so that a test's expected message changes with them."""
		texts = set()
		for path, source in sources.items():
			if path.endswith((".py", ".js", ".vue", ".ts", ".html")):
				texts |= {match.group(2) for match in LABEL_TEXT.finditer(source)}
			elif path.endswith(".json"):
				try:
					texts |= set(display_strings(json.loads(source)))
				except ValueError:
					continue
		self.label_texts = {text for text in texts if FUNCTION_WORD.search(text)}

	def is_message_part(self, value: str) -> bool:
		"""Whether *value*, three words or more, is part of a user-facing string with the word Function."""
		if value.count(" ") < 2 or to_event_words(value) == value:
			return False
		return any(value in text for text in self.label_texts)

	def read_doctypes(self) -> None:
		"""`doctype_fields` ({doctype: fieldnames}) and `child_tables` ({(doctype, table field): child
		doctype}) from the doctype JSON, with the old names."""
		reverse = reverse_names(self.names.doctypes)
		old_fields = reverse_names(self.names.fields)
		self.doctype_fields, self.child_tables = defaultdict(set), {}
		for path in glob.glob(os.path.join(self.root, "churchit", "*", "doctype", "*", "*.json")):
			with open(path, encoding="utf-8") as file:
				data = json.load(file)
			if not isinstance(data, dict) or data.get("doctype") != "DocType":
				continue
			if data["name"] not in self.names.doctypes and data["name"] not in reverse:
				raise SystemExit(f"{path}: the doctype {data['name']} has no new name in the rename map")
			doctype = reverse.get(data["name"], data["name"])
			for field in data.get("fields", []):
				fieldname = old_fields.get(field["fieldname"], field["fieldname"])
				self.doctype_fields[doctype].add(fieldname)
				if field.get("fieldtype") in ("Table", "Table MultiSelect"):
					self.child_tables[(doctype, fieldname)] = reverse.get(field["options"], field["options"])

	def reverse_folders(self) -> dict[str, dict]:
		"""{parent folder: {new folder: old folder}}: "" for the modules, "doctype" and each record folder."""
		names = self.names
		reverse = {"": reverse_names(names.module_folders)}
		reverse["doctype"] = reverse_names(names.folders)
		for folder, folders in names.record_folders_by_path.items():
			reverse[folder] = reverse_names(folders)
		return reverse

	def old_path(self, path: str) -> str:
		"""*path* with the old module, doctype and record folder names and their own files, as the keep lists
		name them."""
		parts = path.split("/")
		if len(parts) > 1 and parts[0] == "churchit":
			parts[1] = self.reverse[""].get(parts[1], parts[1])
		for index in range(2, len(parts) - 1):
			old = self.reverse.get(parts[index - 1], {}).get(parts[index])
			if old:
				new, parts[index] = parts[index], old
				parts[index + 1 :] = [
					re.sub(rf"^(test_)?{new}(?=[_.])", rf"\g<1>{old}", part) for part in parts[index + 1 :]
				]
		return "/".join(parts)

	def read_doc_event_hooks(self) -> dict[str, str]:
		"""{module.function: doctype} for each doc_events hook that one doctype names."""
		path = os.path.join(self.root, "churchit", "hooks.py")
		if not os.path.exists(path):
			return {}
		with open(path, encoding="utf-8") as file:
			tree = ast.parse(file.read())
		constants = {
			target.id: node.value.value
			for node in tree.body
			if isinstance(node, ast.Assign) and text_of(node.value) is not None
			for target in node.targets
			if isinstance(target, ast.Name)
		}
		hooks = defaultdict(set)
		for node in tree.body:
			if isinstance(node, ast.Assign) and any(
				getattr(t, "id", "") == "doc_events" for t in node.targets
			):
				for key, events in zip(node.value.keys, node.value.values, strict=False):
					doctype = self.old_doctype(text_of(key))
					for value in ast.walk(events):
						method = text_of(value) or (
							constants.get(value.id) if isinstance(value, ast.Name) else None
						)
						if method and doctype:
							hooks[self.old_dotted(method)].add(doctype)
		return {method: next(iter(doctypes)) for method, doctypes in hooks.items() if len(doctypes) == 1}

	def old_doctype(self, name: str | None) -> str | None:
		reverse = reverse_names(self.names.doctypes)
		return reverse.get(name, name) if name and name != "*" else None

	def old_dotted(self, dotted_path: str) -> str:
		return ".".join(self.old_path(dotted_path.replace(".", "/")).split("/"))

	def hook_doctype(self, old_path: str, function: str) -> str | None:
		module = old_path.removesuffix(".py").replace("/", ".")
		return self.hooks.get(f"{module}.{function}")

	def read_helpers(self, sources: dict[str, str]) -> None:
		"""Find the helpers that make records: those that return one, and those that pass **keywords on to one.

		A helper name that two doctypes share tells nothing, so it is left out.
		"""
		trees = {}
		for path, source in sources.items():
			try:
				trees[self.old_path(path)] = ast.parse(source)
			except SyntaxError:
				continue
		self.doctype_constants = self.find_doctype_constants(trees.values())
		forwarders = defaultdict(set)
		for node in (n for tree in trees.values() for n in ast.walk(tree)):
			if isinstance(node, ast.FunctionDef) and node.args.kwarg:
				doctype = self.forwarded_doctype(node)
				explicit = {a.arg for a in [*node.args.args, *node.args.kwonlyargs]}
				if doctype and not explicit & set(self.names.fields):
					forwarders[node.name].add(doctype)
		self.forwarders = {
			name: doctypes.pop() for name, doctypes in forwarders.items() if len(doctypes) == 1
		}
		for _round in range(2):
			self.find_doc_helpers(trees)

	def find_doctype_constants(self, trees) -> dict[str, str]:
		"""{NAME: doctype} for each module constant that names an old doctype in every module that sets it."""
		found = defaultdict(set)
		for tree in trees:
			for name, value in module_constants(tree).items():
				found[name].add(value)
		return {
			name: values.pop()
			for name, values in found.items()
			if len(values) == 1 and next(iter(values)) in self.names.doctypes
		}

	def find_doc_helpers(self, trees: dict) -> None:
		"""The functions that return a record of one doctype: `doc_helpers` and `shared_doc_helpers`."""
		local, shared = {}, defaultdict(set)
		for path, tree in trees.items():
			types, module = Types(self, tree, path), Scope()
			types.bind_body(tree.body, module)
			for node in ast.walk(tree):
				if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
					returned = types.return_type(node, module)
					if returned and returned[1] == "doc":
						local[(path, node.name)] = returned[0]
						shared[node.name].add(returned[0])
		self.doc_helpers = local
		self.shared_doc_helpers = {
			name: doctypes.pop() for name, doctypes in shared.items() if len(doctypes) == 1
		}

	def forwarded_doctype(self, node) -> str | None:
		keywords = node.args.kwarg.arg
		for call in ast.walk(node):
			if not isinstance(call, ast.Call) or not dotted(call.func).startswith("frappe."):
				continue
			passes = any(k.arg is None and getattr(k.value, "id", "") == keywords for k in call.keywords)
			for argument in call.args:
				if isinstance(argument, ast.Dict):
					passes |= any(
						k is None and getattr(v, "id", "") == keywords
						for k, v in zip(argument.keys, argument.values, strict=False)
					)
			if passes:
				first = call.args[0] if call.args else None
				return text_of(first) or (
					Types(self).dict_doctype(first) if isinstance(first, ast.Dict) else None
				)
		return None


LABEL_TEXT = re.compile(r"\b_{1,2}\(\s*([\"'])((?:\\.|(?!\1).)*)\1", re.S)


def display_strings(value, key=None):
	"""The strings of *value* under a key that a person reads."""
	if isinstance(value, dict):
		for item_key, item in value.items():
			yield from display_strings(item, item_key)
	elif isinstance(value, list):
		for item in value:
			yield from display_strings(item, key)
	elif isinstance(value, str) and key in DISPLAY_KEYS:
		yield value


def list_files(root: str) -> list[str]:
	# Static `git ls-files` argv, no shell, no interpolated user input: reviewed safe.
	files = subprocess.run(["git", "-C", root, "ls-files"], capture_output=True, text=True, check=True).stdout  # nosemgrep: frappe-subprocess-exec
	return [path for path in files.split("\n") if path and is_rewritten(path)]


def is_rewritten(path: str) -> bool:
	if path.startswith(EXCLUDED) or path.endswith(BINARY):
		return False
	return not (path.startswith("docs/") and not path.endswith(".py"))


def rewrite(ctx, path: str, source: str) -> str:
	return apply_code_edits(ctx, path, rewrite_by_type(ctx, path, source))


def rewrite_by_type(ctx, path: str, source: str) -> str:
	if path.endswith(".py"):
		return rewrite_python(ctx, path, source)
	if path.endswith(CODE_FILES):
		return rewrite_js(ctx, path, source)
	if path.endswith(".json"):
		return rewrite_json(ctx, path, source)
	if path.endswith(TEMPLATE_FILES) or is_notification_template(path):
		return rewrite_template(ctx, path, source)
	if path.endswith(".md"):
		return rewrite_markdown(ctx, path, source)
	if path == "churchit/modules.txt":
		return "\n".join(ctx.names.modules.get(line, line) for line in source.split("\n"))
	return ctx.rules.paths(path, source, "other")


def apply_code_edits(ctx, path: str, text: str) -> str:
	"""*text* with the CODE_EDITS of its file; stop when one matches twice, or not at all and is not made."""
	old_path = ctx.old_path(path)
	for edit_path, old, new in CODE_EDITS:
		if edit_path != old_path:
			continue
		count = text.count(old)
		if count != 1 and (count or new not in text):
			raise SystemExit(f"CODE_EDITS: {old!r} matches {count} times in {path}")
		if count:
			ctx.log.edit(path, "code_edit", old, new)
			text = text.replace(old, new)
	return text


def run(ctx, check: bool) -> tuple[dict[str, str], list]:
	"""Rewrite each file and plan the moves; write and move unless *check*."""
	sources = {}
	for path in list_files(ctx.root):
		try:
			with open(os.path.join(ctx.root, path), encoding="utf-8") as file:
				sources[path] = file.read()
		except (UnicodeDecodeError, IsADirectoryError, FileNotFoundError):
			continue
	ctx.read_helpers({path: text for path, text in sources.items() if path.endswith(".py")})
	ctx.read_labels(sources)
	changed = {}
	for path, source in sources.items():
		new = rewrite(ctx, path, source)
		if new != source:
			changed[path] = new
	moves = plan_moves(ctx)
	if not check:
		for path, text in changed.items():
			with open(os.path.join(ctx.root, path), "w", encoding="utf-8") as file:
				file.write(text)
		for source, target in moves:
			git_mv(ctx.root, source, target)
	return changed, moves


def write_logs(ctx, folder: str, changed: dict, moves: list) -> None:
	os.makedirs(folder, exist_ok=True)
	with open(os.path.join(folder, "edits.csv"), "w", newline="", encoding="utf-8") as file:
		csv.writer(file).writerows([("path", "kind", "old", "new"), *ctx.log.rows])
	with open(os.path.join(folder, "moves.csv"), "w", newline="", encoding="utf-8") as file:
		csv.writer(file).writerows([("old", "new"), *moves])
	with open(os.path.join(folder, "review.csv"), "w", newline="", encoding="utf-8") as file:
		csv.writer(file).writerows([("path", "line", "kind", "text"), *ctx.log.review])
	with open(os.path.join(folder, "wording_changes.json"), "w", encoding="utf-8") as file:
		json.dump(get_msgid_changes(ctx), file, indent=1, ensure_ascii=False, sort_keys=True)
	with open(os.path.join(folder, "changed_files.txt"), "w", encoding="utf-8") as file:
		file.write("\n".join(sorted(changed)) + "\n")


def get_msgid_changes(ctx) -> dict:
	"""{old text: new text}: changed user-facing strings and the renamed names; a list where both apply."""
	found = defaultdict(set)
	for old, new in ctx.log.wording.items():
		found[strip_quotes(old)].add(strip_quotes(new))
	names = ctx.names
	for old, new in [*names.doctypes.items(), *names.modules.items(), *names.record_names.items()]:
		found[old].add(new)
	return {old: sorted(news)[0] if len(news) == 1 else sorted(news) for old, news in found.items()}


def strip_quotes(text: str) -> str:
	"""The text of a wording edit: a whole _() or __() call or a quoted literal gives its inner text."""
	match = re.fullmatch(r"(?:_{1,2}\(\s*)?[a-zA-Z]*([\"'`])(.*)\1\)?", text, re.S)
	return match.group(2) if match else text


def summary(ctx, changed: dict, moves: list) -> str:
	counts = ctx.log.counts
	by_type = Counter(os.path.splitext(path)[1] or path for path in changed)
	lines = [f"files changed: {len(changed)}", f"moves: {len(moves)}", f"for review: {len(ctx.log.review)}"]
	lines += [f"changed {extension}: {count}" for extension, count in sorted(by_type.items())]
	lines += [f"{count:6} {kind}" for kind, count in sorted(counts.items())]
	return "\n".join(lines)


def load_map(path: str):
	spec = importlib.util.spec_from_file_location("rename_map", path)
	module = importlib.util.module_from_spec(spec)
	spec.loader.exec_module(module)
	return module


def main() -> int:
	parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
	parser.add_argument("--root", default=SCRIPT_ROOT, help="the churchit checkout to rewrite")
	parser.add_argument("--map", default=os.path.join(SCRIPT_ROOT, MAP_PATH), help="the rename map module")
	parser.add_argument("--check", action="store_true", help="change nothing; exit 1 when a run would")
	parser.add_argument("--log", help="a folder for the edit, move and review logs and wording_changes.json")
	parser.add_argument("--now", default=STAMP, help="the `modified` of each changed record")
	args = parser.parse_args()

	ctx = Context(os.path.abspath(args.root), load_map(args.map), args.now)
	changed, moves = run(ctx, args.check)
	if args.log:
		write_logs(ctx, args.log, changed, moves)
	print(summary(ctx, changed, moves))
	return 1 if args.check and (changed or moves) else 0


if __name__ == "__main__":
	sys.exit(main())
