# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""What an app that gives people must do, and so must every fake of one. The same file in each repository."""

import inspect
import uuid
from unittest.mock import patch

import frappe

# The first release of an app that gives people has all of these.
FUNCTIONS = {
	"get_churches": [],
	"get_member_church": ["user"],
	"get_leader_churches": ["user"],
	"get_adult_age": [],
	"get_age_status": ["user"],
	"get_contact_line": ["church"],
	"send_push": ["user", "title", "body", "url"],
	"receive_contact": ["contact"],
	"get_contact_status": ["reference"],
	"withdraw_contact": ["reference"],
}
# A question that came after the first release goes here. An app that gives people may have it or not.
LATER_FUNCTIONS: dict[str, list[str]] = {}
STRANGER = "stranger@example.com"
# What the app says about a login that it does not know, by the arguments after the login.
STRANGER_ANSWERS = (
	("get_member_church", (), None),
	("get_leader_churches", (), []),
	("get_age_status", (), None),
	("send_push", ("Title", "Body", "/"), False),
)
CHURCH_KEYS = {"name": str, "title": str, "is_public": bool}
# The required keys only, so an app that fails without another one is found.
CONTACT = {
	"source_app": "Test App",
	"first_name": "Theophilus",
	"consent_method": "On the page",
	"consent_wording": "The church may contact me.",
	"consented_at": "2026-12-01T09:30:00",
}
TAKEN = (
	{"email": "theophilus@example.com", "message": "Please pray.", "wants": ["pray"], "is_adult": True},
	{"email": None, "last_name": "Testwell", "phone": "+1 202 555 0100", "address": "1 Main Street"},
	{"email": "", "message": "", "church": "", "wants": None, "how_heard": "", "church_news": None},
	{"consent_method": "Told a member", "consent_wording": None},
	{"wants": ["camp"], "language": "sw"},
	{"is_adult": False},
	{"is_adult": None},
	{"is_adult": 0, "church_news": 1},
	{"a_key_of_next_year": "x"},
	{"source_app": "x" * 40, "last_name": "x" * 129, "language": "x" * 10, "consent_wording": "x" * 2000},
	{"wants": ["x" * 40], "address": "x" * 500, "message": "x" * 2000, "how_heard": "x" * 140},
)
REFUSED = (
	{"is_adult": "yes"},
	{"church_news": "yes"},
	{"reference": None},
	{"reference": "camp-17"},
	{"source_app": None},
	{"source_app": "x" * 41},
	{"first_name": ""},
	{"first_name": "x" * 100, "last_name": "y" * 100},
	{"email": "theophilus@"},
	{"email": "lüdia@example.com"},
	{"email": "theophilus@example.com, lydia@example.com"},
	{"email": f"{'x' * 130}@example.com"},
	{"phone": "call me"},
	{"phone": "+1 202 555 0100 0101 0102"},
	{"address": "x" * 501},
	{"message": "x" * 2001},
	{"how_heard": "x" * 141},
	{"language": "x" * 11},
	{"wants": ["Summer Camp"]},
	{"wants": "pray"},
	{"church": "no-such-church"},
	{"consented_at": None},
	{"consented_at": "monday"},
	{"consented_at": "2999-12-01T09:30:00"},
	{"consent_method": None},
	{"consent_method": "By phone"},
	{"consent_wording": None},
	{"consent_wording": "x" * 2001},
)


def get_problems(provider) -> list[str]:
	"""Every difference between the provider and the contract. Run it in a test that rolls back. It asks as Guest, because
	no answer may depend on who is signed in."""
	user = frappe.session.user
	frappe.set_user("Guest")
	try:
		return [
			*get_function_problems(provider),
			*get_age_problems(provider),
			*get_church_problems(provider),
			*get_contact_problems(provider),
			*get_record_problems(provider),
			*get_login_problems(provider),
		]
	finally:
		frappe.set_user(user)


def get_function_problems(provider) -> list[str]:
	"""Each function takes exactly the arguments of the contract, and no web request can call it."""
	problems = [f"{name} is missing" for name in FUNCTIONS if not getattr(provider, name, None)]
	for name, arguments in (FUNCTIONS | LATER_FUNCTIONS).items():
		if not (function := getattr(provider, name, None)):
			continue

		found = list(inspect.signature(function).parameters)
		if found != arguments:
			problems.append(f"{name} takes {found}, not {arguments}")
		if function in frappe.whitelisted:
			problems.append(f"{name} is whitelisted")

	return problems


def get_age_problems(provider) -> list[str]:
	"""Each box "Under 18?" names this number."""
	age = get_answer(provider, "get_adult_age")
	return [] if type(age) is int and age > 0 else [f"get_adult_age gives {age!r}"]


def get_church_problems(provider) -> list[str]:
	"""The contact line goes on a public page, so a church that is not public has none."""
	churches = get_answer(provider, "get_churches")
	if not isinstance(churches, list) or not churches:
		return [f"get_churches gives {churches!r}, and this check needs a church"]

	for church in churches:
		wrong = [key for key, kind in CHURCH_KEYS.items() if type(church.get(key)) is not kind]
		if wrong:
			return [f"a church has no right {', '.join(wrong)}"]

	problems = []
	for church in churches:
		line = get_answer(provider, "get_contact_line", church["name"])
		if not isinstance(line, str | None):
			problems.append(f"the contact line is {line!r}")
		elif line and not church["is_public"]:
			problems.append(f"{church['name']} is not public, and it has a contact line")
		if church is churches[0] and get_answer(provider, "get_contact_line", None) != line:
			problems.append("the contact line of None is not the one of the main church")

	return problems


def get_contact_problems(provider) -> list[str]:
	"""A refusal is a plain frappe.throw, because the app that asks takes every other error for a fault."""
	problems = []
	for change in TAKEN:
		answer = get_answer(provider, "receive_contact", make_contact(**change))
		if not isinstance(answer, dict) or set(answer) != {"doctype", "name"}:
			problems.append(f"the answer to {change} is {answer!r}")

	for change in REFUSED:
		answer = get_answer(provider, "receive_contact", make_contact(**change))
		if type(answer) is not frappe.ValidationError:
			problems.append(f"does not refuse {list(change)} with frappe.throw: {type(answer).__name__}")
		elif any(str(value) in str(answer) for value in change.values() if value):
			problems.append(f"the refusal of {list(change)} holds the value")

	return problems


def get_record_problems(provider) -> list[str]:
	"""The life of one record: sent twice, asked about, taken back twice, and sent once more."""
	contact = make_contact()
	record = get_answer(provider, "receive_contact", contact)
	reference, never_came = contact["reference"], str(uuid.uuid4())
	steps = (
		("the same reference makes a second record", "receive_contact", contact, [record]),
		("a new record is not waiting or done", "get_contact_status", reference, ["waiting", "done"]),
		("a reference that never came is not unknown", "get_contact_status", never_came, ["unknown"]),
		("a withdrawal of a reference that never came fails", "withdraw_contact", never_came, [None]),
		("a withdrawal fails", "withdraw_contact", reference, [None]),
		("a second withdrawal fails", "withdraw_contact", reference, [None]),
		("a withdrawn record is not gone", "get_contact_status", reference, ["gone"]),
		("a withdrawn reference makes a second record", "receive_contact", contact, [record]),
		("a withdrawn record is filled in again", "get_contact_status", reference, ["gone"]),
	)
	problems = []
	for problem, name, argument, right in steps:
		if (answer := get_answer(provider, name, argument)) not in right:
			problems.append(f"{problem}: {answer!r}")

	# The record of a fake is in no table, and an answer with a mistake names none.
	row = record if isinstance(record, dict) else {}
	doctype, name = str(row.get("doctype")), str(row.get("name"))
	if frappe.db.exists("DocType", doctype):
		if not frappe.db.exists(doctype, name):
			problems.append(f"there is no {doctype} {name}")
		elif contact["first_name"] in frappe.get_doc(doctype, name).as_json():
			problems.append("a withdrawn record keeps the first name")

	return problems


def get_login_problems(provider) -> list[str]:
	"""A login that it does not know, and no login at all. That one is nobody, and never the login that is signed in."""
	problems = []
	for login, signed_in in ((STRANGER, "Guest"), (None, "Administrator")):
		frappe.set_user(signed_in)
		for name, arguments, answer in STRANGER_ANSWERS:
			found = get_answer(provider, name, login, *arguments) if getattr(provider, name, None) else answer
			if found != answer:
				problems.append(f"{name} of the login {login!r} is {found!r}, not {answer!r}")

	return problems


def get_answer(provider, name: str, *args):
	"""The answer or the error. Five more things count as an error. After a commit, a fault leaves half of the work behind.
	A rollback takes away what the app that asks stored before. With another signed-in user, the page of a guest would go
	on as that user. While it calls a website, a page of the other app waits. And a job that is queued before the commit
	looks for a record that is not there yet."""
	real = frappe.db.rollback

	def roll_back(*, save_point=None, chain=False):
		if not save_point:
			raise AssertionError("it rolls back")

		real(save_point=save_point)

	with (
		patch.object(frappe.db, "commit", side_effect=AssertionError("it commits")),
		patch.object(frappe.db, "rollback", roll_back),
		patch("frappe.set_user", side_effect=AssertionError("it changes the signed-in user")),
		patch("requests.Session.request", side_effect=AssertionError("it calls a website")),
		patch("rq.Queue.enqueue_call", side_effect=AssertionError("it queues a job before the commit")),
	):
		try:
			return getattr(provider, name)(*args)
		except Exception as error:
			return error


def make_contact(**changes) -> dict:
	return {**CONTACT, "reference": str(uuid.uuid4()), **changes}
