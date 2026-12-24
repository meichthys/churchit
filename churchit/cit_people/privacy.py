# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Remove a person's personal data and keep their record, so their giving and attendance still count.

`anonymize` names the person Anonymized and clears what says who they are: names, contact details, letters,
photo, medical notes, anniversary, skills, how they heard of the church, the login and the IDs of an import.
It also clears the church fields a System Manager added with Customize Form, on the person and on an
anonymized family, because Churchit cannot tell which of them are personal. The login is disabled too, so
signing in cannot add the person again. The person leaves their family and their spouse, and loses each
relationship, on their record and on other people's, because named relatives would say who they are. A family
left with no one in it is anonymized too, since its name and contact details were the person's; a family that
keeps members loses the person's first name from its name.

The Birth and Wedding life events go, because a birth date and an anniversary identify a person. The other life
events keep their type and date, so the number of baptisms or new members in a year stays right, and lose their
location and notes.

The records that name the person keep the link and lose the copies of the person's name and email addresses in
their text (titles, fetched names, donor emails). Their notes, connection cards and the pickup restrictions that
protect them as a child are deleted outright, since everything in them is about the person and nothing in them
is counted. A connection card that another app sent stays instead, with nothing on it (`empty_card`), so that app
still hears that the church removed it. The change history, comments and
attachments of the person and of the records about them (`RECORDS_ABOUT_THE_PERSON`) are deleted, because they
hold the old values, and the messages kept on them lose their addresses and text. A record that names the
person in a field of its own also loses the answers kept on it to a Question Set, and its change history
(`clear_answers`). An Event Sign-Up that names the person only as an attendee loses that attendee's answers
and its change history, and the others' answers stay. A sign-up the person made keeps no typed name, email or
phone (`forget_sign_up_details`), and nor does a guest sign-up left unlinked with one of their email addresses.
The search bar (Ctrl+K) at once stops finding the old name on the person, their family and the records scrubbed
above (`refresh_search_row`). A record that names the person only in a table row, such as a Missionary or a
Event, keeps a title typed with their name.

The change history of every other record that names the person, their family, spouse and relatives included,
loses the copies of their name and email addresses too (`scrub_history`), since a Version row keeps old values
and shows a Link to a Person as the person's name. The history of the family, and the text and history of
the records that show the family by its name, such as the other members, also lose their first name.

The AI suggestions on the records about the person (a prayer request for them included) go too, and on a
Frappe with Flow so do the Flow chats whose runs reference the person or such a record, with the prompts and
answers in them (`forget_ai_chats`). A chat that only names the person stays until Flow's retention removes
it: a free chat, an explanation of a report, or a briefing on a group or a relative that lists them.

A member's Personal Data Deletion Request anonymizes their Person once Frappe has deleted their login
(`anonymize_on_data_deletion`).
"""

import json
import re
from collections import defaultdict
from collections.abc import Iterable

import frappe
from frappe import _
from frappe.core.doctype.comment.comment import update_comments_in_parent
from frappe.model import default_fields, no_value_fields, table_fields
from frappe.model.delete_doc import delete_dynamic_links, delete_references, get_linked_docs
from frappe.model.document import Document
from frappe.model.workflow import get_workflow_name, get_workflow_state_field
from frappe.query_builder.functions import Coalesce, Lower
from frappe.utils import add_days, add_to_date, now_datetime
from frappe.utils.global_search import delete_for_document, sync_global_search, update_global_search

from churchit.ai.switch import has_flow
from churchit.cit_people import weddings
from churchit.cit_people.contact_cards import forget_card_photos
from churchit.cit_people.derived import BIRTH, WEDDING
from churchit.cit_people.doctype.cit_connection_card.cit_connection_card import CARD_WITHDRAWN
from churchit.cit_people.doctype.cit_person.cit_person import (
	UNVERIFIED_GENDER,
	get_display_name,
	remove_relationships_with,
)
from churchit.cit_people.followup import ACTION_RUN, CARD, OPEN, close_quietly
from churchit.cit_people.membership import INACTIVE, living_people_filter
from churchit.cit_people.person_data_map import LinkedRecord, get_records_naming, linked_records
from churchit.cit_setup.doctype.cit_ai_suggestion.cit_ai_suggestion import delete_suggestion
from churchit.contacts import CONTACT_TABLES, stop_sharing_from
from churchit.questions import clear_answers, get_answer_tables
from churchit.utils import delete_history

ANONYMIZED = "Anonymized"
# Person fields that say who the person is. The last name stays, so the record sorts among its family name.
PERSONAL_FIELDS = (
	"middle_name",
	"nickname",
	"previous_last_name",
	"prefix",
	"suffix",
	"photo",
	"medical_notes",
	"emergency_contact_name",
	"emergency_contact_phone",
	"alergies",
	"anniversary",
	"anniversary_year_unknown",
	"graduation_year",
	"grade",
	"spouse",
	"marital_status",
	"family",
	"user",
	"team_calendar_key",
	"legacy_system",
	"legacy_id",
	"how_heard",
	"primary_email",
	"primary_phone",
)
# Person tables whose every row is personal.
PERSONAL_TABLES = ("emails", "phones", "addresses", "letters", "skills", "relationships")
# Records wholly about the person, by the field naming them, deleted rather than kept.
PERSONAL_DOCTYPES = (
	("Cit Person Note", "person"),
	("Cit Connection Card", "person"),
	("Cit Form Response", "person"),
	("Cit Pickup Restriction", "child"),
	("Cit Group Join Request", "person"),
)
# Records about the person that a church keeps, by the field naming them. Their history, comments, attachments
# and messages are about the person, so those go. A field naming someone in a role, such as caregiver, is not.
RECORDS_ABOUT_THE_PERSON = (
	("Cit Alms Request", "requestor"),
	("Cit Background Check", "person"),
	("Cit Care Assignment", "person"),
	("Cit Care Request", "person"),
	("Cit Communication Consent", "person"),
	("Cit Counseling Case", "person"),
	("Cit Discipline Case", "person"),
	("Cit Follow-up Card", "person"),
	("Cit Event Sign-Up", "person"),
	("Cit Giving Statement", "person"),
	("Cit Member Transfer", "person"),
	("Cit Ministry Team Assignment", "person"),
	("Cit Ministry Team Block", "person"),
	("Cit Online Donation", "person"),
	("Cit Pledge", "person"),
	("Cit Possible Duplicate", "person"),
	("Cit Possible Duplicate", "other_person"),
	("Cit Prayer Request", "requestor"),
	("Cit Visitation Log", "person"),
)
CONNECTION_CARD = "Cit Connection Card"
# What stays on an emptied Connection Card: the reference and the connected site answer the app that sent it, and
# the church says who may see it. The name of the app says nothing about the person.
KEPT_ON_AN_EMPTY_CARD = ("reference", "source_app", "church", "connected_site")
# What stays on a follow-up that such a card started. Its title is the name of the person, who stays as well.
KEPT_ON_AN_EMPTY_FOLLOW_UP = (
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
)
# The records that are made from another one and get a history of their own, by the fields that name that one.
MADE_FROM_A_RECORD = (
	(CARD, "source_type", "source_name"),
	("Communication", "reference_doctype", "reference_name"),
	("ToDo", "reference_type", "reference_name"),
)
# Where Frappe keeps copies of a record, by the fields that name it. `delete_dynamic_links` knows the others.
COPIES = (
	("Communication", "reference_doctype", "reference_name"),
	("Email Queue", "reference_doctype", "reference_name"),
	("Reminder", "reminder_doctype", "reminder_docname"),
	("Tag Link", "document_type", "document_name"),
	("Error Log", "reference_doctype", "reference_name"),
	("Webhook Request Log", "reference_doctype", "reference_document"),
	("Milestone", "reference_type", "reference_name"),
	("Automation Run", "reference_doctype", "reference_name"),
	("Automation Trigger Queue", "ref_doctype", "ref_name"),
)
# What staff add to a record beside its fields, by the fields that name the record.
ADDED_BY_STAFF = (
	("Communication", "reference_doctype", "reference_name"),
	("ToDo", "reference_type", "reference_name"),
	("Comment", "reference_doctype", "reference_name"),
	("File", "attached_to_doctype", "attached_to_name"),
	("Reminder", "reminder_doctype", "reminder_docname"),
	("Tag Link", "document_type", "document_name"),
)
# The login of the individual, when they were signed in, must not stay as who made or changed a record.
NOBODY = {"owner": "Guest", "modified_by": "Guest"}
# What the registrant typed about themselves on a sign-up, which a linked Person makes a copy.
SIGN_UP_REGISTRANT_FIELDS = ("registrant_name", "email", "phone")
# What a message kept on a forgotten record keeps of its address, number and text.
BLANK_MESSAGE = {"recipients": None, "cc": None, "bcc": None, "phone_no": None, "content": ""}
# Field types where a record that names the person can hold a copy of their name or email address.
TEXT_FIELDTYPES = ("Data", "Small Text", "Text", "Long Text", "Text Editor")
MANAGERS = ("Church Manager", "System Manager")


@frappe.whitelist(methods=["POST"])
def anonymize_person(person: str) -> None:
	"""Remove *person*'s personal data and its copies on other records, keeping the record. Changes data.

	For a Church Manager or System Manager who may change the person. It cannot be undone.
	"""
	frappe.only_for(MANAGERS, message=True)
	frappe.get_doc("Cit Person", person).check_permission("write")
	anonymize(person)


def anonymize(person: str, emails: Iterable[str] = ()) -> None:
	"""Remove *person*'s personal data, and the copies of it on the records that name them; keep the record.

	*emails* adds addresses of the person's that their record may no longer show, such as a deletion request's.
	"""
	wait_for_other_removals()
	doc = frappe.get_doc("Cit Person", person)
	names, own_emails = get_identity(doc)
	emails = own_emails | {email.lower() for email in emails}
	first_name, family = doc.first_name, doc.family
	addresses = [row.address for row in doc.addresses]
	# Read before the person leaves their family, spouse and relatives, whose histories name them too.
	histories = {record.document for record in linked_records(person)}
	disable_login(doc.user)
	if doc.spouse:
		# The spouse keeps their own marital status and anniversary; only the link to this record goes.
		frappe.db.set_value("Cit Person", {"name": doc.spouse, "spouse": doc.name}, "spouse", None)
	weddings.forget_spouse(doc.name)
	strip_person(doc)
	doc.save(ignore_permissions=True)
	refresh_search_row(doc)
	remove_relationships_with(person)
	forget(doc.doctype, doc.name, addresses)
	if family:
		leave_family(family, first_name)
	stop_sharing_from("Cit Person", person)
	forget_ai_chats(person)
	forget_records_about(person)
	forget_card_photos(person)
	forget_sign_up_details(person, emails)
	records = linked_records(person)
	remove_copies(records, histories, names, emails)
	# `linked_records` does not show the consent of a withdrawal that ended after this transaction began.
	frappe.db.set_value(
		"Cit Communication Consent", {"person": person}, "person_name", ANONYMIZED, update_modified=False
	)
	for record in records:
		if get_answer_tables(record.doctype):
			clear_answers(frappe.get_doc(record.doctype, record.name))
	doc.add_comment("Info", _("Personal data removed."))


def wait_for_other_removals() -> None:
	"""One removal of a person's data, or withdrawal of a contact, at a time. Each deletes the notices about its
	cards and so locks the place where another one leaves its own: two at once would end in a deadlock."""
	frappe.db.get_value("DocType", CONNECTION_CARD, "name", for_update=True)


def disable_login(user: str | None) -> None:
	"""Disable *user*, so that signing in cannot add the person again from the login's name and email."""
	if user and frappe.db.get_value("User", user, "enabled"):
		login = frappe.get_doc("User", user)
		login.enabled = 0
		login.save(ignore_permissions=True)


def forget_ai_chats(person: str) -> None:
	"""Delete the AI suggestions on the records about *person* and the Flow chats whose runs reference
	the person or such a record, with their runs.

	Churchit's AI actions and suggestions start their runs with such a reference. A record is about the
	person through its field in the lists above, or a Dynamic Link to them (a prayer request for them).
	A chat that names the person without such a reference is not found, so Flow's own retention (Log
	Settings) is the backstop. The Access Log rows of the AI sends stay: they hold no text. Run before
	the notes about the person are deleted.
	"""
	references = defaultdict(set, {"Cit Person": {person}})
	# church-scope: every record about the one person being anonymized, whichever church holds it
	for doctype, fieldname in (*PERSONAL_DOCTYPES, *RECORDS_ABOUT_THE_PERSON):
		references[doctype].update(frappe.get_all(doctype, filters={fieldname: person}, pluck="name"))
	for doctype in {doctype for doctype, _fieldname in (*PERSONAL_DOCTYPES, *RECORDS_ABOUT_THE_PERSON)}:
		for link in frappe.get_meta(doctype).get("fields", {"fieldtype": "Dynamic Link"}):
			filters = {link.options: "Cit Person", link.fieldname: person}
			references[doctype].update(frappe.get_all(doctype, filters=filters, pluck="name"))
	delete_ai_chats(references)


def delete_ai_chats(records: dict[str, set[str]]) -> None:
	"""Delete the AI suggestions on *records*, names by doctype, and the Flow chats whose runs reference one of
	them, with their runs."""
	for doctype, names in records.items():
		for name in names:
			delete_suggestion(doctype, name)
	if not has_flow():
		return
	sessions = {
		session
		for doctype, names in records.items()
		if names
		for session in frappe.get_all(
			"Flow Run",
			filters={"reference_doctype": doctype, "reference_name": ("in", list(names))},
			pluck="session",
		)
	}
	for session in sessions:
		frappe.delete_doc("Flow Session", session, ignore_permissions=True, delete_permanently=True)


def forget_records_about(person: str) -> None:
	"""Delete the notes and connection cards about *person*, and forget the history of the others a church keeps.

	Nothing is left in Deleted Documents. A follow-up card that one of them started loses its reason, which can
	quote the guest's message. The person's open follow-up cards close without their Card Closed
	actions or triggers, so no tag, group or new card is made for them. The follow-up actions run for the person
	keep no error, because a failed text's error can hold the phone number and the message. A connection card that
	another app sent is emptied instead, which ends its follow-up too.
	"""
	outcome = _("Closed when the person's personal data was removed.")
	# church-scope: every record about the one person being anonymized, whichever church holds it
	for card in frappe.get_all(
		CONNECTION_CARD, filters={"person": person, "reference": ("is", "set")}, pluck="name"
	):
		empty_card(card, outcome)
	for doctype, fieldname in PERSONAL_DOCTYPES:
		for name in frappe.get_all(doctype, filters={fieldname: person}, pluck="name"):
			# A follow-up card it started is forgotten below; unlink it so the delete is not refused, and blank
			# its reason, which can quote the record, such as a connection card's message.
			frappe.db.set_value(
				"Cit Follow-up Card",
				{"source_type": doctype, "source_name": name},
				{"source_type": None, "source_name": None, "reason": None},
				update_modified=False,
			)
			frappe.delete_doc(doctype, name, ignore_permissions=True, delete_permanently=True)
	for card in frappe.get_all(CARD, filters={"person": person, "status": OPEN}, pluck="name"):
		close_quietly(card, outcome)
	for doctype, fieldname in RECORDS_ABOUT_THE_PERSON:
		for name in frappe.get_all(doctype, filters={fieldname: person}, pluck="name"):
			forget(doctype, name)
	cards = frappe.get_all("Cit Follow-up Card", filters={"person": person}, pluck="name")
	if cards:
		frappe.db.set_value(
			"Cit Follow-up Action Run", {"card": ("in", cards)}, "error", None, update_modified=False
		)


def empty_card(name: str, outcome: str) -> None:
	"""Take what somebody wrote off the Connection Card *name*, and off all that was made from it, for good.

	The card stays with KEPT_ON_AN_EMPTY_CARD and the status Withdrawn, so the app that sent it can hear that it
	is gone. Each follow-up that it started closes with *outcome* and keeps its title. The person whom the card
	added stays, because the church decides about them.
	"""
	records = get_made_records(CONNECTION_CARD, name)
	follow_ups = {made for doctype, made in records if doctype == CARD}
	# First, because Flow's server can refuse, and a file does not come back after a rollback.
	delete_ai_chats({CONNECTION_CARD: {name}, CARD: follow_ups})
	for follow_up in follow_ups:
		empty_record(CARD, follow_up, KEPT_ON_AN_EMPTY_FOLLOW_UP)
		frappe.db.set_value(ACTION_RUN, {"card": follow_up}, {"error": None, **NOBODY}, update_modified=False)
		if frappe.db.get_value(CARD, follow_up, "status") == OPEN:
			close_quietly(follow_up, outcome)
	empty_record(CONNECTION_CARD, name, KEPT_ON_AN_EMPTY_CARD, status=CARD_WITHDRAWN)
	erase_traces(records)


def forget_deleted_cards(reference: str, connected_site: str | None) -> list[frappe._dict]:
	"""Delete the copy that Frappe keeps of a Connection Card that staff deleted by hand, and the copies of what they
	deleted from it before, such as its follow-up and the comments on both. Returns what each card held.

	*reference* is a whole UUID, and *connected_site* the app on another website that sent the card, or None for an
	app on this site. The copy of a card that anybody else sent stays.
	"""
	filters = {"deleted_doctype": CONNECTION_CARD, "data": ("like", f'%"reference": "{reference}"%')}
	fields = ["deleted_name", "data", "creation"]
	cards = []
	# A locking read finds the copy of a card that staff deleted while this transaction waited for it.
	for copy in frappe.db.get_values("Deleted Document", filters, fields, as_dict=True, for_update=True):
		card = frappe._dict(json.loads(copy.data))
		if (card.connected_site or None) != (connected_site or None):
			continue
		cards.append(card)
		made = [*get_filters_of_copies(copy), ["deleted_doctype", "=", CARD]]
		for record in (copy, *frappe.get_all("Deleted Document", filters=made, fields=fields)):
			delete_history("Deleted Document", get_filters_of_copies(record))
	return cards


def get_filters_of_copies(deleted: frappe._dict) -> list[list]:
	"""The filters of the Deleted Documents about the record in the row *deleted*: this row, and what staff deleted
	from the record before.

	Frappe can give its number to another record, before and after, so only what was deleted in its time counts.
	"""
	return [
		["data", "like", f'%"{deleted.deleted_name}"%'],
		["creation", ">=", json.loads(deleted.data)["creation"]],
		["creation", "<=", deleted.creation],
	]


def get_made_records(doctype: str, name: str) -> list[tuple[str, str]]:
	"""The record, and each follow-up, email and to-do that was made from it or from one of these.

	A locking read also finds an email that staff saved after this transaction began, and the next one waits until
	it ends.
	"""
	# church-scope: what was made from one record, whichever church holds it
	records = [(doctype, name)]
	for record in records:  # it grows
		for made, doctype_field, name_field in MADE_FROM_A_RECORD:
			filters = {doctype_field: record[0], name_field: record[1]}
			# No index finds a follow-up by its source, so a lock would hold them all.
			found = frappe.db.get_values(made, filters, pluck=True, for_update=made != CARD)
			records += [(made, row) for row in found if (made, row) not in records]
	return records


def empty_record(doctype: str, name: str, kept: tuple[str, ...], **values) -> None:
	"""Empty the tables of a record and each of its fields but *kept*, and set *values*. An open form shows it."""
	for table in frappe.get_meta(doctype).get_table_fields():
		frappe.db.delete(table.options, {"parenttype": doctype, "parent": name})
	empty = frappe.get_doc({"doctype": doctype}).get_valid_dict(ignore_virtual=True)
	values = {**{field: empty[field] for field in empty if field not in (*default_fields, *kept)}, **values}
	frappe.get_doc(doctype, name).db_set(values, notify=True)


def erase_traces(records: list[tuple[str, str]]) -> None:
	"""Delete what Frappe and the staff keep about *records*, (doctype, name) pairs: their history, comments,
	files, emails, to-dos, notices and logs, and who made them. Nothing is left in Deleted Documents."""
	# A text saved a moment ago still waits for the search bar's index, and would come there after the delete.
	sync_global_search()
	# Its tags, likes and assignments, and the last comments that Frappe keeps on it for the list.
	blank = dict.fromkeys(frappe.db.OPTIONAL_COLUMNS)
	for doctype, name in reversed(records):  # what was made from a record goes while that record is there
		forget(doctype, name)
		delete_copies(doctype, name)
		delete_dynamic_links(doctype, name)
		# What staff deleted by hand, such as a comment, and the log of a failed job or save name it in a text. An
		# older copy is about another record that had its number, which Frappe can give again.
		created = frappe.db.get_value(doctype, name, "creation")
		delete_history("Deleted Document", {"data": ("like", f'%"{name}"%'), "creation": (">=", created)})
		delete_history("Error Log", {"metadata": ("like", f"%{name}%")})
		delete_for_document(frappe._dict(doctype=doctype, name=name))
		frappe.db.set_value(doctype, name, {**blank, **NOBODY}, update_modified=False)


def delete_late_additions() -> None:
	"""Daily job: erase what staff saved on a Connection Card or its follow-up in the moment when it was emptied.

	The transaction that empties a card cannot see such an email, comment or file. What staff add more than ten
	minutes later stays, because the church can go on with the person. But when a card has something from that
	moment, all that was added since goes with it. A notice from that moment goes alone: Frappe writes the one of an
	assignment, which names the person, in a job of its own. An Alert is the notice of the withdrawal.
	"""
	emptied = {"status": CARD_WITHDRAWN, "modified": (">", add_days(now_datetime(), -2))}
	# church-scope: the cards that were just emptied, whichever church holds them
	for card in frappe.get_all(CONNECTION_CARD, filters=emptied, fields=["name", "modified"]):
		records = get_made_records(CONNECTION_CARD, card.name)
		late = {"creation": ("<", add_to_date(card.modified, minutes=10))}
		for doctype, name in records:
			notices = {"document_type": doctype, "document_name": name, "type": ("!=", "Alert")}
			frappe.db.delete("Notification Log", {**notices, **late})
		if any(
			frappe.db.exists(added, {doctype_field: doctype, name_field: name, **late})
			for doctype, name in records
			for added, doctype_field, name_field in ADDED_BY_STAFF
		):
			erase_traces(records)


def delete_copies(doctype: str, name: str) -> None:
	"""Delete the rows of COPIES about a record, with their tables. A normal delete would leave a comment that
	names who deletes."""
	for copy, doctype_field, name_field in COPIES:
		if tables := frappe.get_meta(copy).get_table_fields():
			filters = {doctype_field: doctype, name_field: name}
			parents = frappe.db.get_values(copy, filters, pluck=True, for_update=True)
			for table in tables if parents else ():
				frappe.db.delete(table.options, {"parenttype": copy, "parent": ("in", parents)})
		delete_references(copy, doctype, name, doctype_field, name_field)


def forget_sign_up_details(person: str, emails: set[str]) -> None:
	"""Clear what a registrant typed about themselves on *person*'s own sign-ups, and delete the answers given
	for *person* as an attendee of any sign-up, with that sign-up's change history. The others' answers stay.
	"""
	forget_unlinked_sign_ups(emails)
	# church-scope: the sign-ups of the one person being anonymized, whichever church holds them
	frappe.db.set_value(
		"Cit Event Sign-Up",
		{"person": person},
		dict.fromkeys(SIGN_UP_REGISTRANT_FIELDS),
		update_modified=False,
	)
	rows = frappe.get_all(
		"Cit Event Sign-Up Attendee",
		filters={"parenttype": "Cit Event Sign-Up", "person": person},
		fields=["name", "parent"],
	)
	if rows:
		frappe.db.delete(
			"Cit Question Answer",
			{"parenttype": "Cit Event Sign-Up", "attendee": ("in", [row.name for row in rows])},
		)
		frappe.db.delete(
			"Version", {"ref_doctype": "Cit Event Sign-Up", "docname": ("in", [row.parent for row in rows])}
		)


def forget_unlinked_sign_ups(emails: set[str]) -> None:
	"""Forget the guest sign-ups made with one of *emails* and linked to nobody, as the person's own.

	`link_registrant` leaves a sign-up unlinked when the person is already signed up for the event.
	"""
	if not emails:
		return

	SignUp = frappe.qb.DocType("Cit Event Sign-Up")
	# church-scope: the sign-ups of the one person being anonymized, whichever church holds them
	names = (
		frappe.qb.from_(SignUp)
		.select(SignUp.name)
		.where(Coalesce(SignUp.person, "") == "")
		.where(Lower(SignUp.email).isin(list(emails)))
	).run(pluck=True)
	for name in names:
		doc = frappe.get_doc("Cit Event Sign-Up", name)
		for row in doc.attendees:
			if doc.is_registrant_row(row):
				frappe.db.set_value(row.doctype, row.name, "attendee_name", ANONYMIZED, update_modified=False)
		# The title named the typed name, as set_title builds it.
		event_name = frappe.db.get_value("Cit Event", doc.event, "event_name")
		title = " - ".join(part for part in (event_name, ANONYMIZED) if part)
		frappe.db.set_value(
			doc.doctype,
			name,
			{**dict.fromkeys(SIGN_UP_REGISTRANT_FIELDS), "title": title},
			update_modified=False,
		)
		clear_answers(doc)
		forget(doc.doctype, name)


def get_identity(doc: Document) -> tuple[set[str], set[str]]:
	"""The names *doc* goes by and its email addresses, as a copy on another record spells them.

	The names come from the name fields as well as the stored ones, which Frappe's own deletion request may
	have redacted already.
	"""
	names = {
		doc.full_name,
		doc.display_name,
		" ".join(filter(None, (doc.first_name, doc.last_name))),
		get_display_name(doc.first_name, doc.last_name, doc.nickname, doc.suffix),
	}
	emails = {row.email_address.lower() for row in doc.emails if row.email_address}
	return {name for name in names if name and name != ANONYMIZED}, emails


def strip_person(doc: Document) -> None:
	"""Clear what says who *doc* is, keeping the last name and the life events and positions a church counts."""
	doc.update({fieldname: None for fieldname in PERSONAL_FIELDS})
	doc.update({"first_name": ANONYMIZED, "gender": UNVERIFIED_GENDER, "hide_from_directory": 1})
	for fieldname in PERSONAL_TABLES:
		doc.set(fieldname, [])
	doc.set("life_events", [row for row in doc.life_events if row.event_type not in (BIRTH, WEDDING)])
	for row in doc.life_events:
		row.update({"location": None, "notes": None})
	for row in doc.positions:
		row.notes = None
	blank_church_fields(doc)


def blank_church_fields(doc: Document) -> None:
	"""Clear each field added with Customize Form, mandatory ones too, since any of them may be personal.

	A workflow's state field stays: a blank state is a move back to the first state, which the workflow refuses.
	"""
	workflow = get_workflow_name(doc.doctype)
	state_field = workflow and get_workflow_state_field(workflow)
	for field in doc.meta.get_custom_fields():
		if field.fieldname == state_field:
			continue
		if field.fieldtype in table_fields:
			doc.set(field.fieldname, [])
		elif field.fieldtype not in no_value_fields:
			doc.set(field.fieldname, None)
	doc.flags.ignore_mandatory = True


def leave_family(family: str, first_name: str) -> None:
	"""Anonymize the person's *family* when no one is left in it, else take their *first_name* off its name, and
	off the text and history of the family and of the records that name it, which copy the family's name.

	A household is named after its primary contact, "Doe - John", so the name becomes "Doe".
	"""
	if not frappe.db.exists("Cit Family Members", {"parenttype": "Cit Family", "parent": family}):
		anonymize_family(family)
		return
	first_name_suffix = re.compile(rf"(?<=\S)\s*-\s*{re.escape(first_name)}\s*$", re.IGNORECASE)
	family_name = frappe.db.get_value("Cit Family", family, "family_name")
	if (surname := first_name_suffix.sub("", family_name)) != family_name:
		frappe.db.set_value("Cit Family", family, "family_name", surname)
		refresh_search_row(frappe.get_doc("Cit Family", family))
	records = get_records_naming("Cit Family", family)
	for record in records:
		scrub_record(record, [(first_name_suffix, "")])
	histories = {("Cit Family", family)} | {record.document for record in records}
	scrub_history(histories, [(first_name_suffix, "")], [first_name])


def anonymize_family(family: str) -> None:
	"""Strip a family left with no one in it, whose name and contact details were its last member's, and write
	Anonymized for its name on the records that name it, such as the title of an Alms Request for it."""
	doc = frappe.get_doc("Cit Family", family)
	family_name = doc.family_name
	addresses = [row.address for row in doc.addresses]
	doc.update({"family_name": ANONYMIZED, "photo": None, "legacy_system": None, "legacy_id": None})
	for fieldname, *_rest in CONTACT_TABLES:
		doc.set(fieldname, [])
	blank_church_fields(doc)
	doc.save(ignore_permissions=True)
	refresh_search_row(doc)
	forget(doc.doctype, doc.name, addresses)
	if family_name and family_name != ANONYMIZED:
		records = get_records_naming("Cit Family", family)
		remove_copies(records, {record.document for record in records}, {family_name}, set())


def forget(doctype: str, name: str, addresses: Iterable[str] = ()) -> None:
	"""Delete a record's change history, comments and attachments, and each of *addresses* nothing links to now.

	The messages kept on the record lose their addresses and text but stay, so a Church Email still counts its
	copy and never sends it again.
	"""
	attachments = frappe.get_all(
		"File", filters={"attached_to_doctype": doctype, "attached_to_name": name}, pluck="name"
	)
	for file in attachments:
		frappe.delete_doc("File", file, ignore_permissions=True, delete_permanently=True)
	frappe.db.delete("Version", {"ref_doctype": doctype, "docname": name})
	comments = {"reference_doctype": doctype, "reference_name": name}
	if edited := frappe.db.get_values("Comment", comments, pluck=True, for_update=True):
		# An edited comment keeps its old text in a history of its own.
		frappe.db.delete("Version", {"ref_doctype": "Comment", "docname": ("in", edited)})
	frappe.db.delete("Comment", comments)
	frappe.db.set_value(
		"Communication",
		{"reference_doctype": doctype, "reference_name": name},
		BLANK_MESSAGE,
		update_modified=False,
	)
	# Frappe keeps the start of each comment and message on the record itself, for its list view.
	update_comments_in_parent(doctype, name, [])
	for address in set(addresses):
		if not get_linked_docs(frappe.get_doc("Address", address)):
			frappe.delete_doc("Address", address, ignore_permissions=True, delete_permanently=True)


def remove_copies(
	records: list[LinkedRecord], histories: set[tuple[str, str]], names: set[str], emails: set[str]
) -> None:
	"""Write Anonymized for each of *names* and remove each of *emails*, in the text fields of *records* and in
	the change history of each (doctype, name) of *histories*."""
	# The longest name first, so "John Doe Jr." goes whole before "John Doe".
	replacements = [
		(re.compile(rf"(?<!\w){re.escape(name)}(?!\w)"), ANONYMIZED)
		for name in sorted(names, key=len, reverse=True)
	]
	replacements += [(re.compile(re.escape(email), re.IGNORECASE), "") for email in emails]
	for record in records:
		scrub_record(record, replacements)
	scrub_history(histories, replacements, names | emails)


def scrub_record(record: LinkedRecord, replacements: list[tuple[re.Pattern, str]]) -> None:
	"""Apply each (pattern, replacement) of *replacements* to the text fields of *record*."""
	fields = [
		df.fieldname
		for df in frappe.get_meta(record.doctype).fields
		if df.fieldtype in TEXT_FIELDTYPES and not df.is_virtual
	]
	values = frappe.db.get_value(record.doctype, record.name, fields, as_dict=True) if fields else {}
	changed = {
		fieldname: scrubbed
		for fieldname, value in (values or {}).items()
		if value and (scrubbed := scrub_text(value, replacements)) != value
	}
	if changed:
		frappe.db.set_value(record.doctype, record.name, changed, update_modified=False)
		if frappe.get_meta(record.doctype).get_global_search_fields():
			refresh_search_row(frappe.get_doc(*record.document))


def scrub_text(text: str, replacements: list[tuple[re.Pattern, str]]) -> str | None:
	"""*text* with each (pattern, replacement) of *replacements* applied, None when nothing is left."""
	scrubbed = text
	for pattern, replacement in replacements:
		scrubbed = pattern.sub(replacement, scrubbed)
	return text if scrubbed == text else (scrubbed.strip() or None)


def scrub_history(
	documents: Iterable[tuple[str, str]], replacements: list[tuple[re.Pattern, str]], texts: Iterable[str]
) -> None:
	"""Apply *replacements* to each text in the change history of each (doctype, name) of *documents*, where a
	Version row holds one of *texts*."""
	by_doctype = defaultdict(list)
	for doctype, name in documents:
		by_doctype[doctype].append(name)
	or_filters = [["data", "like", get_like_pattern(text)] for text in texts]
	for doctype, docnames in by_doctype.items():
		filters = {"ref_doctype": doctype, "docname": ("in", docnames)}
		versions = frappe.get_all("Version", filters=filters, or_filters=or_filters, fields=["name", "data"])
		for version in versions:
			data = json.loads(version.data)
			if (scrubbed := scrub_value(data, replacements)) != data:
				# The JSON as Version.set_diff writes it.
				text = frappe.as_json(scrubbed, indent=None, separators=(",", ":"))
				frappe.db.set_value("Version", version.name, "data", text, update_modified=False)


def scrub_value(value, replacements: list[tuple[re.Pattern, str]]):
	"""*value*, read from a Version row's JSON, with *replacements* applied to each text in it."""
	if isinstance(value, str):
		# The timeline shows a None as "null".
		return scrub_text(value, replacements) or ""
	if isinstance(value, list):
		return [scrub_value(item, replacements) for item in value]
	if isinstance(value, dict):
		return {key: scrub_value(item, replacements) for key, item in value.items()}
	return value


def get_like_pattern(text: str) -> str:
	"""A LIKE pattern for *text* as a Version row spells it: JSON, which writes non-ASCII as \\u escapes."""
	spelled = json.dumps(text)[1:-1]
	return "%" + re.sub(r"[\\%_]", lambda match: "\\" + match.group(), spelled) + "%"


def refresh_search_row(doc: Document) -> None:
	"""Take *doc*'s old text out of the search bar now and queue its new text.

	A save only queues the new text for Frappe's sync every 15 minutes, and `db.set_value` skips the index. The
	index is a MyISAM table, so a rollback does not put the old row back; the next save of *doc* does.
	"""
	delete_for_document(doc)
	update_global_search(doc)


def anonymize_on_data_deletion(doc: Document, method=None) -> None:
	"""doc_events on_change of Personal Data Deletion Request: anonymize the Person of a deleted login.

	Frappe gives the login the request's name before it marks the request Deleted, and may have redacted the
	address on the person's record by then, so the request's own address is passed on.
	"""
	if doc.status != "Deleted":
		return
	# Frappe writes the new name into Mobile No too, and refuses to save a login whose phone number is no number.
	frappe.db.set_value("User", doc.name, "mobile_no", None)
	# church-scope: the people of one deleted login, whichever church they belong to
	for person in frappe.get_all("Cit Person", filters={"user": doc.name}, pluck="name"):
		anonymize(person, emails=[doc.email])


# People the daily job anonymizes in one run; the rest wait for the next day.
REMOVALS_PER_RUN = 50


def remove_due_personal_data() -> None:
	"""Daily job: remove the personal data of people Inactive longer than People Settings allows.

	A run takes the longest Inactive first, up to `REMOVALS_PER_RUN`, and commits each person, so a person who
	fails is logged and the others still go.
	"""
	years = get_retention_years()
	if not years:
		return
	Person = frappe.qb.DocType("Cit Person")
	# church-scope: People Settings' rule covers every church's people and shows nobody anything
	query = get_due_query(Person, frappe.utils.add_years(frappe.utils.today(), -years))
	for person, inactive_since in (
		query.select(Person.name, Person.inactive_since).limit(REMOVALS_PER_RUN).run()
	):
		try:
			anonymize(person)
			frappe.get_doc("Cit Person", person).add_comment(
				"Info",
				_("Removed because the person has been Inactive since {0}, {1} years or more.").format(
					frappe.utils.formatdate(inactive_since), years
				),
			)
			frappe.db.commit()
		except Exception:
			frappe.db.rollback()
			frappe.log_error(
				_("Could not remove the personal data of {0}").format(person),
				reference_doctype="Cit Person",
				reference_name=person,
			)


def get_retention_years() -> int:
	"""People Settings' years Inactive before personal data is removed; 0 removes nothing."""
	return frappe.utils.cint(frappe.db.get_single_value("Cit People Settings", "remove_inactive_after_years"))


def get_due_query(Person, inactive_by):
	"""Query on *Person* for the living people Inactive since *inactive_by* or before whose data is still there.

	It selects nothing and reads every church: the caller picks the columns and the scope.
	"""
	return (
		frappe.qb.from_(Person)
		.where(
			(Person.membership_status == INACTIVE)
			& (Person.inactive_since <= inactive_by)
			& (Person.first_name != ANONYMIZED)
			& living_people_filter(Person)
		)
		.orderby(Person.inactive_since)
		.orderby(Person.name)
	)
