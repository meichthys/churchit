# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Churchit's own AI actions on people: describe a list, brief me, draft a note, map an import,
explain a possible duplicate and suggest data quality fixes.

Each action is a POST from a desk button. It checks the caller's rights on what it reads, builds the
prompt from the fields named beside it and starts a run through churchit.ai.runner, which picks
Writer or Private Work from the doctypes the prompt holds and checks the model's label. The answer
reaches the caller's browser only through the check named for the run, which runs as the caller and
keeps what the caller could choose in the desk. Nothing is saved by itself: a note draft opens as an
unsaved form through churchit.ai.drafts, and a mapping waits in the import form for its save. AI never
merges people: the duplicate explanation has no merge button, and a quality fix is saved by the
person, one ticked row at a time, through frappe.client.set_value.
"""

import json
from datetime import date
from typing import get_args
from urllib.parse import unquote

import frappe
from frappe import _
from frappe.core.doctype.access_log.access_log import make_access_log
from frappe.model import get_permitted_fields, no_value_fields
from frappe.permissions import SYSTEM_USER_ROLE
from frappe.rate_limiter import rate_limit
from frappe.utils import (
	cint,
	escape_html,
	get_url_to_form,
	today,
	validate_email_address,
	validate_phone_number,
)
from frappe.utils.data import TimespanOptions

from churchit.ai import opt_outs, runner
from churchit.ai.switch import require_ai
from churchit.cit_people import ai as people_ai
from churchit.cit_people import notes
from churchit.cit_people.followup import CARD
from churchit.cit_people.matching import POSSIBLE_DUPLICATE, WEIGHTS, get_match_threshold
from churchit.cit_people.merge import get_merge_choices
from churchit.cit_people.report.people_data_quality.people_data_quality import (
	INVALID_EMAIL,
	INVALID_PHONE,
	PHONE_DIGITS_RANGE,
)
from churchit.contacts import EMAIL_FIELD, PHONE_FIELD, phone_digits
from churchit.dashboard import count_people

RUNS_AN_HOUR = 20
HOUR = 60 * 60
DESCRIBE_PEOPLE = "Describe people"
BRIEF_ME = "Brief me"
NOTE_DRAFT = "Note draft"
IMPORT_MAPPING = "Import mapping"
DUPLICATE_EXPLANATION = "Duplicate explanation"
QUALITY_FIXES = "Data quality fixes"
DATA_QUALITY = "People Data Quality"
CHECKS = "churchit.cit_people.ai_actions"
MAX_REQUEST = 1000
MAX_DICTATION = 6000
MAX_CHOICES = 200
MAX_SUMMARY = 2000
MAX_TEXT = 6000
# The Person and table fields a description filters on; the others hold text, files or layout.
FILTER_TYPES = ("Check", "Data", "Date", "Datetime", "Int", "Link", "Select")
# The only doctypes whose names a description gets as Link values: choices the church sets up. A Link
# to any other doctype, such as Person, Family, User or Address, names no value.
CHOICE_DOCTYPES = (
	"Cit Address Type",
	"Cit Church",
	"Cit Skill",
	"Cit Email Type",
	"Cit Group",
	"Cit Inactive Reason",
	"Cit Life Event Type",
	"Cit Marital Status",
	"Cit Member Status",
	"Cit Membership Type",
	"Cit Ministry",
	"Cit Ministry Team Position",
	"Cit Person Relation Type",
	"Cit Phone Type",
	"Cit Position Type",
	"Salutation",
)
# What a briefing sends: each part of churchit.cit_people.ai's briefing, and the doctype of the
# records in it. records holds timeline cards, whose doctypes come from their links (RECORD_DOCTYPES).
BRIEF_PARTS = {
	"Cit Person": {
		"summary": "Cit Person",
		"household": "Cit Family",
		"groups": "Cit Person",
		"ministry_teams": "Cit Person",
		"team_positions": "Cit Person",
		"open_follow_ups": CARD,
		"records": "Cit Person",
	},
	"Cit Group": {
		"summary": "Cit Group",
		"member_count": "Cit Group",
		"members": "Cit Person",
		"leaders": "Cit Person",
		"meetings": "Cit Event",
		"open_join_requests": "Cit Group Join Request",
	},
}
RECORD_DOCTYPES = (
	"Cit Visitation Log",
	"Cit Care Request",
	"Cit Member Transfer",
	"Cit Connection Card",
	"Cit Person Note",
)
# The parts of a briefing that list people, each row naming one in "person".
PEOPLE_PARTS = ("household", "members", "leaders", "open_join_requests")
# Person summary fields that churchit works out from giving, care and background check records
# (cit_people/summaries), and those records' doctype. A field of no value says nothing and is left out.
SUMMARY_SOURCES = {
	"first_gift_on": "Cit Collection",
	"last_gift_on": "Cit Collection",
	"is_lapsed_giver": "Cit Collection",
	"open_care_requests": "Cit Care Request",
	"last_visited_on": "Cit Visitation Log",
	"background_check_status": "Cit Background Check",
	"background_check_expires_on": "Cit Background Check",
}
# What a note draft fills, the field that holds its text, and the check of its answer.
NOTE_DRAFTS = {
	"Cit Person Note": {
		"fields": ("category", "contact_method", "noted_on", "note"),
		"text": "note",
		"check": f"{CHECKS}.check_person_note",
	},
	"Cit Visitation Log": {
		"fields": ("visit_type", "visit_date", "status", "duration_minutes", "follow_up_needed", "notes"),
		"text": "notes",
		"check": f"{CHECKS}.check_visitation_log",
	},
}
# How the shape of a note answer shows each field type; any other field takes text.
EXAMPLES = {"Date": "YYYY-MM-DD", "Int": 0, "Check": False}
SOURCE_TITLES = ("title", "full_name", "person_name", "workflow", "text")
JSON_ONLY = "Answer with one JSON object and nothing else."

DESCRIBE_INSTRUCTIONS = """Turn the description of people in the data block into filters on Person, the church's directory.
{json_only} Shape: {{"filters": [[doctype, fieldname, operator, value], ...]}}.
doctype is Person or one of the tables below. Use only the fields and values listed; for a value listed as name (title), use the name. Operators: =, !=, >, <, >=, <=, like, not like, in, not in, is (value "set" or "not set"), between (value [from, to]) and Timespan (a value from the Timespan list). Dates are YYYY-MM-DD; today is {today}. Use at most 10 filters, and leave out what the fields cannot express."""

BRIEF_INSTRUCTIONS = """Write a short briefing for church staff about the {subject} in the data block, from those facts only.
{json_only} Shape: {{"summary": "..."}}, plain text of at most 120 words.
Give facts with their dates. Do not judge, label, score, rank or guess about anyone's faith, health, character or worth, and give no advice. Leave out what the data does not say."""

NOTE_INSTRUCTIONS = """Turn the notes in the data block, which a church worker dictated after talking with a person, into a {doctype} draft.
{json_only} Shape: {shape}.
Use only the values listed for each field, or leave the field out. Dates are YYYY-MM-DD; today is {today}, and a date the notes do not give is today. Write the {text_field} as clear sentences that keep every fact of the notes and add none.
Values: {choices}"""

# A duplicate explanation sends the reasons of the match with their WEIGHTS and the two values of each
# field that get_merge_choices offers, without health fields, the envelope number (giving), files and
# links to another person, household, user or address.
DUPLICATE_LEFT_OUT_FIELDS = (*runner.PERSON_HEALTH_FIELDS, "envelope_number")
DUPLICATE_LINKS = ("Cit Person", "Cit Family", "User", "Address")
DUPLICATE_FILE_TYPES = ("Attach", "Attach Image")
MAX_SENTENCES = 4
MAX_SENTENCE = 300
# The People Data Quality problems that a fix can correct: the Person table and the value field.
QUALITY_TABLES = {INVALID_EMAIL: (EMAIL_FIELD, "email_address"), INVALID_PHONE: (PHONE_FIELD, "phone_number")}
MAX_FIXES = 50

DUPLICATE_INSTRUCTIONS = """Explain to church staff why two person records, A and B, may be one person, from the match evidence in the data block. The matcher adds the points of each reason that agrees, up to 100, then takes away the points of each conflict.
{json_only} Shape: {{"pair": "{pair}", "explanation": ["<sentence>", ...], "keep": [{{"field": "<fieldname>", "value": "<value>"}}, ...]}}.
Write at most {sentences} plain sentences, and never say for certain that they are or are not one person. For each field that differs, give the value of A or the value of B to keep, copied exactly, or leave the field out."""

QUALITY_INSTRUCTIONS = """Each row in the data block is an email address or a phone number of a church's directory that is not valid.
{json_only} Shape: {{"fixes": [{{"person": "<person>", "row": "<row>", "value": "<the corrected value>"}}, ...]}}.
Correct a value only when its typing mistake is clear, such as a comma for a dot, a space or a missing @, and keep the person and row of the data. Leave out a row you cannot correct. Never make up an address or a number."""

IMPORT_INSTRUCTIONS = """Match each spreadsheet heading in the data block to a field of the import "{doctype}".
{json_only} Shape: {{"import": "{doctype}", "mapping": [{{"column": <the heading's number>, "field": "<fieldname>"}}, ...]}}.
Use only the fieldnames listed, each at most once. Leave out a heading that matches no field.
Fields: {fields}"""


@frappe.whitelist(methods=["POST"])
@rate_limit(limit=RUNS_AN_HOUR, seconds=HOUR, user_based=True)
def describe_people(text: str) -> dict:
	"""Start an AI run that turns a description of people into People list filters. Changes data.

	The prompt holds the description, the Person fields you may read with their labels and choices,
	and the names of groups, ministries and skills; never a person. The answer comes to your browser
	as the filters in plain words with their count, checked as get_smart_list_url checks them.
	"""
	require_ai()
	frappe.only_for(SYSTEM_USER_ROLE, message=True)
	frappe.has_permission("Cit Person", throw=True)
	request = check_text(text, MAX_REQUEST)
	instructions = DESCRIBE_INSTRUCTIONS.format(json_only=JSON_ONLY, today=today())
	prompt = "\n\n".join((instructions, get_person_schema(), runner.wrap_data(request, "description")))
	return runner.start(DESCRIBE_PEOPLE, prompt, check=f"{CHECKS}.check_people_filters")


def get_person_schema() -> str:
	"""The Person fields and table fields the caller may filter on, with labels, choices and Timespan values."""
	person = frappe.get_meta("Cit Person")
	lines = ["Person fields:"]
	lines += get_field_lines("Cit Person", get_permitted_fields("Cit Person"))
	for table in person.get_table_fields():
		if table.permlevel in person.get_permlevel_access("read") and frappe.has_permission(
			table.options, parent_doctype="Cit Person"
		):
			lines.append(f"Table {table.options} ({table.label}):")
			lines += get_field_lines(
				table.options, get_permitted_fields(table.options, parenttype="Cit Person")
			)
	lines.append("Timespan values: " + ", ".join(get_args(TimespanOptions)))
	return "\n".join(lines)


def get_field_lines(doctype: str, readable: list[str]) -> list[str]:
	"""One line per field of *doctype* in *readable* that a filter can use, as fieldname: label (type: choices)."""
	lines = []
	for df in frappe.get_meta(doctype).fields:
		usable = (
			df.fieldtype in FILTER_TYPES and not df.hidden and df.fieldname not in runner.PERSON_HEALTH_FIELDS
		)
		if usable and df.fieldname in readable:
			lines.append(f"- {df.fieldname}: {df.label} ({df.fieldtype}{get_choices_text(df)})")
	return lines


def get_choices_text(df) -> str:
	"""The values a Select or Link field takes, as ": a, b"; a Link outside CHOICE_DOCTYPES names none."""
	if df.fieldtype == "Select":
		values = [option for option in (df.options or "").split("\n") if option]
	elif df.fieldtype == "Link" and df.options in CHOICE_DOCTYPES and frappe.has_permission(df.options):
		values = get_link_values(df.options)
	else:
		return f" to {df.options}" if df.fieldtype == "Link" else ""
	return ": " + ", ".join(values)


def get_link_values(doctype: str) -> list[str]:
	"""The records of *doctype* the caller may read, as name, or "name (title)" when it has a title field."""
	title = frappe.get_meta(doctype).title_field
	fields = ["name", title] if title and title != "name" else ["name"]
	rows = frappe.get_list(doctype, fields=fields, order_by="name asc", limit=MAX_CHOICES, as_list=True)
	return [
		f"{row[0]} ({row[1]})" if len(row) > 1 and row[1] and row[1] != row[0] else row[0] for row in rows
	]


def check_people_filters(answer: dict) -> dict:
	"""The runner's check for describe_people: the filters as get_smart_list_url checks and counts them.

	Returns filters (living people only unless a filter names is_deceased, in the reader's churches),
	count, words (each filter in plain words) and notes (the limits the filters add).
	"""
	filters = answer.get("filters") if isinstance(answer, dict) else None
	if not filters:
		frappe.throw(_("The AI found no filters in the description. Describe the people another way."))
	rows = people_ai.validate_person_filters(filters)[0]
	notes = []
	if not any(row[1] == "is_deceased" for row in rows):
		rows.insert(0, people_ai.LIVING)
		notes.append(_("Living people only."))
	scoped = people_ai.in_readers_churches(rows)
	if len(scoped) > len(rows):
		notes.append(_("Only the churches you may see."))
	return {
		"filters": scoped,
		"count": count_people(rows)["value"],
		"words": [people_ai.describe_filter(row) for row in rows if row != people_ai.LIVING],
		"notes": notes,
	}


@frappe.whitelist(methods=["POST"])
@rate_limit(limit=RUNS_AN_HOUR, seconds=HOUR, user_based=True)
def brief(doctype: str, name: str) -> dict:
	"""Start an AI run that summarizes a Person or a Group from what you may read about it. Changes data.

	The prompt holds the briefing that get_person_briefing or get_group_briefing gives you, which the
	Access Log keeps, without links and medical or emergency contact fields, and without the people and
	records that keep away from churchit's AI (a person or group that does is refused). A briefing that
	holds a record of a private doctype (Church AI Settings) runs on Private Work. Returns token and
	sources, the records the briefing used; the summary comes to your browser and is never stored.
	"""
	require_ai()
	frappe.only_for(SYSTEM_USER_ROLE, message=True)
	if doctype not in BRIEF_PARTS:
		frappe.throw(_("Brief Me works on a person or a group."))
	frappe.has_permission(doctype, doc=name, throw=True)
	opt_outs.refuse_kept_away(doctype, name)
	briefing = without_kept_away(get_briefing(doctype, name))
	facts = get_brief_facts(doctype, briefing)
	instructions = BRIEF_INSTRUCTIONS.format(
		subject=doctype.removeprefix("Cit ").lower(), json_only=JSON_ONLY
	)
	data = runner.wrap_data(json.dumps(facts, default=str, indent=1), "briefing")
	run = runner.start(
		BRIEF_ME,
		f"{instructions}\n\n{data}",
		sends=tuple(sorted(get_brief_sends(doctype, briefing, facts))),
		reference_doctype=doctype,
		reference_name=name,
		check=f"{CHECKS}.check_brief",
	)
	return {**run, "sources": get_sources(list(briefing.values()))}


def get_briefing(doctype: str, name: str) -> dict:
	"""The office briefing of a Person or a Group, read as the caller; it writes its own Access Log row."""
	if doctype == "Cit Person":
		return people_ai.get_person_briefing(name)
	return people_ai.get_group_briefing(name)


def without_kept_away(briefing: dict) -> dict:
	"""*briefing* without what churchit's AI features leave out (churchit.ai.opt_outs): each person who
	keeps their details out of AI or whose church keeps away from AI, the spouse among them, and each
	follow-up card and timeline card of a church that keeps away."""
	kept = opt_outs.get_kept_away_records(get_brief_records(briefing))
	briefing = dict(briefing)
	for part in (*PEOPLE_PARTS, "open_follow_ups"):
		if briefing.get(part):
			briefing[part] = [row for row in briefing[part] if get_row_record(part, row) not in kept]
	if briefing.get("records"):
		rows = [row for row in briefing["records"]["rows"] if get_card_record(row) not in kept]
		briefing["records"] = {**briefing["records"], "rows": rows}
	summary = briefing.get("summary") or {}
	if ("Cit Person", summary.get("spouse")) in kept:
		briefing["summary"] = {key: value for key, value in summary.items() if key != "spouse"}
	return briefing


def get_brief_records(briefing: dict) -> list[tuple[str, str]]:
	"""(doctype, name) of each person and record that *briefing* lists."""
	records = [
		get_row_record(part, row)
		for part in (*PEOPLE_PARTS, "open_follow_ups")
		for row in briefing.get(part) or []
	]
	records += [get_card_record(row) for row in (briefing.get("records") or {}).get("rows", [])]
	records.append(("Cit Person", (briefing.get("summary") or {}).get("spouse")))
	return [record for record in records if record and record[1]]


def get_row_record(part: str, row: dict) -> tuple[str, str]:
	return (CARD, row["name"]) if part == "open_follow_ups" else ("Cit Person", row["person"])


def get_card_record(card: dict) -> tuple[str, str] | None:
	"""(doctype, name) of the record a timeline card links to, for a doctype of RECORD_DOCTYPES."""
	url = card.get("url") or ""
	for doctype in RECORD_DOCTYPES:
		prefix = f"{get_url_to_form(doctype)}/"
		if url.startswith(prefix):
			return doctype, unquote(url[len(prefix) :])
	return None


def get_brief_facts(doctype: str, briefing: dict) -> dict:
	"""The parts of *briefing* that BRIEF_PARTS names and that hold something, without links or health fields."""
	facts = {}
	for part in BRIEF_PARTS[doctype]:
		value = briefing.get(part)
		if part == "records":
			value = value["rows"]
		if value:
			facts[part] = without_links(value)
	if "summary" in facts:
		facts["summary"] = {
			key: value
			for key, value in facts["summary"].items()
			if key not in runner.PERSON_HEALTH_FIELDS and (value or key not in SUMMARY_SOURCES)
		}
	return facts


def without_links(value):
	"""*value* with every "url" key left out, at any depth."""
	if isinstance(value, dict):
		return {key: without_links(item) for key, item in value.items() if key != "url"}
	if isinstance(value, list):
		return [without_links(item) for item in value]
	return value


def get_brief_sends(doctype: str, briefing: dict, facts: dict) -> set[str]:
	"""The doctypes of the records *facts* holds; a summary field's doctype comes from SUMMARY_SOURCES
	and a timeline card's from its link."""
	sends = {BRIEF_PARTS[doctype][part] for part in facts}
	sends |= {SUMMARY_SOURCES[key] for key in facts.get("summary", {}) if key in SUMMARY_SOURCES}
	cards = briefing.get("records", {}).get("rows", []) if "records" in facts else []
	return sends | {record[0] for card in cards if (record := get_card_record(card))}


def get_sources(value) -> list[dict]:
	"""Each record *value* links to, at any depth, as title and url, for the dialog's Why line."""
	if isinstance(value, list):
		return [source for item in value for source in get_sources(item)]
	if not isinstance(value, dict):
		return []
	nested = [source for item in value.values() for source in get_sources(item)]
	if not value.get("url"):
		return nested
	title = next((value[key] for key in SOURCE_TITLES if value.get(key)), value.get("name"))
	return [{"title": str(title)[:80], "url": value["url"]}, *nested]


def check_brief(answer: dict) -> dict:
	"""The runner's check for brief: the summary as plain text."""
	summary = answer.get("summary") if isinstance(answer, dict) else None
	if not isinstance(summary, str) or not summary.strip():
		frappe.throw(_("The AI wrote no summary."))
	return {"summary": summary.strip()[:MAX_SUMMARY]}


@frappe.whitelist(methods=["POST"])
@rate_limit(limit=RUNS_AN_HOUR, seconds=HOUR, user_based=True)
def draft_note(person: str, text: str, doctype: str = "Cit Person Note") -> dict:
	"""Start an AI run that turns dictated notes about a person into a Person Note or Visitation Log draft. Changes data.

	The prompt holds the notes and the categories, contact methods, visit types and statuses you may
	choose; never the person's record. A Person Note offers only the categories you may add a note
	in. A person who keeps their details out of churchit's AI is refused. The answer comes to your
	browser as the draft's fields; Use opens them in an unsaved form.
	"""
	require_ai()
	frappe.only_for(SYSTEM_USER_ROLE, message=True)
	if doctype not in NOTE_DRAFTS:
		frappe.throw(_("Draft a Person Note or a Visitation Log."))
	frappe.has_permission("Cit Person", doc=person, throw=True)
	frappe.has_permission(doctype, "create", throw=True)
	opt_outs.refuse_kept_away("Cit Person", person)
	dictation = check_text(text, MAX_DICTATION)
	choices = get_note_choices(doctype)
	if doctype == "Cit Person Note" and not choices["category"]:
		frappe.throw(_("You may not add a note in any category."), frappe.PermissionError)

	draft = NOTE_DRAFTS[doctype]
	instructions = NOTE_INSTRUCTIONS.format(
		doctype=doctype.removeprefix("Cit "),
		json_only=JSON_ONLY,
		shape=json.dumps(get_note_shape(doctype)),
		today=today(),
		text_field=draft["text"],
		choices=json.dumps(choices),
	)
	make_access_log(doctype="Cit Person", document=person, method=f"AI: {NOTE_DRAFT}")
	return runner.start(
		NOTE_DRAFT,
		f"{instructions}\n\n{runner.wrap_data(dictation, 'dictated notes')}",
		sends=(doctype,),
		reference_doctype="Cit Person",
		reference_name=person,
		check=draft["check"],
	)


def get_note_shape(doctype: str) -> dict:
	"""The answer a note draft asks for: each field it fills with an example of its type."""
	meta = frappe.get_meta(doctype)
	return {
		fieldname: EXAMPLES.get(meta.get_field(fieldname).fieldtype, "...")
		for fieldname in NOTE_DRAFTS[doctype]["fields"]
	}


def get_note_choices(doctype: str) -> dict[str, list[str]]:
	"""The values the caller may put in each Select and Link field that a note draft fills."""
	meta = frappe.get_meta(doctype)
	choices = {}
	for fieldname in NOTE_DRAFTS[doctype]["fields"]:
		df = meta.get_field(fieldname)
		if df.fieldtype == "Select":
			choices[fieldname] = [option for option in (df.options or "").split("\n") if option]
		elif fieldname == "category":
			categories = notes.search_categories_to_add("Cit Note Category", "", "name", 0, MAX_CHOICES, None)
			choices[fieldname] = [row[0] for row in categories]
		elif df.fieldtype == "Link":
			choices[fieldname] = frappe.get_list(
				df.options, pluck="name", order_by="name asc", limit=MAX_CHOICES
			)
	return choices


def check_person_note(answer: dict) -> dict:
	"""The runner's check for a Person Note draft: its fields, with a category the caller may add."""
	return get_note_values("Cit Person Note", answer)


def check_visitation_log(answer: dict) -> dict:
	"""The runner's check for a Visitation Log draft: its fields, with a visit type the caller may read."""
	return get_note_values("Cit Visitation Log", answer)


def get_note_values(doctype: str, answer: dict) -> dict:
	"""The fields of *answer* a draft of *doctype* takes: listed choices, real dates, whole numbers and the text.

	A value outside the caller's choices is left out, so the person picks it in the form.
	"""
	if not isinstance(answer, dict):
		frappe.throw(_("The AI answer could not be used."))
	meta = frappe.get_meta(doctype)
	choices = get_note_choices(doctype)
	values = {}
	for fieldname in NOTE_DRAFTS[doctype]["fields"]:
		value = get_clean_value(meta.get_field(fieldname), answer.get(fieldname), choices.get(fieldname))
		if value is not None:
			values[fieldname] = value
	if not values.get(NOTE_DRAFTS[doctype]["text"]):
		frappe.throw(_("The AI wrote no note."))
	return {"doctype": doctype, "values": values}


def get_clean_value(df, value, choices: list[str] | None):
	"""*value* when *df* can take it, else None."""
	if choices is not None:
		return value if value in choices else None
	if df.fieldtype == "Date":
		return get_date(value)
	if df.fieldtype == "Int":
		return cint(value) if str(value).isdigit() and 0 < cint(value) <= 24 * 60 else None
	if df.fieldtype == "Check":
		return 1 if value in (True, 1) else 0
	if isinstance(value, str) and value.strip():
		return to_paragraphs(value)
	return None


def get_date(value) -> str | None:
	"""*value* as YYYY-MM-DD when it is a date, else None."""
	try:
		return date.fromisoformat(value).isoformat() if isinstance(value, str) else None
	except ValueError:
		return None


def to_paragraphs(text: str) -> str:
	"""Plain *text* as escaped HTML paragraphs for a Text Editor field, at most MAX_TEXT characters."""
	lines = [line.strip() for line in text[:MAX_TEXT].splitlines() if line.strip()]
	return "".join(f"<p>{escape_html(line)}</p>" for line in lines)


@frappe.whitelist(methods=["POST"])
@rate_limit(limit=RUNS_AN_HOUR, seconds=HOUR, user_based=True)
def suggest_import_mapping(data_import: str) -> dict:
	"""Start an AI run that matches the unknown headings of a churchit import file to its fields. Changes data.

	Only the headings that match no field go to the AI, never a row of the file. The answer comes to
	your browser; Use sets the mapping in the Data Import form, and nothing changes until you save it.
	"""
	require_ai()
	frappe.only_for(SYSTEM_USER_ROLE, message=True)
	record = frappe.get_doc("Data Import", data_import)
	record.check_permission("write")
	doctype = record.reference_doctype
	if doctype not in get_import_doctypes():
		frappe.throw(_("Suggest Mapping works on churchit's imports only."))
	frappe.has_permission(doctype, "import", throw=True)
	if not (record.import_file or record.google_sheets_url):
		frappe.throw(_("Attach the file to import first."))

	headings = get_unknown_headings(record)
	if not headings:
		frappe.throw(_("Every heading of this file already matches a field."))
	instructions = IMPORT_INSTRUCTIONS.format(
		doctype=doctype, json_only=JSON_ONLY, fields=json.dumps(get_import_fields(doctype))
	)
	lines = "\n".join(f"{column}: {heading}" for column, heading in headings)
	return runner.start(
		IMPORT_MAPPING,
		f"{instructions}\n\n{runner.wrap_data(lines, 'spreadsheet headings')}",
		check=f"{CHECKS}.check_import_mapping",
	)


def get_import_doctypes() -> set[str]:
	"""The import doctypes churchit registers with Data Import (hooks.py data_import_providers)."""
	return set(frappe.get_hooks("data_import_providers", app_name="churchit"))


def get_unknown_headings(record) -> list[tuple[int, str]]:
	"""(column, heading) of each column of the import file that matches no field and is not set to Don't Import."""
	columns = record.get_importer().import_file.columns
	return [
		(column.index, str(column.header_title))
		for column in columns
		if column.header_title and not column.df and not column.map_to_field
	]


def get_import_fields(doctype: str) -> dict[str, str]:
	"""{fieldname: label} of the fields an import of *doctype* takes."""
	return {
		df.fieldname: _(df.label)
		for df in frappe.get_meta(doctype).fields
		if df.fieldtype not in no_value_fields
	}


def check_import_mapping(answer: dict) -> dict:
	"""The runner's check for suggest_import_mapping: {"import", "mapping": {column: fieldname}}.

	The answer names its import, so the form takes it only for that import. A field the import does
	not take, a field named twice and a column that is not a number are left out.
	"""
	doctype = answer.get("import") if isinstance(answer, dict) else None
	if doctype not in get_import_doctypes() or not frappe.has_permission(doctype, "import"):
		frappe.throw(_("The AI answered for another import."))
	fields = get_import_fields(doctype)
	mapping = {}
	for item in answer.get("mapping") or []:
		column, field = (item.get("column"), item.get("field")) if isinstance(item, dict) else (None, None)
		if str(column).isdigit() and field in fields and field not in mapping.values():
			mapping[str(int(column))] = field
	if not mapping:
		frappe.throw(_("The AI found no field for these headings. Map them by hand."))
	return {"import": doctype, "mapping": mapping}


def check_text(text: str, longest: int) -> str:
	"""*text* without its outer spaces; refuses empty text and text longer than *longest*."""
	text = (text or "").strip() if isinstance(text, str) else ""
	if not text:
		frappe.throw(_("Write something first."))
	if len(text) > longest:
		frappe.throw(_("Use at most {0} characters.").format(longest))
	return text


@frappe.whitelist(methods=["POST"])
@rate_limit(limit=RUNS_AN_HOUR, seconds=HOUR, user_based=True)
def explain_duplicate(possible_duplicate: str) -> dict:
	"""Start an AI run that explains why the people of a Possible Duplicate may be one person. Changes data.

	The prompt holds the reasons of the match with their points and the two values of each field that a
	merge may choose, never notes, medical or emergency contact fields, giving or links to other people.
	A person who keeps their details out of churchit's AI, or whose church keeps away, is refused. The
	answer comes to your browser as plain sentences and the value of each field to keep; it never merges.
	"""
	require_ai()
	frappe.only_for(SYSTEM_USER_ROLE, message=True)
	pair = frappe.get_doc(POSSIBLE_DUPLICATE, possible_duplicate)
	pair.check_permission("read")
	people = (pair.person, pair.other_person)
	for person in people:
		frappe.has_permission("Cit Person", doc=person, throw=True)
		opt_outs.refuse_kept_away("Cit Person", person)
	opt_outs.refuse_kept_away(POSSIBLE_DUPLICATE, pair.name)

	instructions = DUPLICATE_INSTRUCTIONS.format(json_only=JSON_ONLY, pair=pair.name, sentences=MAX_SENTENCES)
	data = runner.wrap_data(get_match_evidence(pair), "match evidence")
	for doctype, name in ((POSSIBLE_DUPLICATE, pair.name), *(("Cit Person", person) for person in people)):
		make_access_log(doctype=doctype, document=name, method=f"AI: {DUPLICATE_EXPLANATION}")
	return runner.start(
		DUPLICATE_EXPLANATION,
		f"{instructions}\n\n{data}",
		sends=("Cit Person", POSSIBLE_DUPLICATE),
		reference_doctype=POSSIBLE_DUPLICATE,
		reference_name=pair.name,
		check=f"{CHECKS}.check_duplicate_explanation",
	)


def get_match_evidence(pair) -> str:
	"""The score, the reasons with their WEIGHTS and the fields that differ, as text for the data block."""
	reasons = [reason for reason in (pair.reasons or "").splitlines() if reason in WEIGHTS]
	lines = [f"Score: {pair.score} of 100; a match needs {get_match_threshold()}.", "Reasons:"]
	lines += [f"- {reason}: {WEIGHTS[reason]:+d}" for reason in reasons]
	lines.append("Fields that differ:")
	lines += [
		f"- {field['fieldname']} ({field['label']}): A = {field['keep']} | B = {field['remove']}"
		for field in get_duplicate_fields(pair)
	]
	return "\n".join(lines)


def get_duplicate_fields(pair) -> list[dict]:
	"""get_merge_choices of the pair as the caller, A being person and B other_person, without
	DUPLICATE_LEFT_OUT_FIELDS, files and links to other people, households, users or addresses."""
	meta = frappe.get_meta("Cit Person")
	fields = []
	for field in get_merge_choices(pair.person, pair.other_person)["fields"]:
		df = meta.get_field(field["fieldname"])
		left_out = (
			df.fieldname in DUPLICATE_LEFT_OUT_FIELDS
			or df.fieldtype in DUPLICATE_FILE_TYPES
			or (df.fieldtype == "Link" and df.options in DUPLICATE_LINKS)
		)
		if not left_out:
			fields.append(field)
	return fields


def check_duplicate_explanation(answer: dict) -> dict:
	"""The runner's check for explain_duplicate: {pair, explanation, keep}. keep lists, for a field that
	differs, the value of A or of B that the answer chose (record "A" or "B"); any other value is dropped."""
	if not isinstance(answer, dict):
		frappe.throw(_(runner.UNUSABLE))
	name = answer.get("pair")
	name = name if isinstance(name, str) else None
	pairs = frappe.get_list(POSSIBLE_DUPLICATE, filters={"name": name}, pluck="name") if name else []
	if not pairs:
		frappe.throw(_("The AI answered for another pair."))
	pair = frappe.get_doc(POSSIBLE_DUPLICATE, pairs[0])
	for person in (pair.person, pair.other_person):
		opt_outs.refuse_kept_away("Cit Person", person)

	texts = answer.get("explanation")
	sentences = [
		text.strip()[:MAX_SENTENCE]
		for text in (texts if isinstance(texts, list) else [])
		if isinstance(text, str) and text.strip()
	][:MAX_SENTENCES]
	if not sentences:
		frappe.throw(_("The AI wrote no explanation."))
	return {"pair": pair.name, "explanation": sentences, "keep": get_kept_values(pair, answer.get("keep"))}


def get_kept_values(pair, keep) -> list[dict]:
	"""The answer's choices that name a differing field and one of its two values, once per field."""
	fields = {field["fieldname"]: field for field in get_duplicate_fields(pair)}
	chosen = {}
	for item in keep if isinstance(keep, list) else []:
		field = fields.get(item.get("field")) if isinstance(item, dict) else None
		value = str(item.get("value") or "").strip() if field else ""
		record = {str(field["keep"]): "A", str(field["remove"]): "B"}.get(value) if field else None
		if record and field["fieldname"] not in chosen:
			chosen[field["fieldname"]] = {
				"fieldname": field["fieldname"],
				"label": field["label"],
				"value": value,
				"record": record,
			}
	return list(chosen.values())


@frappe.whitelist(methods=["POST"])
@rate_limit(limit=RUNS_AN_HOUR, seconds=HOUR, user_based=True)
def suggest_quality_fixes(filters: str | dict | None = None) -> dict:
	"""Start an AI run that suggests a correction for each invalid email address and phone number on the People Data Quality report. Changes data.

	The report runs again as you with *filters*, the report's filters on screen; only the invalid values
	of the people you may edit go to the AI, without names and without the people who keep their details
	out of churchit's AI. The answer comes to your browser as one suggested value per row; nothing is
	saved until you tick a row and save it, which saves the person as the form does.
	"""
	require_ai()
	frappe.only_for(SYSTEM_USER_ROLE, message=True)
	frappe.has_permission("Cit Person", "write", throw=True)
	rows = people_ai.get_report_rows(DATA_QUALITY, frappe.parse_json(filters) or {})
	items = get_fix_items(rows)
	if not items:
		frappe.throw(_("This report shows no invalid email address or phone number that you may fix."))

	for person in sorted({item["person"] for item in items}):
		make_access_log(doctype="Cit Person", document=person, method=f"AI: {QUALITY_FIXES}")
	instructions = QUALITY_INSTRUCTIONS.format(json_only=JSON_ONLY)
	data = runner.wrap_data(json.dumps(items, indent=1), "invalid values")
	return runner.start(
		QUALITY_FIXES,
		f"{instructions}\n\n{data}",
		sends=("Cit Person",),
		check=f"{CHECKS}.check_quality_fixes",
	)


def get_fix_items(rows: list[dict]) -> list[dict]:
	"""{person, row, problem, value} of each invalid email or phone row of the report, at most MAX_FIXES,
	for the people the caller may edit and who do not keep away from churchit's AI. A value shared from
	another record is left out: it is fixed there."""
	problems = {_(problem): problem for problem in QUALITY_TABLES}
	flagged = {
		(row["person"], problems[row["problem"]], row["detail"])
		for row in rows
		if row.get("problem") in problems and row.get("detail")
	}
	items = []
	for person in sorted({person for person, _problem, _value in flagged}):
		if len(items) >= MAX_FIXES:
			break
		may_fix = frappe.has_permission("Cit Person", "write", doc=person)
		if not may_fix or opt_outs.is_kept_away("Cit Person", person):
			continue
		for problem, child in get_contact_rows(frappe.get_doc("Cit Person", person)):
			value = child.get(QUALITY_TABLES[problem][1])
			if (person, problem, value) in flagged:
				items.append({"person": person, "row": child.name, "problem": problem, "value": value})
	return items[:MAX_FIXES]


def get_contact_rows(doc) -> list[tuple[str, object]]:
	"""(problem, row) of each row of *doc*'s QUALITY_TABLES that is its own, not shared from another record."""
	return [
		(problem, row)
		for problem, (table, _fieldname) in QUALITY_TABLES.items()
		for row in doc.get(table)
		if not row.shared_from
	]


def is_valid_contact(problem: str, value: str) -> bool:
	"""True when *value* is a valid email address or phone number, as the report checks it."""
	if problem == INVALID_EMAIL:
		return bool(validate_email_address(value))
	return len(phone_digits(value)) in PHONE_DIGITS_RANGE and validate_phone_number(value)


def check_quality_fixes(answer: dict) -> dict:
	"""The runner's check for suggest_quality_fixes: {"fixes": [...]}, each a valid new value for a row
	that is still invalid, of a person the caller may edit, with what frappe.client.set_value takes.

	A fix of a person who keeps away from churchit's AI, of a row that is no longer invalid and a value
	that is not valid either are dropped.
	"""
	fixes = answer.get("fixes") if isinstance(answer, dict) else None
	if not isinstance(fixes, list):
		frappe.throw(_(runner.UNUSABLE))
	checked = {}
	for fix in fixes[:MAX_FIXES]:
		if isinstance(fix, dict) and (found := get_checked_fix(fix)) and found["row"] not in checked:
			checked[found["row"]] = found
	if not checked:
		frappe.throw(_("The AI found no clear fix."))
	return {"fixes": list(checked.values())}


def get_checked_fix(fix: dict) -> dict | None:
	"""*fix* as {person, person_name, doctype, row, fieldname, old, value, problem} when it can be saved:
	a row that is still invalid, of a person the caller may edit, and a new value that is valid."""
	person, value = fix.get("person"), str(fix.get("value") or "").strip()
	if not (isinstance(person, str) and value and frappe.get_list("Cit Person", filters={"name": person})):
		return None
	if not frappe.has_permission("Cit Person", "write", doc=person) or opt_outs.is_kept_away(
		"Cit Person", person
	):
		return None
	doc = frappe.get_doc("Cit Person", person)
	found = next(
		((problem, row) for problem, row in get_contact_rows(doc) if row.name == fix.get("row")), None
	)
	if not found:
		return None
	problem, row = found
	fieldname = QUALITY_TABLES[problem][1]
	old = row.get(fieldname)
	if is_valid_contact(problem, old) or not is_valid_contact(problem, value) or value == old:
		return None
	return {
		"person": person,
		"person_name": doc.full_name,
		"doctype": row.doctype,
		"row": row.name,
		"fieldname": fieldname,
		"old": old,
		"value": value,
		"problem": _(problem),
	}
