# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Translation extraction that Frappe's own extractors miss (see babel_extractors.csv)."""

import io
import json
import re

from frappe.gettext.extractors import html_template

# __("...") in a portal .vue file. Frappe's regex reads a call only when it fits on one line and its
# string has no escaped quote, and prettier breaks long calls over several lines.
VUE_CALL = re.compile(r"""\b__\(\s*(?P<quote>["'`])(?P<message>(?:\\.|(?!(?P=quote)).)*?)(?P=quote)""", re.S)
ESCAPE = re.compile(r"\\(.)", re.S)


def extract_print_format(fileobj, keywords, comment_tags, options):
	"""The `_()` strings in a Print Format's Jinja, which lives in its JSON where Frappe does not look."""
	data = json.load(fileobj)
	if not isinstance(data, dict) or data.get("doctype") != "Print Format" or not data.get("html"):
		return
	yield from html_template.extract(io.BytesIO(data["html"].encode()), keywords, comment_tags, options)


def extract_vue(fileobj, keywords, comment_tags, options):
	"""The first argument of each `__()` call in a Vue file, wherever its arguments break lines."""
	code = fileobj.read().decode("utf-8")
	for match in VUE_CALL.finditer(code):
		message = match.group("message")
		if match.group("quote") == "`" and "${" in message:
			continue
		yield code.count("\n", 0, match.start()) + 1, "_", ESCAPE.sub(r"\1", message), []


def extract_form_tour(fileobj, keywords, comment_tags, options):
	"""The title of a Form Tour and of each step, and each step's description, which the desk passes to `__()`."""
	data = json.load(fileobj)
	if not isinstance(data, dict) or data.get("doctype") != "Form Tour":
		return
	name = data["name"]
	strings = [("Title of the Form Tour", data.get("title"))]
	for step in data.get("steps", []):
		strings.append(("Title of a step in the Form Tour", step.get("title")))
		strings.append(("Description of a step in the Form Tour", step.get("description")))
	for kind, message in strings:
		if message:
			yield 1, "_", message, [f"{kind} '{name}'"]
