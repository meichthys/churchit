# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""An emptied Connection Card (`privacy.empty_card`): what the individual wrote is nowhere in the database.

`TestWholeDatabase` follows one request through the church office, with all that Frappe and the staff keep about
it, takes it back and searches every text column of every table. `TestEveryTable` plants a row in each table that
can name the card or its follow-up, which it reads from the metadata. So a table or a field that comes later fails
here until the card is emptied of it too, or until a list below says why it stays.
"""

import json
import os
import re
from collections import defaultdict
from collections.abc import Callable, Iterator
from datetime import datetime
from unittest.mock import patch

import frappe
from frappe.automation.doctype.reminder.reminder import create_new_reminder
from frappe.core.doctype.communication.email import make as send_email
from frappe.custom.doctype.property_setter.property_setter import make_property_setter
from frappe.desk.doctype.notification_log.notification_log import make_notification_logs
from frappe.desk.doctype.tag.tag import DocTags
from frappe.desk.form import assign_to
from frappe.model import display_fieldtypes, table_fields
from frappe.model.document import Document
from frappe.model.meta import Meta
from frappe.utils import add_days, add_to_date, now_datetime, set_request
from frappe.utils.global_search import sync_global_search

from churchit.cit_communications.doctype.cit_communication_purpose.cit_communication_purpose import (
	CHURCH_NEWS,
)
from churchit.cit_communications.test_preferences import send_sms_hooks, set_sms_gateway
from churchit.cit_people import people_provider, privacy
from churchit.cit_people.doctype.cit_person.test_cit_person import ensure_outgoing_email_account
from churchit.cit_people.followup import (
	ACTION_RUN,
	CARD_OPENED,
	CLOSED,
	CONNECTION_CARD,
	add_card,
	run_actions,
)
from churchit.cit_people.test_followup_actions import make_template
from churchit.cit_people.test_people_provider import (
	CARD,
	FOLLOW_UP_CARD,
	PeopleProviderTestCase,
	make_workflow,
)
from churchit.tests.helpers import ensure_root_church, ensure_user, pop_logs

REFERENCE = "0f2b7c1e-5d0a-4a57-9b56-3c1f6f3b9a21"
# What the individual writes, in words and a number that no site holds before.
CONTACT = {
	"first_name": "Zylphaxa",
	"last_name": "Quorvendish",
	"email": "brontavix@example.com",
	"phone": "+19075550183",
	"address": "16 Vrimsolt Lane",
	"message": "Is the glorvex shop open to me?",
}
WHO = ("Zylphaxa", "Quorvendish", "brontavix", "9075550183", "907-555-0183")
TEXT = ("Vrimsolt", "glorvex")
# What staff write about it. The shop is in it, so TEXT finds each copy.
NOTE = "Zylphaxa Quorvendish asks about the glorvex shop. Call 907-555-0183."
# The Error Log rows of these tests. Frappe 17 keeps them in a log database, where `find` does not look.
ERRORS = {"error": ("like", "%glorvex%")}

# The tables that still name the individual after they took the request back, and why.
KEPT = {
	"Cit Person": "The church added the person and decides about them.",
	"Cit Email Address": "The address of that person.",
	"Cit Phone Number": "The number of that person.",
	"Cit Communication Consent": "What that person agreed to, with their name.",
	"Cit Follow-up Card": "The title of the follow-up is the name of that person.",
	"Communication": "The emails of the workflow are on the page of that person.",
	"__global_search": "The search bar finds that person and these emails.",
	"Email Queue": "The email about an assignment names no record. Frappe deletes it after 30 days.",
}
# In TestEveryTable: the fields that can name the card or its follow-up in a row that stays with its text, by why.
STAYS = {
	"The church made the record on its own, and decides about it.": {
		"Cit Alms Request.recipient",
		"Cit Email Address.shared_from",
		"Cit Event Schedule.item",
		"Cit Financial Transaction.source",
		"Cit Phone Number.shared_from",
		"Cit Prayer Request.recipient",
		"Cit Prayer Topic.topic",
		"Cit Sermon Slide.slide",
		"Cit Task Item.item",
		"Event.reference_docname",
		"Event Participants.reference_docname",
	},
	"It holds a key, a right, a state or a setting.": {
		"Cit Follow-up Trigger.value",
		"Document Share Key.reference_docname",
		"Permission Log.for_document",
		"Permission Log.reference",
		"Workflow Action.reference_name",
	},
	"Frappe and Churchit write no such row about a card that another app sent.": {
		"Activity Log.link_name",
		"Activity Log.reference_name",
		"Activity Log.timeline_name",
		"Auto Repeat.reference_document",
		"Cit Connection Card Photo.connection_card",
		"Discussion Topic.reference_docname",
		"Dynamic Link.link_name",
		"Integration Request.reference_docname",
		"Notification Log.source_name",
	},
}
# A text that TestEveryTable plants.
WORD = "mirquat"


def find(words: tuple[str, ...]) -> dict[str, set[str]]:
	"""The text columns of the whole database that hold one of *words*, by table."""
	columns = defaultdict(list)
	for table, column in frappe.db.sql(
		"""select table_name, column_name from information_schema.columns
		where table_schema = database() and data_type in ('varchar', 'tinytext', 'text', 'mediumtext', 'longtext')"""
	):
		columns[table].append(column)

	found = {}
	for table, names in columns.items():
		tests = [f"max({' or '.join([f'`{name}` like %s'] * len(words))})" for name in names]
		values = [f"%{word}%" for _name in names for word in words]
		hits = frappe.db.sql(f"select {', '.join(tests)} from `{table}`", values)[0]
		if any(hits):
			found[table.removeprefix("tab")] = {name for name, hit in zip(names, hits, strict=True) if hit}
	return found


def forget_search_index() -> None:
	"""A rollback leaves the search index as it is: Redis holds what waits for it, and its table is MyISAM."""
	sync_global_search()
	for word in WHO + TEXT:
		frappe.db.delete("__global_search", {"content": ("like", f"%{word}%")})


def get_ways_to_name(doctype: str) -> Iterator[tuple[str, str | None, str]]:
	"""(table, type field, name field) of each way in which a row of Frappe or Churchit names a record of *doctype*.

	A follow-up that another one started is left out: `test_a_follow_up_that_the_first_one_started_ends_too` has one.
	So are the tables of Flow: a run goes with its chat (`test_privacy_ai`), and Flow reads its knowledge again.
	"""
	apps = {"app_name": ("in", ("frappe", "churchit")), "name": ("!=", "Flow")}
	modules = frappe.get_all("Module Def", filters=apps, pluck="name")
	tables = {"module": ("in", modules), "issingle": 0, "is_virtual": 0, "name": ("!=", FOLLOW_UP_CARD)}
	for table in frappe.get_all("DocType", filters=tables, pluck="name"):
		meta = frappe.get_meta(table)
		for field in meta.fields:
			if field.fieldtype == "Link" and field.options == doctype:
				yield table, None, field.fieldname
			elif field.fieldtype == "Dynamic Link" and takes(meta.get_field(field.options), doctype):
				yield table, field.options, field.fieldname
			elif field.fieldtype == "Data" and (type_field := get_type_field(meta, field.fieldname)):
				yield table, type_field, field.fieldname


def takes(type_field: Document, doctype: str) -> bool:
	return type_field.fieldtype != "Select" or doctype in (type_field.options or "").split("\n")


def get_type_field(meta: Meta, name_field: str) -> str | None:
	"""The field with the doctype of the record that a text field such as reference_name names."""
	if not (match := re.fullmatch(r"(.*?)_?(?:docname|name|document)", name_field)):
		return None
	dynamic = [field.options for field in meta.fields if field.fieldtype == "Dynamic Link"]
	for field in meta.fields:
		is_type = field.options == "DocType" or field.fieldname.endswith("_doctype")
		if is_type and field.fieldname not in dynamic and field.fieldname.startswith(match[1]):
			return field.fieldname
	return None


def plant(table: str, type_field: str | None, doctype: str, name_field: str, name: str) -> str:
	"""A row that names a record, with a text of its own in each field that takes one."""
	row = frappe.new_doc(table)
	row.update({field.fieldname: get_value(field, name) for field in row.meta.fields if is_text(field)})
	row.set(name_field, name)
	if type_field:
		row.set(type_field, doctype)
	row.set_new_name(force=True)
	row.db_insert()
	return row.name


def is_text(field: Document) -> bool:
	column, _length = frappe.db.type_map.get(field.fieldtype, ("", ""))
	is_choice = field.fieldtype in ("Link", "Dynamic Link", "Select")
	return column in ("varchar", "text", "longtext", "json") and not is_choice


def get_value(field: Document, name: str) -> str | int | datetime:
	"""A value for a field of any type. Each text has WORD in it, and a long one names the record too, because a
	deleted comment names its record only in there."""
	text = WORD + frappe.generate_hash(length=10)
	column, _length = frappe.db.type_map[field.fieldtype]
	if field.fieldtype == "Link":
		return frappe.db.get_value(field.options, {}) or text
	if field.options == "Email":
		return f"{text}@example.com"
	if column in ("varchar", "text"):
		return text
	if column in ("longtext", "json"):
		return json.dumps({"reference_name": name, "text": text})
	return now_datetime() if column in ("date", "datetime") else 1


def fill(doctype: str, name: str) -> None:
	"""Put a value into each field of a record that has none, and a row into each table, as a later field would be."""
	doc = frappe.get_doc(doctype, name)
	for field in get_fields(doctype) - get_filled(doctype, name):
		if doc.meta.get_field(field).fieldtype in table_fields:
			row = doc.append(field, {})
			row.update(
				{child: get_value(row.meta.get_field(child), name) for child in get_fields(row.doctype)}
			)
			row.db_insert()
		else:
			doc.db_set(field, get_value(doc.meta.get_field(field), name), update_modified=False)


def get_fields(doctype: str) -> set[str]:
	return {
		field.fieldname
		for field in frappe.get_meta(doctype).fields
		if field.fieldtype not in display_fieldtypes
	}


def get_filled(doctype: str, name: str) -> set[str]:
	doc = frappe.get_doc(doctype, name)
	return {field for field in get_fields(doctype) if doc.get(field)}


class CardPrivacyTestCase(PeopleProviderTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.caller = ensure_user("_test_cards_caller@example.com", "Caller", roles=("Church Staff",))

	def setUp(self):
		super().setUp()
		ensure_outgoing_email_account()
		forget_search_index()
		self.addCleanup(forget_search_index)
		self.enterContext(patch.object(frappe.db, "commit"))
		# Frappe makes the notice of an assignment in a job, after the commit.
		self.enterContext(
			patch(
				"frappe.desk.form.assign_to.enqueue_create_notification",
				lambda users, doc: make_notification_logs(frappe._dict(doc), [users]),
			)
		)
		self.make_workflow()

	def make_workflow(self) -> None:
		"""The only one that starts on the card: the sample data has one of its own."""
		frappe.db.set_value("Cit Follow-up Workflow", {"is_active": 1}, "is_active", 0)
		send = {"run_on": CARD_OPENED, "purpose": CHURCH_NEWS}
		frappe.get_doc(
			{
				"doctype": "Cit Follow-up Workflow",
				"workflow_name": "_Test Cards Welcome",
				"church": ensure_root_church(),
				"steps": [{"step": "Call", "assign_to": self.caller, "description": "_Test Call them."}],
				"triggers": [{"trigger": CONNECTION_CARD}],
				"actions": [
					{**send, "action": "Send Email", "email_template": make_template()},
					{**send, "action": "Send Text", "message": "_Test Hello {{ first_name }}"},
				],
			}
		).insert(ignore_permissions=True)

	def receive_and_process(self) -> tuple[str, str]:
		"""The request as another app hands it over, processed: the card and its follow-up."""
		card = self.process(self.receive(reference=REFERENCE, **CONTACT, church_news=True))
		return card.name, frappe.db.get_value(FOLLOW_UP_CARD, {"source_name": card.name})


class TestWholeDatabase(CardPrivacyTestCase):
	def setUp(self):
		super().setUp()
		self.addCleanup(pop_logs, "Error Log", ERRORS)
		set_sms_gateway("https://sms.example.com/send")

	def get_errors(self) -> list[str]:
		return frappe.get_all("Error Log", filters=ERRORS, pluck="name")

	def run_workflow(self, follow_up: str) -> None:
		"""Send the workflow's email, and fail to send its text, with the number in the error."""
		error = Exception("907-555-0183 is not valid: glorvex")
		with patch("churchit.cit_communications.sending.send_sms", side_effect=error), send_sms_hooks([]):
			run_actions(follow_up, CARD_OPENED, "Call")

	def work_on(self, doctype: str, name: str, fieldname: str) -> None:
		"""What staff leave on a record: a change, and what they add to it."""
		doc = frappe.get_doc(doctype, name)
		doc.set(fieldname, f"{doc.get(fieldname)}\n{NOTE}")
		doc.save(ignore_version=False)
		self.add_to(doctype, name)

	def add_to(self, doctype: str, name: str) -> None:
		"""Notes, emails, a file, a to-do, a tag and a reminder, which change no field of the record."""
		doc = frappe.get_doc(doctype, name)
		note = doc.add_comment("Comment", NOTE)
		note.content = f"{NOTE} Nobody answers."
		note.save(ignore_version=False)
		frappe.delete_doc("Comment", doc.add_comment("Comment", NOTE).name)

		message = {"subject": NOTE, "content": NOTE, "recipients": CONTACT["email"], "send_email": True}
		email = send_email(doctype, name, **message)["name"]
		send_email("Communication", email, **message)
		frappe.get_doc(
			{
				"doctype": "File",
				"file_name": f"glorvex-{frappe.scrub(name)}.txt",
				"content": f"{NOTE} {name}",
				"is_private": 1,
				"attached_to_doctype": doctype,
				"attached_to_name": name,
			}
		).insert()

		assign_to.add({"doctype": doctype, "name": name, "assign_to": [self.caller], "description": NOTE})
		todo = frappe.get_last_doc("ToDo", {"reference_type": doctype, "reference_name": name})
		todo.description = f"{NOTE} Soon."
		todo.save(ignore_version=False)
		todo.add_comment("Comment", NOTE)
		DocTags(doctype).add(name, "_Test Cards")
		create_new_reminder(str(add_days(now_datetime(), 1)), NOTE, doctype, name)

	def test_nothing_is_left_of_a_request_that_was_taken_back_but_what_the_church_decides_about(self):
		self.assertEqual(find(WHO + TEXT), {}, "Words that this site already holds prove nothing.")
		card, follow_up = self.receive_and_process()
		self.run_workflow(follow_up)
		self.work_on(CARD, card, "message")
		self.work_on(FOLLOW_UP_CARD, follow_up, "reason")
		frappe.get_doc(FOLLOW_UP_CARD, follow_up).db_set("outcome", NOTE)
		sync_global_search()
		# This text waits for the search index while the request is taken back.
		frappe.get_last_doc("ToDo", {"reference_name": card}).save(ignore_version=False)
		files = frappe.get_all("File", {"file_name": ("like", "glorvex-%")}, pluck="name")
		paths = {frappe.get_doc("File", file).get_full_path() for file in files}
		self.assertEqual((len(paths), {os.path.exists(path) for path in paths}), (2, {True}))
		self.assertLessEqual(
			{
				CARD,
				FOLLOW_UP_CARD,
				ACTION_RUN,
				"Comment",
				"Communication",
				"Deleted Document",
				"Email Queue",
				"File",
				"Notification Log",
				"Reminder",
				"ToDo",
				"Version",
				"__global_search",
			},
			set(find(TEXT)),
			"The office left these copies.",
		)
		self.assertEqual(len(self.get_errors()), 1)

		people_provider.withdraw_contact(REFERENCE)
		sync_global_search()

		self.assertEqual(self.get_errors(), [])
		self.assertEqual(find(TEXT), {"Email Queue": {"message"}})
		found = find(WHO)
		self.assertEqual(set(found), set(KEPT))
		self.assertEqual(found[FOLLOW_UP_CARD], {"person_name"})
		self.assertEqual({path for path in paths if os.path.exists(path)}, set())
		notices = {"message": ("like", "%glorvex%"), "reference_name": ("is", "set")}
		self.assertFalse(frappe.db.exists("Email Queue", notices))
		emails = {"recipients": ("like", "%brontavix%"), "reference_doctype": ("!=", "Cit Person")}
		self.assertFalse(frappe.db.exists("Communication", emails))

	def test_nothing_is_left_of_a_request_whose_job_failed(self):
		"""Its card is still New, so the church has no person from it. The log of the failed job names the card
		only in what the job was given."""
		card = self.receive(reference=REFERENCE, **CONTACT)
		given = {"doctype": CARD, "name": card.name, "doc_method": "process"}
		job = frappe._dict(id="_test", origin="default", kwargs={"method": "run_doc_method", "kwargs": given})
		with patch("rq.get_current_job", return_value=job):
			frappe.log_error(title="run_doc_method", message=NOTE)
		self.assertEqual(len(self.get_errors()), 1)

		people_provider.withdraw_contact(REFERENCE)

		self.assertEqual((self.get_errors(), find(WHO + TEXT)), ([], {}))

	def test_nothing_is_left_of_a_card_that_staff_deleted_by_hand(self):
		"""Frappe keeps each deleted record in Deleted Documents, also the follow-up, which has to go before the card."""
		card, follow_up = self.receive_and_process()
		for record in (frappe.get_doc(CARD, card), frappe.get_doc(FOLLOW_UP_CARD, follow_up)):
			frappe.delete_doc("Comment", record.add_comment("Comment", NOTE).name)
		self.assertRaises(frappe.LinkExistsError, frappe.delete_doc, CARD, card)
		frappe.delete_doc(FOLLOW_UP_CARD, follow_up)
		frappe.delete_doc(CARD, card)
		self.assertEqual(find(TEXT), {"Deleted Document": {"data"}})

		people_provider.withdraw_contact(REFERENCE)

		self.assertEqual(find(TEXT), {})
		self.assertNotIn("Deleted Document", find(WHO))

	def test_nothing_is_left_the_next_day_of_what_staff_saved_in_that_moment(self):
		"""The withdrawal does not see an email that is saved at the same time, so it comes to the empty follow-up."""
		card, follow_up = self.receive_and_process()
		people_provider.withdraw_contact(REFERENCE)
		self.add_to(CARD, card)
		self.add_to(FOLLOW_UP_CARD, follow_up)

		privacy.delete_late_additions()
		sync_global_search()

		self.assertEqual(find(TEXT), {"Email Queue": {"message"}})

	def test_the_notice_of_an_assignment_from_that_moment_goes_the_next_day(self):
		"""Frappe writes it in a job, which can run after the withdrawal."""
		_card, follow_up = self.receive_and_process()
		people_provider.withdraw_contact(REFERENCE)
		notice = {"for_user": "Administrator", "type": "Assignment", "subject": NOTE}
		about = {"document_type": FOLLOW_UP_CARD, "document_name": follow_up}
		now, later = (
			frappe.get_doc({"doctype": "Notification Log", **notice, **about}).insert() for _ in range(2)
		)
		later.db_set("creation", add_to_date(now_datetime(), minutes=11))

		privacy.delete_late_additions()

		self.assertFalse(frappe.db.exists("Notification Log", now.name))
		self.assertTrue(frappe.db.exists("Notification Log", later.name))

	def test_what_staff_add_later_stays(self):
		"""The church can go on with the person. A request that nobody took back keeps all, and so does the notice
		of the withdrawal, which opens the card when the church has no person from it."""
		_card, follow_up = self.receive_and_process()
		waiting = self.receive(last_name="_Test Waiting")
		for reference in (REFERENCE, waiting.reference):
			people_provider.withdraw_contact(reference)
		later = frappe.get_doc(FOLLOW_UP_CARD, follow_up).add_comment("Comment", NOTE)
		later.db_set("creation", add_to_date(now_datetime(), minutes=11))
		other = self.receive(last_name="_Test Other").add_comment("Comment", NOTE)

		privacy.delete_late_additions()

		for comment in (later, other):
			self.assertTrue(frappe.db.exists("Comment", comment.name))
		self.assertTrue(frappe.db.exists("Notification Log", {"document_name": waiting.name}))

	def test_a_withdrawal_sees_what_staff_saved_after_it_began(self):
		"""It reads the database as it was when it began, except with a lock. What it deletes unseen would leave its
		addresses, its history and its text in the search bar."""
		card, _follow_up = self.receive_and_process()

		self.assertEqual(self.get_locked(privacy.get_made_records, CARD, card), {"Communication", "ToDo"})
		locked = self.get_locked(people_provider.withdraw_contact, REFERENCE)
		self.assertLessEqual({"Comment", "Communication", "Email Queue"}, locked)

	def get_locked(self, function: Callable, *args) -> set[str]:
		"""The doctypes that *function* reads with a lock."""
		with patch.object(frappe.db, "get_values", wraps=frappe.db.get_values) as get_values:
			function(*args)
		return {call.args[0] for call in get_values.mock_calls if call.kwargs.get("for_update")}

	def test_a_job_of_the_workflow_that_waits_does_nothing_any_more(self):
		"""The welcome email and the next follow-up come from a job, and the person can take the request back first."""
		_card, follow_up = self.receive_and_process()

		people_provider.withdraw_contact(REFERENCE)
		self.run_workflow(follow_up)

		self.assertFalse(frappe.db.exists(ACTION_RUN, {"card": follow_up}))

	def test_nothing_is_left_of_a_save_that_failed_in_the_office(self):
		"""Frappe logs the form of the request, which holds the whole record as a text."""
		card, follow_up = self.receive_and_process()
		self.addCleanup(setattr, frappe.local, "form_dict", frappe.local.form_dict)
		set_request(method="POST", path="/api/method/frappe.desk.form.save.savedocs")
		for doctype, name in ((CARD, card), (FOLLOW_UP_CARD, follow_up)):
			frappe.local.form_dict = frappe._dict(doc=frappe.get_doc(doctype, name).as_json(), action="Save")
			log = frappe.log_error(title="savedocs", message=NOTE)
			self.assertIn(CONTACT["message"], log.metadata)

		people_provider.withdraw_contact(REFERENCE)

		self.assertEqual(self.get_errors(), [])

	def test_the_login_of_a_signed_in_individual_stays_only_on_what_is_about_the_person(self):
		login = ensure_user("_test_cards_friend@example.com", "Friend")
		sync_global_search()
		before = find((login,))
		frappe.set_user(login)
		_card, follow_up = self.receive_and_process()
		self.run_workflow(follow_up)

		people_provider.withdraw_contact(REFERENCE)
		sync_global_search()

		self.assertEqual(
			{table for table, columns in find((login,)).items() if columns != before.get(table)},
			{
				"Cit Person",
				"Cit Email Address",
				"Cit Phone Number",
				"Cit Communication Consent",
				"Communication",
				"Communication Link",
				"Milestone",
				# The email about the assignment.
				"Email Queue",
				"Email Queue Recipient",
			},
		)


class TestEveryTable(CardPrivacyTestCase):
	def test_no_row_about_a_withdrawn_card_keeps_a_text_but_those_listed(self):
		card, follow_up = self.receive_and_process()
		planted = [
			(f"{table}.{name_field}", table, plant(table, type_field, doctype, name_field, name))
			for doctype, name in ((CARD, card), (FOLLOW_UP_CARD, follow_up))
			for table, type_field, name_field in get_ways_to_name(doctype)
		]

		people_provider.withdraw_contact(REFERENCE)

		left = defaultdict(set)
		for way, table, name in planted:
			row = frappe.db.get_value(table, name, "*", as_dict=True) or {}
			if texts := {field for field, value in row.items() if WORD in str(value)}:
				left[way] |= texts
		self.assertEqual(left.pop("Cit Follow-up Action Run.card"), {"action", "key", "step"})
		listed = set().union(*STAYS.values())
		self.assertEqual(
			sorted(left.keys() - listed),
			[],
			"These fields name the card in a row that keeps its text, maybe in a table that a newer Frappe added. "
			"Let `privacy.empty_card` delete such rows, most of them with a line in COPIES, or list the field in "
			"STAYS with the reason",
		)
		self.assertEqual(sorted(listed - left.keys()), [], "STAYS lists fields that name no such row now")

	def test_each_thing_that_staff_add_in_that_moment_is_found_alone(self):
		card, follow_up = self.receive_and_process()
		people_provider.withdraw_contact(REFERENCE)
		additions = {"Communication", "ToDo", "Comment", "File", "Reminder", "Tag Link"}
		for doctype, name in ((CARD, card), (FOLLOW_UP_CARD, follow_up)):
			ways = [way for way in get_ways_to_name(doctype) if way[0] in additions]
			self.assertEqual({table for table, *_fields in ways}, additions)
			for table, type_field, name_field in ways:
				row = plant(table, type_field, doctype, name_field, name)

				privacy.delete_late_additions()

				self.assertFalse(frappe.db.exists(table, row), (table, name_field, doctype))

	def test_every_field_and_table_is_empty_but_those_listed(self):
		card, follow_up = self.receive_and_process()
		for doctype, name in ((CARD, card), (FOLLOW_UP_CARD, follow_up)):
			fill(doctype, name)
			self.assertEqual(get_filled(doctype, name), get_fields(doctype))

		people_provider.withdraw_contact(REFERENCE)

		self.assertEqual(
			get_filled(CARD, card), {"reference", "source_app", "church", "connected_site", "status"}
		)
		self.assertEqual(
			get_filled(FOLLOW_UP_CARD, follow_up),
			{
				"person",
				"person_name",
				"workflow",
				"church",
				"step",
				"status",
				"due_on",
				"source_type",
				"source_name",
				"closed_on",
				"outcome",
			},
		)

	def test_a_field_that_the_church_made_mandatory_does_not_stop_it(self):
		_card, follow_up = self.receive_and_process()
		make_property_setter(FOLLOW_UP_CARD, "reason", "reqd", 1, "Check")

		people_provider.withdraw_contact(REFERENCE)

		self.assertEqual(frappe.db.get_value(FOLLOW_UP_CARD, follow_up, ["status", "reason"]), (CLOSED, None))

	def test_a_follow_up_that_the_first_one_started_ends_too(self):
		card, follow_up = self.receive_and_process()
		second = add_card(
			frappe.db.get_value(CARD, card, "person"),
			make_workflow("_Test Cards Second", []),
			reason=NOTE,
			source=frappe.get_doc(FOLLOW_UP_CARD, follow_up),
		)

		with patch.object(privacy, "delete_ai_chats") as delete_ai_chats:
			people_provider.withdraw_contact(REFERENCE)

		self.assertEqual(frappe.db.get_value(FOLLOW_UP_CARD, second, ["status", "reason"]), (CLOSED, None))
		# Flow's chats need Flow, which few test sites have. `test_privacy_ai` deletes them there.
		delete_ai_chats.assert_called_once_with({CARD: {card}, FOLLOW_UP_CARD: {follow_up, second}})
