"""
Sample data for the Church app.

Creates a realistic set of sample records so new users can explore the app
immediately after installation.  Intended to be called from the setup wizard
when the user opts in to sample data.

All inserts are idempotent, so they are safe to run more than once on the same site.
"""

import json
from contextlib import contextmanager

import frappe
from frappe import _
from frappe.model.delete_doc import delete_dynamic_links
from frappe.model.naming import NamingSeries
from frappe.utils import add_days, add_months, get_last_day, getdate
from frappe.website.utils import clear_website_cache

from churchit.church_scope import root_church
from churchit.cit_communications.doctype.cit_communication_consent.cit_communication_consent import (
	EMAIL,
	GIVEN,
	WITHDRAWN,
)
from churchit.cit_communications.doctype.cit_communication_purpose.cit_communication_purpose import (
	CHURCH_NEWS,
)
from churchit.cit_ministries.doctype.cit_event_sign_up.cit_event_sign_up import get_seat_limits
from churchit.cit_payroll.doctype.cit_pay_run.cit_pay_run import save_from_run
from churchit.cit_payroll.lines import CHURCH_SHARE, PAY, WITHHELD
from churchit.cit_payroll.packs import RECORD_ONLY
from churchit.cit_payroll.paydays import get_payday_in_month
from churchit.cit_payroll.periods import LAST_DAY, MIDDLE, MONTHLY, TWICE_A_MONTH
from churchit.cit_payroll.roster import Roster
from churchit.cit_people import summaries
from churchit.cit_people.doctype.cit_background_check_type.cit_background_check_type import (
	CHILD_SAFETY_TRAINING,
)
from churchit.cit_people.doctype.cit_discipline_case.cit_discipline_case import REMOVED_FROM_MEMBERSHIP
from churchit.cit_people.doctype.cit_marital_status.cit_marital_status import MARRIED
from churchit.cit_people.doctype.cit_note_category.cit_note_category import GENERAL, PASTORAL_CARE
from churchit.cit_people.followup import add_card
from churchit.cit_people.membership import MEMBER, REGULAR_ATTENDER
from churchit.cit_people.position_profiles import sync_all_role_profiles
from churchit.cit_summary import metrics
from churchit.contacts import get_primary_email
from churchit.patches.after_install import DEFAULT_CHURCH_ABBREVIATION, DEFAULT_CHURCH_NAME
from churchit.query import this_week
from churchit.scripture import get_default_translation
from churchit.utils import delete_history

_PATHWAY = "Next Steps"
# (step, its smart list, the list's Person filters), in the order people usually take them.
_PATHWAY_STEPS = [
	("First Visit", "Has Attended", [["Cit Person", "first_attended_on", "is", "set"]]),
	("Joined a Group", "In a Group", [["Cit Person", "group_count", ">=", 1]]),
	("Baptized", "Baptized", [["Cit Life Event", "event_type", "=", "Baptism"]]),
	("Serving", "Serving", [["Cit Person", "last_served_on", "is", "set"]]),
]
# Skills the sample people have, beside the starting spiritual gifts: (name, description).
_SKILLS = [
	("Harp", "Plays the harp well enough to lead the congregation in song (1 Samuel 16:23)."),
	("Tentmaking", "Makes and mends tents, awnings and canvas covers (Acts 18:3)."),
]
# The sample data names the starter church after the church that sent out Barnabas and Saul (Acts 13:1 to 3).
_STARTER_CHURCH = (DEFAULT_CHURCH_NAME, DEFAULT_CHURCH_ABBREVIATION)
_SAMPLE_CHURCH = ("Church at Antioch", "ANTIOCH")
# Before its people came from the Bible, the sample data made these logins, addresses and skills. A site
# that loaded that sample data deletes them with the rest, so no login with a known password stays behind.
_EARLIER_LOGINS = (
	"mary.johnson@example.com",
	"sarah.wilson@example.com",
	"robert.johnson@example.com",
	"david.thompson@example.com",
	"lisa.thompson@example.com",
	"james.wilson@example.com",
)
_EARLIER_HOME_ADDRESSES = (
	"Wilson - James",
	"Johnson - Robert",
	"Thompson - David",
	"Martha Evans",
	"Rachel Cooper",
	"Samuel Brooks",
)
_EARLIER_SKILLS = [
	("Piano", "Plays the piano well enough to accompany the congregation."),
	("Carpentry", "Builds and repairs things made of wood."),
]
_SMART_LIST_FIELDS = [
	["name", "Cit Person"],
	["full_name", "Cit Person"],
	["family", "Cit Person"],
	["membership", "Cit Person"],
]

# Ordered deletion steps: (is_submittable, doctype, filters).
_DELETE_STEPS = [
	# Leaf docs that link to events / people / rooms. Delete these first.
	(False, "Cit Bulletin", {}),
	(False, "Cit Meeting Minutes", {}),
	(False, "Cit Room Booking", {}),
	(False, "Cit Task", {}),
	(False, "Cit Asset", {}),
	(False, "Cit Room", {}),
	(False, "Cit Location", {}),
	(False, "Cit Song", {}),
	(False, "Cit Prayer", {}),
	(True, "Cit Fund Transfer", {}),
	(False, "Cit Ministry Team Assignment", {}),
	(False, "Cit Ministry Team Position", {}),
	(False, "Cit Ministry", {"ministry_name": ["!=", "General"]}),
	(False, "Cit Group Join Request", {}),
	(False, "Cit Group File", {}),
	(False, "Cit Group", {}),
	(False, "Cit Belief", {}),
	(False, "Cit Sermon", {}),
	(False, "Cit Sermon Handout", {}),
	(False, "Cit Sermon Series", {}),
	(False, "Cit Memory Session", {}),
	(False, "Cit Bible Memory Item", {}),
	(False, "Cit Event Sign-Up", {}),
	(False, "Cit Event Check-In", {}),
	(False, "Cit Event", {}),
	(False, "Cit Form Response", {}),
	(False, "Cit Question Set", {}),
	(False, "Cit Sign-Up Item", {}),
	(False, "Cit Visitation Log", {}),
	(False, "Cit Member Transfer", {}),
	(False, "Cit Counseling Case", {}),
	(False, "Cit Care Request", {}),
	(False, "Cit Care Assignment", {}),
	# A recorded payment goes before its pay run, and a run before the Expenses that it made.
	(True, "Cit Payroll Due Item", {}),
	(True, "Cit Pay Run", {}),
	(False, "Cit Pay Slip", {}),
	(False, "Cit US Tax Answers", {}),
	(False, "Cit Payroll Worker", {}),
	(False, "Cit Payroll Employer", {}),
	(True, "Cit Expense", {}),
	(False, "Cit Alms Request", {}),
	(False, "Cit Prayer Request", {}),
	(False, "Cit Vendor", {}),
	(False, "Cit Budget", {}),
	(False, "Cit Expense Type", {}),
	(False, "Cit Giving Statement", {}),
	(False, "Cit Online Donation", {}),
	(False, "Cit Weekly Metrics", {}),
	(True, "Cit Collection", {}),
	(False, "Cit Pledge", {}),
	(False, "Cit Pledge Campaign", {}),
	(False, "Cit Fund", {}),
	(False, "Cit Missionary", {}),
	(False, "Cit Missionary Agency", {}),
	(False, "Cit Background Check", {}),
	(False, "Cit Connection Card", {}),
	(False, "Cit Person Note", {}),
	(False, "Cit Communication Consent", {}),
	(False, "Cit Follow-up Card", {}),
	(False, "Cit Follow-up Workflow", {}),
	# A pathway names its smart lists, so it goes before them.
	(False, "Cit Pathway", {}),
	(False, "Report", {"name": ["in", [smart_list for _step, smart_list, _filters in _PATHWAY_STEPS]]}),
	(False, "Cit Pickup Restriction", {}),
	(False, "Cit Family", {}),
	(False, "Cit Discipline Case", {}),
	(False, "Cit Person", {}),
	# Skills are shared lookups, so only the sample's own go.
	(
		False,
		"Cit Skill",
		{
			"name": ["in", [name for name, _ in _SKILLS + _EARLIER_SKILLS]],
			"description": ["in", [text for _, text in _SKILLS + _EARLIER_SKILLS]],
		},
	),
]

# ---------------------------------------------------------------------------
# Public entry points
# ---------------------------------------------------------------------------


def setup_wizard_complete(args):
	"""Hook called by Frappe's setup wizard on completion.

	Creates sample data when the user opts in during setup.
	"""
	if args and args.get("create_sample_data"):
		create_sample_data()
		# The wizard shows the response's messages, one for each fund change and spouse link.
		frappe.clear_messages()


def get_root_church() -> str:
	"""The top church record, whatever name the church gave it."""
	church = root_church()
	if not church:
		frappe.throw(_("There is no church yet. Create the church record first."))
	return church


@frappe.whitelist(methods=["POST"])
def create() -> None:
	"""Create the sample people, families, funds and events. Changes data.

	Usage:  frappe.call("churchit.setup.sample_data.create")
	"""
	frappe.only_for("System Manager")
	create_sample_data()
	frappe.clear_messages()
	frappe.msgprint(_("Sample data has been created."), indicator="green", alert=True)


@frappe.whitelist(methods=["POST"])
def delete() -> None:
	"""Remove the sample data, and every record that points at it. Changes data.

	Usage:  frappe.call("churchit.setup.sample_data.delete")
	"""
	frappe.only_for("System Manager")
	delete_sample_data()
	frappe.clear_messages()
	frappe.msgprint(_("Sample data has been removed."), indicator="green", alert=True)


@frappe.whitelist(methods=["GET"])
def get_status() -> dict:
	"""Say whether the sample data is loaded and whether the user may change it. Reads only."""
	frappe.only_for(["Church Manager", "System Manager"])
	return {
		"is_loaded": bool(
			frappe.db.exists("User", {"name": ["in", [_CHURCH_MANAGER_EMAIL, *_EARLIER_LOGINS]]})
		),
		"can_change": "System Manager" in frappe.get_roles(),
	}


def create_sample_data():
	"""Create all sample data in dependency order."""
	frappe.flags.in_sample_setup = True
	try:
		_create_sample_data()
	finally:
		frappe.flags.in_sample_setup = False


def _create_sample_data():
	_refuse_beside_the_earlier_sample_data()
	_name_the_church()

	position_refs = _create_positions()
	people = _create_people(position_refs)
	_open_discipline_case(people)
	_create_sample_users(people)

	families = _create_families()
	_assign_families(people, families)
	_assign_spouses(people)
	_set_primary_contacts(people, families)
	_create_person_letters(people)
	_create_relationships(people)
	_create_pickup_restriction(people)
	_create_person_skills(people)

	agencies = _create_missionary_agencies()
	_create_missionaries(people, agencies)

	funds = _create_funds()
	expense_types = _create_expense_types(funds)
	_create_vendors(expense_types)
	group_roles = _get_group_role_refs()

	_create_collections(people, funds)
	_create_demo_giving_history(people, funds)
	_create_expenses(expense_types)
	_create_payroll(expense_types)
	_set_sample_fund_goal(funds)
	_create_budget(expense_types)
	_create_pledges(people, funds)
	_create_demo_pledge_gifts(people, funds)
	_create_demo_giving_statement(people)
	_create_form(people)

	_create_prayer_requests(people)
	_create_member_transfers(people)
	_create_visitations(people)
	_create_care_assignments(people)
	_create_care_requests(people)
	_create_counseling_cases(people)
	_create_alms_requests(people)

	sign_up_items = _create_sign_up_items()
	_create_events(sign_up_items, funds)
	_create_event_sign_ups(people, sign_up_items)
	_create_paid_sign_ups(people)
	_create_event_check_ins(people)
	_create_past_sunday_attendance(people)
	_create_meeting_minutes(people)
	_create_bulletin()
	_set_live_stream()

	_create_bible_memory_items()

	_create_beliefs()

	sermon_series = _create_sermon_series(people)
	_create_sermons(people, sermon_series, _create_sermon_handout())
	_create_members_page()

	_create_background_checks(people)
	groups = _create_groups(people, group_roles)
	_create_group_join_request(people, groups)
	_create_group_meetings(groups)
	_create_group_file(groups)

	_create_ministries(groups)
	_create_ministry_team_positions(people)
	_create_demo_serving(people)

	_create_fund_transfers(funds)

	_create_prayers(people)

	_create_songs()

	locations = _create_locations()
	rooms = _create_rooms(locations)
	_create_room_bookings(rooms, people)
	_create_church_assets(locations)
	_create_equipment_loan(people)

	_create_church_tasks(people)
	_create_assignments(people)

	# The check-ins are imported, so the newcomer workflow starts no card on those members.
	_create_follow_up(people)
	_create_person_notes(people)
	_create_consents(people)
	_create_connection_cards(people)
	_create_pathway()

	# After the collections and check-ins, so the Summary charts have weeks to show. The queued
	# summary refresh runs after the commit, too late for this week's group and serving counts.
	summaries.refresh(list(people.values()))
	metrics.record_recent_weeks()


def delete_sample_data():
	"""Execute all deletion steps"""
	frappe.flags.in_sample_setup = True
	try:
		_delete_sample_data()
	finally:
		frappe.flags.in_sample_setup = False


def _delete_sample_data():
	get_root_church()

	# The doctypes this delete empties. Their history goes first: deleting a record unlinks the old
	# Communications about its name, which would then be found by nothing.
	emptied = sorted(
		{
			doctype
			for _submittable, doctype, filters in _DELETE_STEPS
			if frappe.db.count(doctype, filters) == frappe.db.count(doctype)
		}
	)
	_clear_history(emptied)

	# A workflow deletes its board on the way out, but keeps a copy in Deleted Document.
	_delete_docs(
		"Kanban Board", {"name": ["in", frappe.get_all("Cit Follow-up Workflow", pluck="kanban_board")]}
	)
	for submittable, doctype, filters in _DELETE_STEPS:
		if submittable:
			_delete_submittable_docs(doctype, filters)
		else:
			_delete_docs(doctype, filters)

	_restore_church_name()
	_delete_members_page()
	_clear_live_stream()
	_delete_sample_addresses()
	# Event Types survive; their template links point at deleted Events.
	frappe.db.set_value("Cit Event Type", {"template_event": ["is", "set"]}, "template_event", None)

	_delete_sample_users()
	# Again, for what a cascade of the steps left, and only for doctypes that really are empty now.
	emptied = [doctype for doctype in emptied if not frappe.db.count(doctype)]
	_clear_history(emptied)
	_reset_series(emptied)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _this_week_in(day_offset, year):
	"""Return the date (as string) of the weekday *day_offset* days after today, inside
	this week (`query.this_week`), moved to *year*.

	A day past the last day of the week wraps round to the first, so a birthday or anniversary made
	this way shows up in the "this week" cards and reports whenever sample data is created.
	*year* is a leap year, so a Feb 29 in this week exists in it."""
	start, _end = this_week()
	target = add_days(start, ((getdate() - start).days + day_offset) % 7)
	return str(target.replace(year=year))


def _near_date(day_offset):
	"""Return a date string *day_offset* days from today (negative = past)."""
	return str(add_days(getdate(), day_offset))


def _near_datetime(day_offset, time="10:00:00"):
	"""Return a datetime string *day_offset* days from today with given time."""
	return f"{_near_date(day_offset)} {time}"


def _insert_if_missing(doctype, filters, **fields):
	"""Insert a record only if it does not already exist.

	Returns the name of the existing or newly created record.
	"""
	existing = frappe.db.exists(doctype, filters)
	if existing:
		return existing

	doc = frappe.get_doc({"doctype": doctype, **fields})
	doc.insert(ignore_permissions=True)
	return doc.name


@contextmanager
def _as_quiet_import():
	"""Insert the way Data Import does with Don't Send Emails: Frappe runs no Notification, and a check-in
	starts no follow-up card.

	That skips the field defaults too, so the record comes from `frappe.new_doc`.
	"""
	flags = frappe.flags.in_import, frappe.flags.mute_emails
	frappe.flags.in_import = frappe.flags.mute_emails = True
	try:
		yield
	finally:
		frappe.flags.in_import, frappe.flags.mute_emails = flags


def _backdate(doctype, name, date):
	"""Date a record as entered on *date*, so the Summary's "since last year"
	change, which compares with what existed then, has something to show."""
	frappe.db.set_value(doctype, name, "creation", date, update_modified=False)


def _resolve_link(doctype, title_field, value):
	"""Look up the hash name for a record given its display value."""
	return frappe.db.get_value(doctype, {title_field: value}, "name")


def _point_geojson(lat, lon):
	"""GeoJSON string for a single point, as stored by the Geolocation fieldtype."""
	return json.dumps(
		{
			"type": "FeatureCollection",
			"features": [
				{
					"type": "Feature",
					"geometry": {"type": "Point", "coordinates": [lon, lat]},
					"properties": {},
				}
			],
		}
	)


def _delete_docs(doctype, filters):
	"""Delete all docs matching *filters* permanently, with the rows Frappe keeps about them elsewhere.

	Newest first, so each delete steps the Series counter back, and a tree's children before their parent.
	"""
	order_by = "lft desc" if frappe.get_meta(doctype).is_tree else "name desc"
	records = frappe.get_all(doctype, filters=filters, fields=["name", "creation"], order_by=order_by)
	if not records:
		return

	# A to-do updates the record it is about when deleted, so it goes before that record.
	if doctype != "ToDo":
		_delete_docs("ToDo", {"reference_type": doctype, "reference_name": ["in", [r.name for r in records]]})

	for record in records:
		deleted_at = frappe.utils.now()
		try:
			frappe.delete_doc(
				doctype, record.name, force=True, ignore_permissions=True, delete_permanently=True
			)
		except frappe.DoesNotExistError:
			continue
		# Frappe queues this after the commit; run now, so the versions and comments go in this transaction.
		delete_dynamic_links(doctype, record.name)
		_delete_traces(doctype, record, deleted_at)


def _delete_traces(doctype, record, deleted_at):
	"""Remove the rows about a deleted record that Frappe's own clean-up keeps.

	Its queued emails, milestones, permission changes and the note of the delete. Only rows made since the record was,
	as a name can be used again.
	"""
	since = [">=", record.creation]
	emails = frappe.get_all(
		"Email Queue",
		filters={"reference_doctype": doctype, "reference_name": record.name, "creation": since},
		pluck="name",
	)
	if emails:
		frappe.db.delete("Email Queue Recipient", {"parent": ["in", emails]})
		frappe.db.delete("Email Queue", {"name": ["in", emails]})
	frappe.db.delete(
		"Milestone", {"reference_type": doctype, "reference_name": record.name, "creation": since}
	)
	frappe.db.delete(
		"Permission Log", {"for_doctype": doctype, "for_document": record.name, "creation": since}
	)
	frappe.db.delete(
		"Comment",
		{
			"comment_type": "Deleted",
			"reference_doctype": doctype,
			"subject": f"{_(doctype)} {record.name}",
			"creation": [">=", deleted_at],
		},
	)


def _delete_submittable_docs(doctype, filters):
	"""Cancel the submitted docs matching *filters*, newest first, then delete them all."""
	# The latest payday goes first, and a Correction before the run that it puts right.
	order_by = "payday desc, run_type, name desc" if doctype == "Cit Pay Run" else "name desc"
	for name in frappe.get_all(doctype, filters={**filters, "docstatus": 1}, order_by=order_by, pluck="name"):
		frappe.get_doc(doctype, name).cancel()
	_delete_docs(doctype, filters)


# Their controllers number these by the year of the payday, as in PAY-2026-0001.
_YEARLY_SERIES = {"Cit Pay Run": "PAY-____-", "Cit Pay Slip": "SLIP-____-"}


def _reset_series(emptied):
	"""Number the next record of each emptied doctype from 1 again. No Series row counts from 0."""
	for doctype in emptied:
		autoname = frappe.get_meta(doctype).autoname or ""
		if ".#" in autoname:
			frappe.db.delete("Series", {"name": NamingSeries(autoname).get_prefix()})
		if doctype in _YEARLY_SERIES:
			frappe.db.delete("Series", {"name": ["like", _YEARLY_SERIES[doctype]]})


# Tables that keep rows about the records of another doctype: (doctype, the field that names that doctype).
# Each is a log, a share, a follow or a link row that means nothing once its record is gone.
_HISTORY = (
	("Version", "ref_doctype"),
	("Comment", "reference_doctype"),
	("Notification Log", "document_type"),
	("DocShare", "share_doctype"),
	("Deleted Document", "deleted_doctype"),
	("Permission Log", "for_doctype"),
	("Permission Log", "reference_type"),
	("Activity Log", "reference_doctype"),
	("Access Log", "export_from"),
	("Milestone", "reference_type"),
	("Document Follow", "ref_doctype"),
	("View Log", "reference_doctype"),
	("Tag Link", "document_type"),
	("Email Unsubscribe", "reference_doctype"),
	("Document Share Key", "reference_doctype"),
	("Submission Queue", "ref_doctype"),
	("Workflow Action", "reference_doctype"),
	("Reminder", "reminder_doctype"),
	("Auto Repeat", "reference_doctype"),
	("Automation Run", "reference_doctype"),
	# The links of an Address or Contact; the Address or Contact stays.
	("Dynamic Link", "link_doctype"),
	("Energy Point Log", "reference_doctype"),
)
# A row that is about another record and only mentions one of the emptied doctype loses the mention.
_MENTIONS = (
	("Activity Log", "timeline_doctype", "timeline_name"),
	("Activity Log", "link_doctype", "link_name"),
)


def _clear_history(emptied):
	"""Delete every row that refers to a record of a doctype the delete empties, the sample's and a church's own.

	Its next record gets number 1 again, and must not take over the history of an old record with that name.
	"""
	if not emptied:
		return

	_delete_communications(emptied)
	_delete_docs("ToDo", {"reference_type": ["in", emptied]})
	# Through the File controller, so the file on disk goes too.
	_delete_docs(
		"File", {"attached_to_doctype": ["in", emptied], "attached_to_name": ["is", "set"], "is_folder": 0}
	)
	# Through its controller, which drops the user's cached permissions.
	_delete_docs("User Permission", {"allow": ["in", emptied]})
	emails = frappe.get_all("Email Queue", filters={"reference_doctype": ["in", emptied]}, pluck="name")
	frappe.db.delete("Email Queue Recipient", {"parent": ["in", emails or [""]]})
	frappe.db.delete("Email Queue", {"name": ["in", emails or [""]]})

	for doctype, field in _HISTORY:
		delete_history(doctype, {field: ["in", emptied]})
	for doctype, type_field, name_field in _MENTIONS:
		_drop_mentions(doctype, {type_field: ["in", emptied]}, {type_field: None, name_field: None})


def _drop_mentions(doctype, filters, values):
	"""Set *values* on the rows that match *filters*; once set, a row no longer matches."""
	if not frappe.db.get_value("DocType", doctype, "is_virtual"):
		frappe.db.set_value(doctype, filters, values, update_modified=False)
		return
	while names := frappe.get_all(doctype, filters=filters, pluck="name", limit=500):
		for name in names:
			frappe.get_doc(doctype, name).db_set(values, update_modified=False)


def _delete_communications(emptied):
	"""Delete each Communication that is only about records of the emptied doctypes.

	One that an email account or a kept record still holds (its reference or a timeline link) is mail of
	that account or record: it stays, and loses only its reference and links to the emptied records.
	"""
	linked = frappe.get_all(
		"Communication Link",
		filters={"parenttype": "Communication", "link_doctype": ["in", emptied]},
		pluck="parent",
	)
	referring = frappe.get_all("Communication", filters={"reference_doctype": ["in", emptied]}, pluck="name")
	only_about_emptied = []
	for name in set(linked) | set(referring):
		reference_doctype, email_account = frappe.db.get_value(
			"Communication", name, ["reference_doctype", "email_account"]
		)
		kept_link = frappe.db.exists(
			"Communication Link",
			{"parenttype": "Communication", "parent": name, "link_doctype": ["not in", emptied]},
		)
		if not (email_account or kept_link or (reference_doctype and reference_doctype not in emptied)):
			only_about_emptied.append(name)
			continue
		if reference_doctype in emptied:
			frappe.db.set_value(
				"Communication",
				name,
				{"reference_doctype": None, "reference_name": None},
				update_modified=False,
			)
		frappe.db.delete(
			"Communication Link",
			{"parenttype": "Communication", "parent": name, "link_doctype": ["in", emptied]},
		)
	_delete_docs("Communication", {"name": ["in", only_about_emptied or [""]]})


# ---------------------------------------------------------------------------
# People
# ---------------------------------------------------------------------------

# Each tuple: (first, last, gender, is_member, membership_date, is_baptized,
#               baptism_date, birthday, phone, email, positions, allergies)
#
# The people are from the Bible, each with a place, nickname or title from the Bible as a last name.
# Birthdays and position dates are computed dynamically so that reports like
# "Birthdays This Week" always have data regardless of when sample data is
# created.  The helper ``_this_week_in(offset, year)`` places the
# birthday on a day of this week, in the given birth year.  Ruth, Naomi and
# Lydia joined and were baptized recently, so the New Members and Baptisms by
# Year charts show more than one point.


def _build_people():
	"""Return the _PEOPLE list with dynamic dates."""
	return [
		(
			"Aquila",
			"Pontus",
			"Male",
			1,
			"1990-03-12",
			1,
			"1988-07-04",
			"1962-11-08",
			"+1 202-555-0101",
			"aquila.pontus@example.com",
			[{"position": "Pastor", "start_date": "1995-01-01"}],
			None,
		),
		(
			"Priscilla",
			"Pontus",
			"Female",
			1,
			"1991-01-20",
			1,
			"1989-04-10",
			_this_week_in(0, 1964),  # birthday today
			"+1 202-555-0102",
			"priscilla.pontus@example.com",
			[],
			None,
		),
		(
			"Abraham",
			"Hebron",
			"Male",
			1,
			"1998-09-05",
			1,
			"1997-12-25",
			"1970-07-14",
			"+1 202-555-0201",
			"abraham.hebron@example.com",
			[
				{"position": "Elder", "start_date": "2005-01-01"},
				{"position": "Treasurer", "start_date": _near_date(-30)},
			],
			None,
		),
		(
			"Sarah",
			"Hebron",
			"Female",
			1,
			"1999-02-14",
			1,
			"1998-04-12",
			"1972-09-30",
			"+1 202-555-0202",
			"sarah.hebron@example.com",
			[],
			"Tree nuts",
		),
		(
			"Boaz",
			"Bethlehem",
			"Male",
			1,
			"2005-05-20",
			1,
			"2004-09-15",
			_this_week_in(2, 1980),  # birthday this week
			"+1 202-555-0301",
			"boaz.bethlehem@example.com",
			[
				# Ends this month, so "Person Positions Ending This Month" always has a row.
				{"position": "Deacon", "start_date": "2010-01-01", "end_date": str(get_last_day(getdate()))},
			],
			None,
		),
		(
			"Ruth",
			"Bethlehem",
			"Female",
			1,
			_near_date(-250),
			1,
			_near_date(-500),
			"1982-12-03",
			"+1 202-555-0302",
			"ruth.bethlehem@example.com",
			[],
			None,
		),
		(
			"Naomi",
			"Bethlehem",
			"Female",
			1,
			_near_date(-75),  # after her transfer letter from the Church at Jerusalem
			1,
			_near_date(-1100),
			"1956-05-11",
			"+1 202-555-0401",
			"naomi.bethlehem@example.com",
			[{"position": "Secretary", "start_date": _near_date(-60)}],
			None,
		),
		(
			"Thomas",
			"Didymus",
			"Male",
			1,
			"2010-11-01",
			1,
			"2010-04-17",
			"1988-08-19",
			"+1 202-555-0501",
			"thomas.didymus@example.com",
			[],
			None,
		),
		(
			"Lydia",
			"Thyatira",
			"Female",
			1,
			_near_date(-20),  # a new member, so the New Members chart and card have one
			1,
			_near_date(-60),
			"1992-02-28",
			"+1 202-555-0601",
			"lydia.thyatira@example.com",
			[],
			"Shellfish",
		),
		(
			"Barnabas",
			"Cyprus",
			"Male",
			1,
			"2002-03-10",
			1,
			"2001-07-20",
			"1978-10-05",
			"+1 202-555-0701",
			"barnabas.cyprus@example.com",
			[],
			None,
		),
		(
			"Phoebe",
			"Cenchreae",
			"Female",
			1,
			"2008-08-18",
			1,
			"2007-12-25",
			_this_week_in(3, 1984),  # birthday this week
			"+1 202-555-0801",
			"phoebe.cenchreae@example.com",
			[],
			None,
		),
		(
			"Onesimus",
			"Colossae",
			"Male",
			0,
			None,
			0,
			None,
			"1995-06-30",
			"+1 202-555-0901",
			"onesimus.colossae@example.com",
			[],
			None,
		),
		(
			"Obed",
			"Bethlehem",
			"Male",
			0,
			None,
			0,
			None,
			"2019-06-12",
			None,
			None,
			[],
			"Peanuts",
		),
		(
			# Believed and was baptized, then offered money for the gift of God (Acts 8:13 to 24).
			"Simon",
			"Magus",
			"Male",
			1,
			_near_date(-400),
			1,
			_near_date(-420),
			"1979-04-02",
			"+1 202-555-1101",
			"simon.magus@example.com",
			[],
			None,
		),
		(
			# Links to demo@demo.com, so the demo login lands in a working portal.
			"Demo",
			"User",
			"Unverified",
			1,
			"2000-01-01",
			1,
			"1999-12-25",
			"1985-01-15",
			"+1 202-555-0999",
			"demo@demo.com",
			[],
			None,
		),
	]


# Headshots in public/media/sample_people, by person. The rest have no photo. Each is cropped from a
# painting or print in the public domain that shows the person, never an icon, a halo or an altarpiece:
# Aquila and Priscilla: Harold Copping, Priscilla. Abraham: Guercino, Abraham Casting Out Hagar.
# Sarah: Guillaume Rouille, Promptuarii Iconum Insigniorum. Boaz: Barent Fabritius, Ruth and Boaz.
# Ruth: Francesco Hayez, Ruth. Naomi: Jan Victors, Ruth Swearing Her Allegiance to Naomi.
# Obed: Simeon Solomon, Naomi and the Child Obed. Thomas: Nicolaes Maes, Apostle Thomas.
# Lydia: Harold Copping, Lydia of Thyatira. Barnabas: Nicolaes Berchem, Paul and Barnabas at Lystra.
# Simon: Avanzino Nucci, Peter's Dispute with Simon Magus.
_PHOTOS = {
	"Aquila Pontus": "aquila",
	"Priscilla Pontus": "priscilla",
	"Abraham Hebron": "abraham",
	"Sarah Hebron": "sarah",
	"Boaz Bethlehem": "boaz",
	"Ruth Bethlehem": "ruth",
	"Naomi Bethlehem": "naomi",
	"Obed Bethlehem": "obed",
	"Thomas Didymus": "thomas",
	"Lydia Thyatira": "lydia",
	"Barnabas Cyprus": "barnabas",
	"Simon Magus": "simon",
}


def _get_photo_url(name):
	"""The headshot *name*, or None."""
	return f"/assets/churchit/media/sample_people/{name}.webp" if name else None


# ---------------------------------------------------------------------------
# Positions
# ---------------------------------------------------------------------------

_POSITIONS = [
	"Pastor",
	"Elder",
	"Deacon",
	"Secretary",
	"Treasurer",
]


def _create_positions():
	"""Create sample Position Type records used in people data."""
	refs = {}
	for pos in _POSITIONS:
		name = _insert_if_missing(
			"Cit Position Type",
			{"position": pos},
			position=pos,
		)
		refs[pos] = name
	return refs


def _create_people(position_refs):
	"""Create sample people and return a dict mapping 'First Last' → name."""
	refs = {}
	for (
		first,
		last,
		gender,
		is_member,
		mem_date,
		is_baptized,
		bap_date,
		birthday,
		phone,
		email,
		positions,
		allergies,
	) in _build_people():
		key = f"{first} {last}"
		existing = frappe.db.get_value(
			"Cit Person",
			{"first_name": first, "last_name": last},
			"name",
		)
		if existing:
			refs[key] = existing
			continue

		# Resolve position display names to hash names
		resolved_positions = (
			[{**p, "position": position_refs[p["position"]]} for p in positions] if positions else positions
		)

		# Build the life_events child table from the legacy tuple shape.
		life_events = []
		if birthday:
			life_events.append({"event_type": "Birth", "date": birthday})
		if is_baptized and bap_date:
			life_events.append({"event_type": "Baptism", "date": bap_date})
		if is_member and mem_date:
			life_events.append({"event_type": "Membership", "date": mem_date})

		doc = frappe.get_doc(
			{
				"doctype": "Cit Person",
				"first_name": first,
				"last_name": last,
				"gender": gender,
				"photo": _get_photo_url(_PHOTOS.get(key)),
				"membership": MEMBER if is_member else REGULAR_ATTENDER,
				"alergies": allergies,
				"positions": resolved_positions,
				"life_events": life_events,
				"phones": [{"phone_number": phone, "phone_type": "Mobile", "is_primary": 1}] if phone else [],
				"emails": [{"email_address": email, "email_type": "Home", "is_primary": 1}] if email else [],
				"addresses": _get_home_address_rows(key),
			}
		)
		doc.insert(ignore_permissions=True)
		refs[key] = doc.name
	return refs


def _open_discipline_case(people):
	"""Simon offered money for the gift of God and did not repent (Acts 8:18 to 24), so the church removed him.

	Saving the case as Removed from Membership makes him an inactive Contact.
	"""
	simon = people["Simon Magus"]
	if frappe.db.exists("Cit Discipline Case", {"person": simon}):
		return
	frappe.get_doc(
		{
			"doctype": "Cit Discipline Case",
			"person": simon,
			"start_date": _near_date(-40),
			"end_date": _near_date(-5),
			"status": REMOVED_FROM_MEMBERSHIP,
			"summary": "Offered money for the power to give the Holy Spirit, and did not repent (Acts 8:18 to 24).",
			"steps": [
				{
					"step_date": _near_date(-40),
					"stage": "Private Conversation",
					"present": "Aquila Pontus",
					"notes": "<p>Aquila told Simon alone that the gift of God cannot be bought with money, and "
					"asked him to repent (Acts 8:20 to 22).</p>",
				},
				{
					"step_date": _near_date(-25),
					"stage": "With Witnesses",
					"present": "Aquila Pontus, Abraham Hebron, Boaz Bethlehem",
					"notes": "<p>Simon did not repent. He asked us to pray for him instead (Acts 8:24).</p>",
				},
				{
					"step_date": _near_date(-5),
					"stage": "Before the Church",
					"present": "The church council",
					"notes": "<p>The leaders told the church, and the church removed him from membership "
					"(Matthew 18:17). We keep praying for him and will welcome him back when he repents.</p>",
				},
			],
		}
	).insert(ignore_permissions=True)


# ---------------------------------------------------------------------------
# Church Manager user
# ---------------------------------------------------------------------------

_CHURCH_MANAGER_EMAIL = "sarah.hebron@example.com"
_CHURCH_MEMBER_EMAIL = "aquila.pontus@example.com"
_DEMO_EMAIL = "demo@demo.com"
# Matthew 10:8b, the verse behind the project's "freely give" licence, is what
# the README and the shields.io badge advertise as the demo login password.
_DEMO_PASSWORD = "Matthew10:8b"

# Demo logins: (email, person, role profile). Each password is set on every run,
# so the credentials are self-evident when demonstrating the app and survive
# whatever else touched the account. Sarah manages everything; the next four
# each hold one staff role profile, so each desk role can be tried as its own
# login. Aquila is a member and the pastor: his Pastor position adds the Church
# Discipline profile, so he opens Discipline Cases in the desk and keeps the
# member portal. Demo User, the login that the README advertises, is the plain
# member who lands in the portal.
_SAMPLE_USERS = (
	(_CHURCH_MANAGER_EMAIL, "Sarah Hebron", "Church Manager"),
	("priscilla.pontus@example.com", "Priscilla Pontus", "Church Office"),
	("abraham.hebron@example.com", "Abraham Hebron", "Church Treasurer"),
	("boaz.bethlehem@example.com", "Boaz Bethlehem", "Church Care Team"),
	("ruth.bethlehem@example.com", "Ruth Bethlehem", "Church Check-In Volunteer"),
	(_CHURCH_MEMBER_EMAIL, "Aquila Pontus", "Church User"),
	(_DEMO_EMAIL, "Demo User", "Church User"),
)


@frappe.whitelist(allow_guest=True, methods=["GET"])
def get_demo_login() -> dict:
	"""The demo login that the sample data made, for the login page to fill in. Reads only.

	Empty unless the demo@demo.com login exists and is enabled, so a site shows it only while its
	sample data is loaded: deleting the sample data deletes the login. The password is the one the
	README and churchit.app publish, and each sample data run sets it again.
	"""
	if not frappe.db.get_value("User", _DEMO_EMAIL, "enabled"):
		return {}
	return {"email": _DEMO_EMAIL, "password": _DEMO_PASSWORD}


def _create_sample_users(people):
	"""Create the demo login accounts and link each to its Person."""
	for email, person, role_profile in _SAMPLE_USERS:
		if not frappe.db.exists("User", email):
			first_name, _, last_name = person.partition(" ")
			user = frappe.get_doc(
				{
					"doctype": "User",
					"email": email,
					"first_name": first_name,
					"last_name": last_name,
					"send_welcome_email": 0,
					"enabled": 1,
					"role_profiles": [{"role_profile": role_profile}],
				}
			)
			user.insert(ignore_permissions=True)
			# An example.com address takes no mail, so Frappe emails the demo logins no assignment or mention.
			frappe.db.set_value("Notification Settings", email, "enable_email_notifications", 0)

		# Asserted on every run, not just when the User is new: the accounts outlive
		# a delete/recreate of the sample people, which would otherwise leave the
		# login with no Person and no portal data behind it, and the password must
		# always match the README. The demo login uses Matthew 10:8b, every other
		# login uses its own email address, so the credentials are self-evident.
		frappe.utils.password.update_password(email, _DEMO_PASSWORD if email == _DEMO_EMAIL else email)
		person_name = people.get(person)
		if person_name:
			frappe.db.set_value("Cit Person", person_name, "user", email)
	# The links skip the Person save, so the logins of the pastor, the elder and the deacon get their
	# Church Discipline profile here.
	sync_all_role_profiles()


def _delete_sample_users():
	"""Remove the demo login accounts, with the contact, settings and defaults Frappe made for each."""
	emails = [*(email for email, _person, _role_profile in _SAMPLE_USERS), *_EARLIER_LOGINS]
	# Deleting a User keeps its Notification Settings in Deleted Document and only unlinks its Contact.
	_delete_docs("Notification Settings", {"name": ["in", emails]})
	# Likewise each login's own dock layer, which hides the modules its roles cannot open.
	_delete_docs("Dock", {"user": ["in", emails]})
	# Frappe logs each User Permission change; deleting them here also removes those Permission Log rows.
	_delete_docs("User Permission", {"user": ["in", emails]})
	# Only the Contact Frappe made with the login: an older Contact with that address is not ours.
	for email, created in frappe.get_all(
		"User", {"name": ["in", emails]}, ["name", "creation"], as_list=True
	):
		_delete_docs("Contact", {"user": email, "creation": [">=", created]})
	_delete_docs("User", {"name": ["in", emails]})
	for email in emails:
		frappe.defaults.clear_default(parent=email)


# ---------------------------------------------------------------------------
# Families
# ---------------------------------------------------------------------------

_FAMILIES = [
	("Pontus - Aquila", ["Aquila Pontus", "Priscilla Pontus"]),
	("Hebron - Abraham", ["Abraham Hebron", "Sarah Hebron"]),
	("Bethlehem - Boaz", ["Boaz Bethlehem", "Ruth Bethlehem", "Obed Bethlehem"]),
]

# The primary contact is always the first member listed
_PRIMARY_CONTACTS = {
	"Pontus - Aquila": "Aquila Pontus",
	"Hebron - Abraham": "Abraham Hebron",
	"Bethlehem - Boaz": "Boaz Bethlehem",
}

_SPOUSES = [
	("Aquila Pontus", "Priscilla Pontus", "1986-06-14"),
	("Abraham Hebron", "Sarah Hebron", _this_week_in(4, 1996)),
	# Today's date, so an anniversary always shows up this week and this month.
	("Boaz Bethlehem", "Ruth Bethlehem", _this_week_in(0, 2004)),
]


def _create_families():
	"""Create sample families and return dict mapping family_name → name."""
	refs = {}
	for family_name, _members in _FAMILIES:
		existing = frappe.db.get_value("Cit Family", {"family_name": family_name}, "name")
		if existing:
			refs[family_name] = existing
			continue

		doc = frappe.get_doc(
			{
				"doctype": "Cit Family",
				"family_name": family_name,
				"addresses": _get_home_address_rows(family_name),
			}
		)
		doc.insert(ignore_permissions=True)
		refs[family_name] = doc.name
	return refs


# Home addresses in Zion, Illinois, whose streets have Bible names, keyed by family name or by a person
# without a family. The missionaries live abroad, and Simon has left, so they have none.
_HOME_ADDRESSES = {
	"Pontus - Aquila": {"address_line1": "2418 Emmaus Avenue"},
	"Hebron - Abraham": {"address_line1": "2807 Hebron Avenue"},
	"Bethlehem - Boaz": {"address_line1": "1904 Shiloh Boulevard"},
	"Naomi Bethlehem": {"address_line1": "2106 Galilee Avenue", "address_line2": "Apt 4B"},
	"Lydia Thyatira": {"address_line1": "2715 Carmel Boulevard"},
	"Onesimus Colossae": {"address_line1": "3010 Elisha Avenue"},
}


def _get_home_address_rows(key):
	"""The addresses table for the family or person *key*, inserting its Address."""
	fields = _HOME_ADDRESSES.get(key)
	if not fields:
		return []
	address = _insert_if_missing(
		"Address",
		{"address_title": key},
		address_title=key,
		address_type="Personal",
		city="Zion",
		state="IL",
		pincode="60099",
		country="United States",
		**fields,
	)
	return [{"address": address, "address_type": "Home", "is_primary": 1, "is_mailing_address": 1}]


def _assign_families(people, families):
	"""Link people to their families."""
	for family_name, members in _FAMILIES:
		family_doc_name = families.get(family_name)
		if not family_doc_name:
			continue
		for person_key in members:
			person_name = people.get(person_key)
			if not person_name:
				continue
			person = frappe.get_doc("Cit Person", person_name)
			if person.family == family_doc_name:
				continue
			person.family = family_doc_name
			person.save(ignore_permissions=True)


def _set_primary_contacts(people, families):
	"""Set each family's primary contact after the spouse links, so the Family makes both spouses Adults."""
	for family_name, _members in _FAMILIES:
		family_doc_name = families.get(family_name)
		if not family_doc_name:
			continue
		family = frappe.get_doc("Cit Family", family_doc_name)
		if not family.primary_contact:
			family.primary_contact = people.get(_PRIMARY_CONTACTS[family_name])
			family.save(ignore_permissions=True)


def _assign_spouses(people):
	"""Set spouse links and marriage info for married couples."""
	for husband_key, wife_key, anniversary in _SPOUSES:
		husband_name = people.get(husband_key)
		wife_name = people.get(wife_key)
		if not husband_name or not wife_name:
			continue
		husband = frappe.get_doc("Cit Person", husband_name)
		if husband.spouse:
			continue
		husband.marital_status = MARRIED
		husband.spouse = wife_name
		husband.anniversary = anniversary
		frappe.flags.in_import = True
		husband.save(ignore_permissions=True)
		frappe.flags.in_import = False


# ---------------------------------------------------------------------------
# Person Letters
# ---------------------------------------------------------------------------


def _create_person_letters(people):
	"""Add a sample letter to a Person record (shared with church, not yet shared)."""
	person_name = people.get("Naomi Bethlehem")
	if not person_name:
		return
	person = frappe.get_doc("Cit Person", person_name)
	letter_date = _near_date(-5)
	if any(row.date and str(row.date) == letter_date for row in (person.letters or [])):
		return
	person.append(
		"letters",
		{
			"date": letter_date,
			"share_with_church": 1,
			"content": (
				"<p>Dear pastor and church family,</p>"
				"<p>Thank you so much for the meals and visits during my recent "
				"recovery. I came home feeling empty, and your kindness reminded me "
				"that the Lord has not stopped showing His kindness to the living "
				"(Ruth 2:20). I am feeling stronger each day and look forward to "
				"being back in worship with you soon.</p>"
				"<p>With gratitude,<br>Naomi</p>"
			),
		},
	)
	frappe.flags.in_import = True
	person.save(ignore_permissions=True)
	frappe.flags.in_import = False


def _create_relationships(people):
	"""Obed is Boaz's son, so the Family makes him a Child, and his grandmother Naomi lives on her own
	(Ruth 4:16 to 17)."""
	obed = frappe.get_doc("Cit Person", people["Obed Bethlehem"])
	family = frappe.get_doc("Cit Family", obed.family)
	row = next(row for row in family.members if row.member == obed.name)
	if not row.relationship_to_primary_contact:
		row.relationship_to_primary_contact = "Son"
		family.save(ignore_permissions=True)

	if not obed.relationships:
		obed.append("relationships", {"relation_type": "Grandmother", "person": people["Naomi Bethlehem"]})
		obed.save(ignore_permissions=True)


def _create_pickup_restriction(people):
	"""Someone outside the household who may not collect Obed from children's church (Matthew 2:16)."""
	_insert_if_missing(
		"Cit Pickup Restriction",
		{"child": people["Obed Bethlehem"]},
		child=people["Obed Bethlehem"],
		restricted_name="Herod",
		description="May not collect Obed. Call Ruth or Boaz at once if he asks for him.",
		reason="A family court order. The office keeps a copy.",
		valid_until=_near_date(180),
	)


def _create_person_skills(people):
	"""Skills and spiritual gifts on a few people, so a church can find who can help."""
	for skill_name, description in _SKILLS:
		_insert_if_missing(
			"Cit Skill", {"skill_name": skill_name}, skill_name=skill_name, description=description
		)
	for person, skills in (
		("Aquila Pontus", ["Teaching", "Tentmaking"]),
		("Lydia Thyatira", ["Harp", "Hospitality"]),
		("Boaz Bethlehem", ["Giving", "Serving"]),
		("Sarah Hebron", ["Hospitality", "Administration"]),
	):
		doc = frappe.get_doc("Cit Person", people[person])
		if doc.skills:
			continue
		doc.set("skills", [{"skill": skill} for skill in skills if frappe.db.exists("Cit Skill", skill)])
		doc.save(ignore_permissions=True)


# ---------------------------------------------------------------------------
# Missionary Agencies
# ---------------------------------------------------------------------------

_AGENCIES = [
	{
		"agency_name": "Macedonian Call Missions",
		"phones": [{"phone_number": "+1 202-555-8001", "phone_type": "Work", "is_primary": 1}],
		"emails": [
			{"email_address": "info@macedoniancall.example.com", "email_type": "Work", "is_primary": 1}
		],
		"website": "https://www.macedoniancall.example.com",
		"notes": "A missions agency that answers the call to come over and help (Acts 16:9), around the Mediterranean.",
	},
	{
		"agency_name": "Harvest Field Mission Board",
		"phones": [{"phone_number": "+1 202-555-8002", "phone_type": "Work", "is_primary": 1}],
		"emails": [
			{"email_address": "contact@harvestfield.example.com", "email_type": "Work", "is_primary": 1}
		],
		"website": "https://www.harvestfield.example.com",
		"notes": "An interdenominational mission board that sends workers into the harvest field of Asia (Matthew 9:38).",
	},
]


def _create_missionary_agencies():
	"""Create sample missionary agencies and return dict mapping name → name."""
	refs = {}
	for agency in _AGENCIES:
		name = _insert_if_missing("Cit Missionary Agency", {"agency_name": agency["agency_name"]}, **agency)
		refs[agency["agency_name"]] = name
	return refs


# ---------------------------------------------------------------------------
# Missionaries
# ---------------------------------------------------------------------------


def _create_missionaries(people, agencies):
	"""Create sample missionaries."""
	monthly = _resolve_link("Cit Missionary Support Frequency", "frequency", "Monthly")
	missionaries = [
		{
			"title": "Barnabas & Paul",
			"photo": _get_photo_url("barnabas_and_paul"),
			"person": people["Barnabas Cyprus"],
			"agency": agencies["Macedonian Call Missions"],
			"country": "Cyprus",
			"geolocation": _point_geojson(34.7754, 32.4245),
			"mission_statement": "Preaching the word of God across Cyprus, from Salamis to Paphos (Acts 13:4 to 12).",
			"publish": 1,
			"sensitive": 0,
			"support_amount": 200,
			"support_frequency": monthly,
			"support_start_date": "2010-01-01",
			"emails": [
				{"email_address": "barnabas.cyprus@example.com", "email_type": "Home", "is_primary": 1}
			],
			"letters": [
				{
					"date": _near_date(-21),
					"share_with_church": 1,
					"shared_date": _near_date(-14),
					"content": (
						"<p>Dear brothers and sisters,</p>"
						"<p>Greetings from Paphos! It is hard to believe another month has "
						"passed. The Lord has been faithful in opening a door of faith in the "
						"towns we visited (Acts 14:27). We held our first Sunday gatherings in "
						"two new towns, and even the proconsul has asked to hear the word of "
						"God (Acts 13:7).</p>"
						"<p>Please continue to pray for the new believers as they learn to "
						"follow Jesus, and for us as we sail on to Perga.</p>"
						"<p>Grateful for your partnership,<br>Barnabas and Paul</p>"
					),
				},
			],
		},
		{
			"title": "Phoebe Cenchreae",
			"person": people["Phoebe Cenchreae"],
			"agency": agencies["Macedonian Call Missions"],
			"country": "Greece",
			"geolocation": _point_geojson(37.8846, 22.9928),
			"mission_statement": "Serving the church at Cenchreae near Corinth, a helper of many (Romans 16:1 to 2).",
			"publish": 1,
			"sensitive": 0,
			"support_amount": 150,
			"support_frequency": monthly,
			"support_start_date": "2012-06-01",
			"emails": [
				{"email_address": "phoebe.cenchreae@example.com", "email_type": "Home", "is_primary": 1}
			],
		},
		{
			"title": "Thomas Didymus",
			"photo": _get_photo_url("thomas"),
			"person": people["Thomas Didymus"],
			"agency": agencies["Harvest Field Mission Board"],
			"country": "India",
			"geolocation": _point_geojson(10.1632, 76.6413),
			"mission_statement": "Teaching new believers in South India to say of Jesus, My Lord and my God (John 20:28).",
			"publish": 1,
			"sensitive": 1,
			"support_amount": 100,
			"support_frequency": monthly,
			"support_start_date": "2018-09-01",
			"emails": [
				{"email_address": "thomas.didymus@example.com", "email_type": "Home", "is_primary": 1}
			],
		},
	]
	for m in missionaries:
		name = _insert_if_missing("Cit Missionary", {"title": m["title"]}, **m)
		_backdate("Cit Missionary", name, m["support_start_date"])


# ---------------------------------------------------------------------------
# Funds
# ---------------------------------------------------------------------------

_FUNDS = [
	("General", "The primary operating fund for day-to-day church expenses (1 Corinthians 14:40)."),
	("Missions", "Supporting the missionaries we send out, as Antioch sent Barnabas and Saul (Acts 13:3)."),
	("Building", "Savings for building maintenance, repairs and future expansion (Nehemiah 2:18)."),
	("Benevolence", "Help for church members and neighbors in need, as each one has need (Acts 2:45)."),
]


def _create_funds():
	"""Create sample funds and return dict mapping fund name → doc name."""
	refs = {}
	for fund_name, description in _FUNDS:
		existing = frappe.db.get_value("Cit Fund", {"fund": fund_name}, "name")
		if existing:
			refs[fund_name] = existing
			continue
		doc = frappe.get_doc(
			{
				"doctype": "Cit Fund",
				"fund": fund_name,
				"description": description,
				"allow_giving": 1,
			}
		)
		doc.insert(ignore_permissions=True)
		refs[fund_name] = doc.name
	return refs


def _set_sample_fund_goal(funds):
	"""Give one fund with a positive balance a fundraising goal, sized so the
	current balance is about 40% of the goal, a realistic in-progress example for the
	Fund Goals dashboard and report. Run after balances are populated."""
	for fund_name in ("Building", "Missions", "General", "Benevolence"):
		name = funds.get(fund_name)
		if not name:
			continue
		fund = frappe.get_doc("Cit Fund", name)
		if (fund.balance or 0) > 0:
			# goal = balance / 0.4 so progress lands near 40%, rounded to $100.
			fund.goal_amount = round((fund.balance / 0.4) / 100) * 100
			fund.save(ignore_permissions=True)
			return


# ---------------------------------------------------------------------------
# Expense Types (tree structure)
# ---------------------------------------------------------------------------


def _create_expense_types(funds):
	"""Create expense types with fund assignments.

	Returns dict mapping type name → record name.
	"""
	roots = [
		("Utilities", funds["General"], True),
		("Maintenance", funds["General"], False),
		("Office Supplies", funds["General"], False),
		("Missions Support", funds["Missions"], False),
		("Benevolence", funds["Benevolence"], False),
		("Salaries and Wages", funds["General"], False),
		("Payroll Taxes", funds["General"], False),
	]
	children = [
		("Electric", funds["General"], "Utilities"),
		("Water", funds["General"], "Utilities"),
	]

	refs = {}
	for type_name, fund, is_group in roots:
		name = _insert_if_missing(
			"Cit Expense Type",
			{"type": type_name},
			type=type_name,
			fund=fund,
			is_group=1 if is_group else 0,
		)
		refs[type_name] = name

	for type_name, fund, parent in children:
		name = _insert_if_missing(
			"Cit Expense Type",
			{"type": type_name},
			type=type_name,
			fund=fund,
			is_group=0,
			parent_expense_type=refs.get(parent),
		)
		refs[type_name] = name

	return refs


# ---------------------------------------------------------------------------
# Collections (submittable, saved as Draft)
# ---------------------------------------------------------------------------


def _create_collections(people, funds):
	"""Create sample collections with donations (saved as Draft)."""
	check = _resolve_link("Cit Payment Type", "type", "Check")
	cash = _resolve_link("Cit Payment Type", "type", "Cash")
	collections = [
		# Pays for the year's General fund expenses and payroll, so nothing takes the fund below zero.
		# Dated last week: a collection from an older week queues a recount that outlives a delete.
		{
			"date": _near_datetime(-7, "11:30:00"),
			"notes": "Stewardship Sunday offering for the year's operating costs.",
			"expected_total": 12000,
			"submit": True,
			"donations": [
				{
					"amount": 6000,
					"payment_type": check,
					"fund": funds["General"],
					"person": people["Abraham Hebron"],
					"check_number": "1995",
				},
				{
					"amount": 2000,
					"payment_type": check,
					"fund": funds["General"],
					"person": people["Aquila Pontus"],
					"check_number": "995",
				},
				{
					"amount": 4000,
					"payment_type": check,
					"fund": funds["General"],
					"person": people["Boaz Bethlehem"],
					"check_number": "3995",
				},
			],
		},
		{
			"date": _near_datetime(-7, "10:30:00"),
			"notes": "Regular Sunday morning offering.",
			"expected_total": 1200,
			"submit": True,
			"donations": [
				{
					"amount": 100,
					"payment_type": check,
					"fund": funds["General"],
					"person": people["Aquila Pontus"],
					"check_number": "1001",
				},
				{
					"amount": 500,
					"payment_type": check,
					"fund": funds["Missions"],
					"person": people["Aquila Pontus"],
					"check_number": "1001",
				},
				{
					"amount": 375,
					"payment_type": check,
					"fund": funds["General"],
					"person": people["Abraham Hebron"],
					"check_number": "2001",
				},
				{
					"amount": 125,
					"payment_type": check,
					"fund": funds["Building"],
					"person": people["Abraham Hebron"],
					"check_number": "2001",
				},
				{
					"amount": 70,
					"payment_type": cash,
					"fund": funds["Benevolence"],
					"person": None,
					"check_number": None,
				},
				{
					"amount": 30,
					"payment_type": check,
					"fund": funds["General"],
					"person": people["Naomi Bethlehem"],
					"check_number": "3001",
				},
			],
		},
		{
			"date": _near_datetime(0, "10:30:00"),
			"notes": "Sunday offering, missions emphasis week.",
			"expected_total": 365,
			"submit": False,
			"donations": [
				{
					"amount": 150,
					"payment_type": check,
					"fund": funds["General"],
					"person": people["Aquila Pontus"],
					"check_number": "1002",
				},
				{
					"amount": 100,
					"payment_type": check,
					"fund": funds["Missions"],
					"person": people["Boaz Bethlehem"],
					"check_number": "4001",
				},
				{
					"amount": 40,
					"payment_type": cash,
					"fund": funds["General"],
					"person": None,
					"check_number": None,
				},
				{
					"amount": 50,
					"payment_type": check,
					"fund": funds["Benevolence"],
					"person": people["Lydia Thyatira"],
					"check_number": "5001",
				},
				{
					"amount": 25,
					"payment_type": cash,
					"fund": funds["Missions"],
					"person": people["Thomas Didymus"],
					"check_number": None,
				},
			],
		},
	]

	for coll in collections:
		existing = frappe.db.exists("Cit Collection", {"date": coll["date"]})
		if existing:
			continue
		doc = frappe.get_doc(
			{
				"doctype": "Cit Collection",
				"date": coll["date"],
				"notes": coll["notes"],
				"expected_total": coll["expected_total"],
				"donations": coll["donations"],
			}
		)
		doc.insert(ignore_permissions=True)
		if coll.get("submit"):
			doc.submit()


def _create_demo_giving_history(people, funds):
	"""Submitted 2025 Collections giving Demo User a year of $25 gifts, so the demo login has a Giving Statement.

	Four dates across 2025 keep each quarter represented without flooding the sample collection list.
	"""
	demo = people.get("Demo User")
	if not demo:
		return
	check = _resolve_link("Cit Payment Type", "type", "Check")
	for month, day in ((3, 9), (6, 8), (9, 14), (12, 14)):
		date = f"2025-{month:02d}-{day:02d} 10:30:00"
		if frappe.db.exists("Cit Collection", {"date": date}):
			continue
		doc = frappe.get_doc(
			{
				"doctype": "Cit Collection",
				"date": date,
				"notes": "Sunday offering.",
				"expected_total": 25,
				"donations": [
					{
						"amount": 25,
						"payment_type": check,
						"fund": funds["General"],
						"person": demo,
						"check_number": f"7{month:02d}{day:02d}",
					}
				],
			}
		)
		doc.insert(ignore_permissions=True)
		doc.submit()


def _create_demo_giving_statement(people):
	"""A 2025 Giving Statement for Demo User. The statement rebuilds its own lines from the submitted collections."""
	demo = people.get("Demo User")
	if not demo:
		return
	if frappe.db.exists(
		"Cit Giving Statement", {"person": demo, "from_date": "2025-01-01", "to_date": "2025-12-31"}
	):
		return
	frappe.get_doc(
		{
			"doctype": "Cit Giving Statement",
			"person": demo,
			"from_date": "2025-01-01",
			"to_date": "2025-12-31",
		}
	).insert(ignore_permissions=True)


# ---------------------------------------------------------------------------
# Expenses (submittable, saved as Draft)
# ---------------------------------------------------------------------------


def _create_expenses(expense_types):
	"""Create sample expenses (saved as Draft)."""
	expenses = [
		{
			"title": "Monthly Electric Bill",
			"type": expense_types["Electric"],
			"amount": 245.50,
			"date": _near_datetime(-5),
			"notes": "Monthly electric bill.",
			"submit": True,
		},
		{
			"title": "Monthly Water Bill",
			"type": expense_types["Water"],
			"amount": 562.00,
			"date": _near_datetime(-232),
			"notes": "Monthly water bill.",
			"submit": True,
		},
		{
			"title": "Office Supplies",
			"type": expense_types["Office Supplies"],
			"amount": 389.99,
			"date": _near_datetime(-181),
			"notes": "Printer paper and toner cartridges.",
		},
		{
			"title": "Roof Repair - Sanctuary",
			"type": expense_types["Maintenance"],
			"amount": 1250.00,
			"date": _near_datetime(-92),
			"notes": "Roofing contractor repair on sanctuary roof after storm damage.",
			"submit": True,
		},
		{
			"title": "Missions Conference Registration",
			"type": expense_types["Missions Support"],
			"amount": 350.00,
			"date": _near_datetime(-320),
			"notes": "Registration and travel costs for pastor to attend annual missions conference.",
			"submit": True,
		},
	]
	for exp in expenses:
		existing = frappe.db.exists(
			"Cit Expense",
			{
				"type": exp["type"],
				"date": exp["date"],
			},
		)
		if existing:
			continue
		submit = exp.pop("submit", False)
		doc = frappe.get_doc({"doctype": "Cit Expense", **exp})
		doc.insert(ignore_permissions=True)
		if submit:
			doc.submit()


# ---------------------------------------------------------------------------
# Budget
# ---------------------------------------------------------------------------


def _create_budget(expense_types):
	"""Create a sample annual budget for the current calendar year."""
	year = getdate().year
	start_date = f"{year}-01-01"
	end_date = f"{year}-12-31"

	if frappe.db.exists("Cit Budget", {"start_date": start_date, "end_date": end_date}):
		return

	lines = [
		{"expense_type": expense_types["Electric"], "budgeted_amount": 3000},
		{"expense_type": expense_types["Water"], "budgeted_amount": 1200},
		{"expense_type": expense_types["Office Supplies"], "budgeted_amount": 600},
		{"expense_type": expense_types["Maintenance"], "budgeted_amount": 2400},
		{"expense_type": expense_types["Missions Support"], "budgeted_amount": 6000},
		{"expense_type": expense_types["Benevolence"], "budgeted_amount": 1800},
		{"expense_type": expense_types["Salaries and Wages"], "budgeted_amount": 36000},
		{"expense_type": expense_types["Payroll Taxes"], "budgeted_amount": 2500},
	]

	doc = frappe.get_doc(
		{
			"doctype": "Cit Budget",
			"start_date": start_date,
			"end_date": end_date,
			"lines": lines,
		}
	)
	doc.insert(ignore_permissions=True)


# ---------------------------------------------------------------------------
# Payroll
# ---------------------------------------------------------------------------

# (person, how often paid, days since their first day, regular pay as (item, kind, amount, owed to)). A
# withheld line without an Owed To is one that a payroll company already took.
_PAYROLL_WORKERS = (
	(
		"Aquila Pontus",
		MONTHLY,
		2000,
		(
			("Ministry Pay", PAY, 1500, None),
			("Income Tax", WITHHELD, 150, "Tax Office"),
			("Pension", CHURCH_SHARE, 75, "Pension Fund"),
		),
	),
	# Paid only since she moved here with her letter from the Church at Jerusalem.
	(
		"Naomi Bethlehem",
		TWICE_A_MONTH,
		70,
		(
			("Wages", PAY, 300, None),
			("Income Tax", WITHHELD, 30, "Tax Office"),
			("Pension", WITHHELD, 15, "Pension Fund"),
			("Insurance", WITHHELD, 10, None),
			("Payroll Tax", CHURCH_SHARE, 15, "Tax Office"),
			("Pension", CHURCH_SHARE, 15, "Pension Fund"),
		),
	),
	# Paid by the hour, so the lines are typed for each payday.
	("Thomas Didymus", TWICE_A_MONTH, 700, ()),
)
_HOURLY_WORKER = "Thomas Didymus"
_HOURLY_RATE = 15
# What the hourly worker worked for each submitted payday, oldest first.
_HOURS = (24, 28, 22, 30, 26)


def _create_payroll(expense_types):
	"""The church as an employer, its workers and their paydays. The Payroll box stays as the church has it."""
	church = get_root_church()
	# A church with an employer runs its own payroll, or already has the sample's.
	if frappe.db.exists("Cit Payroll Employer", {"church": church}):
		return
	country = frappe.db.get_single_value("System Settings", "country") or "United States"
	employer = frappe.get_doc(
		{
			"doctype": "Cit Payroll Employer",
			"legal_name": frappe.db.get_value("Cit Church", church, "church_name"),
			"church": church,
			"country": country,
			"calculation": RECORD_ONLY,
			"pay_expense_type": expense_types["Salaries and Wages"],
			"share_expense_type": expense_types["Payroll Taxes"],
		}
	).insert(ignore_permissions=True)
	workers = _create_payroll_workers(employer.name, country)
	_create_pay_runs(employer.name, workers[_HOURLY_WORKER])


def _create_payroll_workers(employer, country):
	"""Create the sample workers and return dict mapping person → worker name."""
	refs = {}
	for person, frequency, days, lines in _PAYROLL_WORKERS:
		start_date = _near_date(-days)
		doc = frappe.get_doc(
			{
				"doctype": "Cit Payroll Worker",
				"legal_name": person,
				"employer": employer,
				"country": country,
				"pay_frequency": frequency,
				"start_date": start_date,
				"regular_pay": [{**_as_pay_line(line), "from_date": start_date} for line in lines],
			}
		).insert(ignore_permissions=True)
		refs[person] = doc.name
	return refs


def _create_pay_runs(employer, hourly_worker):
	"""The paydays of the last two months, and a draft for the next one that waits for the hours."""
	*paydays, next_payday = _get_sample_paydays()
	for index, payday in enumerate(paydays):
		run = _create_pay_run(employer, payday)
		_type_pay_slip(run, hourly_worker, _get_hourly_lines(_HOURS[index]))
		run.submit()
		# The payments of the newest payday are still to do.
		if payday != paydays[-1]:
			_record_payments(run.name, add_days(payday, 3))
	_create_pay_run(employer, next_payday)


def _get_sample_paydays():
	"""The 15th and the last day of each month, off the weekend, from a month end about two months ago up to the
	first one after today."""
	paydays = [
		get_payday_in_month(day, add_months(getdate(), number))
		for number in range(-2, 2)
		for day in (MIDDLE, LAST_DAY)
	]
	to_come = next(payday for payday in paydays if payday > getdate())
	return paydays[1 : paydays.index(to_come) + 1]


def _create_pay_run(employer, payday):
	return frappe.get_doc({"doctype": "Cit Pay Run", "employer": employer, "payday": payday}).insert(
		ignore_permissions=True
	)


def _get_hourly_lines(hours):
	pay = hours * _HOURLY_RATE
	return (
		(f"Wages, {hours} hours", PAY, pay, None),
		("Income Tax", WITHHELD, pay / 10, "Tax Office"),
		("Payroll Tax", CHURCH_SHARE, pay / 20, "Tax Office"),
	)


def _type_pay_slip(run, worker, lines):
	"""Type *lines* on the pay slip of *worker* in the draft *run*."""
	slip = Roster(run).get_slip(frappe.get_doc("Cit Payroll Worker", worker))
	slip.set("lines", [{**_as_pay_line(line), "is_typed": 1} for line in lines])
	save_from_run(slip)


def _as_pay_line(line):
	return dict(zip(("item", "kind", "amount", "owed_to"), line, strict=True))


def _record_payments(pay_run, paid_on):
	# church-scope: the payments of the sample's own pay run
	for name in frappe.get_all("Cit Payroll Due Item", filters={"pay_run": pay_run}, pluck="name"):
		item = frappe.get_doc("Cit Payroll Due Item", name)
		item.done_on = paid_on
		item.flags.ignore_permissions = True
		item.submit()


# ---------------------------------------------------------------------------
# Pledges and forms
# ---------------------------------------------------------------------------

_PLEDGE_CAMPAIGN = "Rise Up and Build"
_FORM = "Membership Class Interest"


def _create_pledges(people, funds):
	"""A campaign for the Building fund that the sample giving already counts toward."""
	campaign = _insert_if_missing(
		"Cit Pledge Campaign",
		{"title": _PLEDGE_CAMPAIGN},
		title=_PLEDGE_CAMPAIGN,
		fund=funds["Building"],
		start_date=_near_date(-30),
		end_date=_near_date(150),
		goal_amount=25000,
	)
	for person, amount, frequency in (
		("Abraham Hebron", 1200, "Yearly"),
		("Aquila Pontus", 500, "One Time"),
		("Boaz Bethlehem", 50, "Monthly"),
		("Demo User", 25, "Weekly"),
	):
		_insert_if_missing(
			"Cit Pledge",
			{"campaign": campaign, "person": people[person]},
			campaign=campaign,
			person=people[person],
			amount=amount,
			frequency=frequency,
		)


def _create_demo_pledge_gifts(people, funds):
	"""Two recent gifts from Demo User to the Rise Up and Build campaign, so the demo login's Pledges page shows
	progress."""
	demo = people.get("Demo User")
	if not demo:
		return
	check = _resolve_link("Cit Payment Type", "type", "Check")
	for day_offset, check_number in ((-14, "1041"), (-7, "1042")):
		date = _near_datetime(day_offset, "10:45:00")
		if frappe.db.exists("Cit Collection", {"date": date}):
			continue
		doc = frappe.get_doc(
			{
				"doctype": "Cit Collection",
				"date": date,
				"notes": "Rise Up and Build gift.",
				"expected_total": 25,
				"donations": [
					{
						"amount": 25,
						"payment_type": check,
						"fund": funds["Building"],
						"person": demo,
						"check_number": check_number,
					}
				],
			}
		)
		doc.insert(ignore_permissions=True)
		doc.submit()


def _create_form(people):
	"""A form on the website, and Lydia's answers to it."""
	question_set = _insert_if_missing(
		"Cit Question Set",
		{"title": _FORM},
		title=_FORM,
		description="Tell us you would like to join the next membership class.",
		publish_as_form=1,
		questions=[
			{
				"label": "Which class suits you?",
				"fieldname": "class_time",
				"question_type": "Select",
				"options": "Sunday after the service\nWednesday evening",
				"is_required": 1,
			},
			{"label": "Do you need childcare?", "fieldname": "childcare", "question_type": "Check"},
			{"label": "Questions for the pastor", "fieldname": "questions", "question_type": "Small Text"},
		],
	)
	lydia = frappe.db.get_value(
		"Cit Person", people["Lydia Thyatira"], ["first_name", "last_name"], as_dict=True
	)
	_insert_if_missing(
		"Cit Form Response",
		{"question_set": question_set, "person": people["Lydia Thyatira"]},
		question_set=question_set,
		person=people["Lydia Thyatira"],
		email=get_primary_email("Cit Person", people["Lydia Thyatira"]),
		**lydia,
		answers=[
			{"question": "class_time", "answer": "Sunday after the service"},
			{"question": "childcare", "answer": "0"},
			{"question": "questions", "answer": "What does membership ask of me?"},
		],
	)


# ---------------------------------------------------------------------------
# Prayer Requests
# ---------------------------------------------------------------------------


def _create_prayer_requests(people):
	"""Create sample prayer requests."""
	_status = {
		s: _resolve_link("Cit Prayer Request Status", "status", s)
		for s in ("Being Prayed For", "Requested", "Answered")
	}
	_type = {
		t: _resolve_link("Cit Prayer Request Type", "type", t)
		for t in ("Health", "Salvation", "Praise", "Unspoken")
	}
	requests = [
		{
			"title": "Pastor Aquila's Recovery",
			"status": _status["Being Prayed For"],
			"type": _type["Health"],
			"requestor": people["Priscilla Pontus"],
			"recipient_type": "Cit Person",
			"recipient": people["Aquila Pontus"],
			"request": "Please pray for Pastor Aquila as he recovers from knee surgery. He is doing well but needs continued healing. Pray for minimal pain, quick mobility recovery, and wisdom for his medical team.",
			"urgent": 1,
		},
		{
			"title": "Onesimus' Salvation",
			"status": _status["Requested"],
			"type": _type["Salvation"],
			"requestor": people["Lydia Thyatira"],
			"recipient_type": "Cit Person",
			"recipient": people["Onesimus Colossae"],
			"request": "Please pray for Onesimus, a visitor who has been attending our services for the past month. Pray that he would come to know Jesus Christ as his Lord and Savior, and that the Lord would open his heart to the Gospel, as He opened mine (Acts 16:14).",
			"urgent": 1,
		},
		{
			"title": "Praise: Healthy Grandson",
			"status": _status["Answered"],
			"type": _type["Praise"],
			"requestor": people["Sarah Hebron"],
			"request": "Praise the Lord! Our grandson was born healthy, 7 lbs 8 oz. Mom and baby are doing great. God has made laughter for us (Genesis 21:6), and we are so grateful for His faithfulness and protection through the pregnancy and delivery.",
		},
		{
			"title": "Unspoken Request",
			"status": _status["Being Prayed For"],
			"type": _type["Unspoken"],
			"requestor": people["Naomi Bethlehem"],
			"visibility": "Private",
		},
		{
			"title": "Ruth's Medical Tests",
			"status": _status["Requested"],
			"type": _type["Health"],
			"requestor": people["Ruth Bethlehem"],
			"recipient_type": "Cit Person",
			"recipient": people["Ruth Bethlehem"],
			"request": "Requesting prayer for upcoming medical tests next week. The doctors want to rule out some concerns, so I'm trusting God for clear results and wisdom for my medical team. Thank you for standing with us in prayer.",
			"end_date": _near_date(3),
		},
		{
			# The demo portal login shows this request on its My Prayer Requests page.
			"title": "Wisdom at Work",
			"status": _status["Being Prayed For"],
			"type": _type["Unspoken"],
			"requestor": people["Demo User"],
			"request": "Asking for wisdom and patience as I take on new responsibilities at work this month (James 1:5).",
			"visibility": "Whole Church",
			"owner": _DEMO_EMAIL,
		},
		# The community prayer list shows these to every member, the demo login included.
		{
			"title": "Mission Trip to Cyprus",
			"status": _status["Requested"],
			"type": _type["Salvation"],
			"requestor": people["Abraham Hebron"],
			"request": "Our team leaves next month to help Barnabas and Paul build a church in Cyprus. Pray for safe travel, good health and open hearts in the villages we visit.",
			"visibility": "Whole Church",
		},
		{
			"title": "Lydia's New Shop",
			"status": _status["Being Prayed For"],
			"type": _type["Unspoken"],
			"requestor": people["Lydia Thyatira"],
			"request": "I open my shop for purple cloth this week. Please pray that the Lord would establish the work of my hands (Psalm 90:17) and give me peace while I wait for customers.",
			"visibility": "Whole Church",
		},
	]
	for req in requests:
		existing = frappe.db.exists(
			"Cit Prayer Request",
			{
				"title": req["title"],
				"status": req["status"],
			},
		)
		if existing:
			continue
		owner = req.pop("owner", None)
		with _as_quiet_import():
			doc = frappe.new_doc("Cit Prayer Request").update(req)
			doc.insert(ignore_permissions=True)
		if owner and frappe.db.exists("User", owner):
			# The portal's My Prayer Requests page filters by owner, not by requestor.
			doc.db_set("owner", owner, update_modified=False)


# ---------------------------------------------------------------------------
# Visitation Logs
# ---------------------------------------------------------------------------


def _create_visitations(people):
	"""Create sample visitation log records for pastoral-care demo."""
	if not frappe.db.exists("DocType", "Cit Visitation Log"):
		return
	if not frappe.db.exists("DocType", "Cit Visit Type"):
		return

	visits = [
		{
			"person": people["Aquila Pontus"],
			"visited_by": people["Abraham Hebron"],
			"visit_date": _near_date(-3),
			"visit_type": "Hospital",
			"duration_minutes": 45,
			"status": "Completed",
			"follow_up_needed": 1,
			"notes": "Visited Pastor Aquila at St. Luke's after knee surgery. Spirits good but managing pain. Prayed together. Family present and supportive. Surgeon expects 6 week recovery.",
		},
		{
			"person": people["Sarah Hebron"],
			"visited_by": people["Priscilla Pontus"],
			"visit_date": _near_date(-7),
			"visit_type": "Homebound",
			"duration_minutes": 60,
			"status": "Completed",
			"follow_up_needed": 0,
			"notes": "Stopped by to congratulate Sarah on her grandson's birth. Shared cookies and coffee. Sarah radiant with joy and wanting to share photos. No prayer concerns at this time.",
		},
		{
			"person": people["Ruth Bethlehem"],
			"visited_by": people["Naomi Bethlehem"],
			"visit_date": _near_date(-1),
			"visit_type": "Inactive Member",
			"duration_minutes": 20,
			"status": "Completed",
			"follow_up_needed": 1,
			"notes": "Called Ruth about upcoming medical tests next week. Anxious but trusting. Prayed with her over the phone. Will check in after results come back.",
		},
		{
			"person": people["Onesimus Colossae"],
			"visited_by": people["Lydia Thyatira"],
			"visit_date": _near_date(-10),
			"visit_type": "First Time Guest",
			"duration_minutes": 30,
			"status": "Completed",
			"follow_up_needed": 1,
			"notes": "First-time follow-up call. Onesimus has been attending for a month. Asked about his background, family, and questions about the church. Open to learning more. Invited him to coffee next week.",
		},
		{
			"person": people["Naomi Bethlehem"],
			"visited_by": people["Priscilla Pontus"],
			"visit_date": _near_date(-14),
			"visit_type": "Bereavement",
			"duration_minutes": 90,
			"status": "Completed",
			"follow_up_needed": 1,
			"notes": "Visit following Naomi's sister's passing last week. Long conversation, much grief but anchored in hope. Brought casserole. Family gathering for memorial next month. Will continue to check in weekly for the next several weeks.",
		},
	]

	for visit in visits:
		existing = frappe.db.exists(
			"Cit Visitation Log",
			{
				"person": visit["person"],
				"visit_date": visit["visit_date"],
				"visit_type": visit["visit_type"],
			},
		)
		if existing:
			continue
		doc = frappe.get_doc({"doctype": "Cit Visitation Log", **visit})
		doc.insert(ignore_permissions=True)


# ---------------------------------------------------------------------------
# Care Assignments
# ---------------------------------------------------------------------------


def _create_care_assignments(people):
	"""Map a few members to their care-team deacon."""
	if not frappe.db.exists("DocType", "Cit Care Assignment"):
		return

	assignments = [
		{
			"person": people["Onesimus Colossae"],
			"deacon": people["Abraham Hebron"],
			"start_date": _near_date(-180),
			"notes": "New attendee, assigned for follow-up and integration.",
		},
		{
			"person": people["Ruth Bethlehem"],
			"deacon": people["Abraham Hebron"],
			"start_date": _near_date(-90),
			"notes": "Ongoing health concerns; regular check-ins.",
		},
		{
			"person": people["Barnabas Cyprus"],
			"deacon": people["Boaz Bethlehem"],
			"start_date": _near_date(-365),
			"end_date": _near_date(-30),
			"notes": "Care season concluded. Doing well.",
		},
	]

	for assignment in assignments:
		if frappe.db.exists(
			"Cit Care Assignment", {"person": assignment["person"], "deacon": assignment["deacon"]}
		):
			continue
		frappe.get_doc({"doctype": "Cit Care Assignment", **assignment}).insert(ignore_permissions=True)


# ---------------------------------------------------------------------------
# Care Requests
# ---------------------------------------------------------------------------


def _create_care_requests(people):
	"""Create sample 'need help' care requests."""
	if not frappe.db.exists("DocType", "Cit Care Request"):
		return

	requests = [
		{
			"person": people["Onesimus Colossae"],
			"submitted_on": _near_date(-5),
			"category": "Meal Help",
			"urgency": "Medium",
			"status": "Triaged",
			"description": "Recovering from minor surgery and could use a few meals this week.",
			"preferred_contact": "Phone",
		},
		{
			"person": people["Ruth Bethlehem"],
			"submitted_on": _near_date(-2),
			"category": "Hospital",
			"urgency": "High",
			"status": "In Progress",
			"description": "Admitted for tests; would appreciate a pastoral visit.",
			"preferred_contact": "In Person",
		},
		{
			"person": people["Phoebe Cenchreae"],
			"submitted_on": _near_date(-1),
			"category": "Financial",
			"urgency": "Urgent",
			"status": "Requested",
			"description": "Behind on rent after her mission support fell short. Requesting benevolence assistance.",
			"preferred_contact": "Email",
		},
		{
			"person": people["Barnabas Cyprus"],
			"submitted_on": _near_date(-20),
			"category": "Grief",
			"urgency": "Medium",
			"status": "Resolved",
			"description": "Needed someone to talk to after a loss in the family.",
			"preferred_contact": "Phone",
			"resolution_notes": "Met twice and connected with the grief support group. Doing better.",
		},
		{
			# The demo portal login shows this request on its Care Requests page.
			"person": people["Demo User"],
			"submitted_on": _near_date(-3),
			"category": "Meal Help",
			"urgency": "Low",
			"status": "Triaged",
			"description": "Home from the hospital after a short stay. A meal or two this week would be a great help.",
			"preferred_contact": "Text",
			"owner": _DEMO_EMAIL,
		},
	]

	for request in requests:
		if frappe.db.exists(
			"Cit Care Request", {"person": request["person"], "submitted_on": request["submitted_on"]}
		):
			continue
		owner = request.pop("owner", None)
		# Quiet: the New Care Request notification would leave a Communication that the delete keeps.
		with _as_quiet_import():
			doc = frappe.new_doc("Cit Care Request").update(request)
			doc.insert(ignore_permissions=True)
		if owner and frappe.db.exists("User", owner):
			# The portal's Care Requests page filters by owner.
			doc.db_set("owner", owner, update_modified=False)


# ---------------------------------------------------------------------------
# Counseling Cases
# ---------------------------------------------------------------------------


def _create_counseling_cases(people):
	"""Create sample confidential counseling cases with sessions."""
	if not frappe.db.exists("DocType", "Cit Counseling Case"):
		return

	cases = [
		{
			"person": people["Abraham Hebron"],
			"counselor": people["Aquila Pontus"],
			"start_date": _near_date(-60),
			"status": "Active",
			"case_type": "Marriage",
			"summary": "Marriage enrichment and communication.",
			"sessions": [
				{
					"session_date": _near_date(-60),
					"counselor": people["Aquila Pontus"],
					"duration_minutes": 60,
					"notes": "Intake session. Discussed goals and communication patterns.",
				},
				{
					"session_date": _near_date(-30),
					"counselor": people["Aquila Pontus"],
					"duration_minutes": 50,
					"notes": "Reviewed homework; good progress on active listening.",
				},
			],
		},
		{
			"person": people["Barnabas Cyprus"],
			"counselor": people["Abraham Hebron"],
			"start_date": _near_date(-25),
			"status": "Active",
			"case_type": "Grief",
			"summary": "Grief support following a family loss.",
			"sessions": [
				{
					"session_date": _near_date(-25),
					"counselor": people["Abraham Hebron"],
					"duration_minutes": 45,
					"notes": "First session. Created space to share and pray together.",
				},
			],
		},
		{
			"person": people["Phoebe Cenchreae"],
			"counselor": people["Aquila Pontus"],
			"start_date": _near_date(-200),
			"status": "Closed",
			"case_type": "Financial",
			"end_date": _near_date(-120),
			"summary": "Stewardship and budgeting guidance.",
			"sessions": [
				{
					"session_date": _near_date(-200),
					"counselor": people["Aquila Pontus"],
					"duration_minutes": 60,
					"notes": "Built a household budget and a debt-reduction plan.",
				},
				{
					"session_date": _near_date(-150),
					"counselor": people["Aquila Pontus"],
					"duration_minutes": 40,
					"notes": "Follow-up; on track. Closed case with encouragement.",
				},
			],
		},
	]

	for case in cases:
		if frappe.db.exists(
			"Cit Counseling Case", {"person": case["person"], "start_date": case["start_date"]}
		):
			continue
		frappe.get_doc({"doctype": "Cit Counseling Case", **case}).insert(ignore_permissions=True)


# ---------------------------------------------------------------------------
# Member Transfers
# ---------------------------------------------------------------------------


def _create_member_transfers(people):
	"""Create two sample member transfers: one in, one out."""
	pastor = people.get("Aquila Pontus")
	transfers = [
		{
			"person": people.get("Naomi Bethlehem"),
			"direction": "In",
			"letter_date": _near_date(-120),
			"other_church": "Church at Jerusalem",
			"approved_by": pastor,
			"status": "Confirmed",
			"notes": "Transferred in from the Church at Jerusalem. Letter received and confirmed.",
		},
		{
			"person": people.get("Thomas Didymus"),
			"direction": "Out",
			"letter_date": _near_date(-45),
			"other_church": "Church at Ephesus",
			"approved_by": pastor,
			"status": "Letter Issued",
			"notes": "Family relocating out of state. Letter of transfer issued.",
		},
	]
	for transfer in transfers:
		if not transfer["person"]:
			continue
		if frappe.db.exists(
			"Cit Member Transfer", {"person": transfer["person"], "direction": transfer["direction"]}
		):
			continue
		frappe.get_doc({"doctype": "Cit Member Transfer", **transfer}).insert(ignore_permissions=True)


# ---------------------------------------------------------------------------
# Alms Requests
# ---------------------------------------------------------------------------


def _create_alms_requests(people):
	"""Create sample alms requests."""
	requests = [
		{
			"status": "Pending",
			"recipient_type": "Cit Person",
			"recipient": people["Onesimus Colossae"],
			"requestor": people["Naomi Bethlehem"],
			"amount": 200,
			"description": "Onesimus recently lost his job and is behind on his electric bill. Requesting assistance to help cover the cost.",
		},
		{
			"status": "Approved",
			"recipient_type": "Cit Person",
			"recipient": people["Lydia Thyatira"],
			"requestor": people["Lydia Thyatira"],
			"amount": 150,
			"description": "Unexpected repair to the van that takes my cloth to market. Requesting help with the repair bill.",
		},
		{
			# The demo portal login shows this request on its Benevolence page.
			"status": "Pending",
			"recipient_type": "Cit Person",
			"recipient": people["Demo User"],
			"requestor": people["Demo User"],
			"amount": 120,
			"description": "My hours were cut this month and I am short on the water bill. Any help with it would be a blessing.",
			"owner": _DEMO_EMAIL,
		},
	]
	for req in requests:
		existing = frappe.db.exists(
			"Cit Alms Request",
			{
				"recipient": req["recipient"],
				"status": req["status"],
			},
		)
		if existing:
			continue
		owner = req.pop("owner", None)
		with _as_quiet_import():
			doc = frappe.new_doc("Cit Alms Request").update(req)
			doc.insert(ignore_permissions=True)
		if owner and frappe.db.exists("User", owner):
			# The portal's Benevolence page filters by owner.
			doc.db_set("owner", owner, update_modified=False)


# ---------------------------------------------------------------------------
# Events
# ---------------------------------------------------------------------------


_FAMILY_CAMP = "Family Camp"


def _create_events(sign_up_items, funds):
	"""Create sample church events."""
	_ft = {
		t: _resolve_link("Cit Event Type", "type", t)
		for t in (
			"Sunday Morning Service",
			"Prayer Meeting",
			"Sunday Evening Service",
			"Communion",
			"Group Meeting",
		)
	}
	events = [
		{
			"event_name": "Sunday Worship",
			"type": _ft["Sunday Morning Service"],
			"start_date": _near_date(0),
			"start_time": "10:00:00",
			"end_time": "11:30:00",
			"description": "Regular Sunday morning worship service with sermon, hymns, and fellowship.",
			"allow_sign_ups": 0,
			"publish": 1,
			"streamed": 1,
		},
		{
			"event_name": "Midweek Prayer",
			"type": _ft["Prayer Meeting"],
			"start_date": _near_date(3),
			"start_time": "19:00:00",
			"end_time": "20:00:00",
			"description": "Weekly prayer meeting, a time to bring our requests before the Lord together (Philippians 4:6).",
			"allow_sign_ups": 0,
			"publish": 1,
		},
		{
			"event_name": "Evening Service",
			"type": _ft["Sunday Evening Service"],
			"start_date": _near_date(7),
			"start_time": "18:00:00",
			"end_time": "19:30:00",
			"description": "Sunday evening service with hymns and Bible study.",
			"allow_sign_ups": 0,
			"publish": 1,
		},
		{
			"event_name": "Church Picnic",
			"type": _ft["Communion"],
			"start_date": _near_date(14),
			"all_day": 1,
			"description": "Annual church picnic at Shiloh Park. Bring a dish to share!",
			"allow_sign_ups": 1,
			"publish": 1,
			"table_cxhh": [
				{"item": sign_up_items["Drinks"], "quantity_needed": 3},
				{"item": sign_up_items["Snacks"], "quantity_needed": 3},
				{"item": sign_up_items["Desserts"], "quantity_needed": 2},
				{"item": sign_up_items["Paper Products"], "quantity_needed": 2},
				{"item": sign_up_items["Setup/Cleanup"], "quantity_needed": 2},
				{"item": sign_up_items["Serving"], "quantity_needed": 2},
			],
		},
		{
			"event_name": _FAMILY_CAMP,
			"type": _ft["Group Meeting"],
			"start_date": _near_date(21),
			"end_date": _near_date(23),
			"all_day": 1,
			"description": "A weekend at Camp Galilee with Bible teaching, games and campfire worship.",
			"allow_sign_ups": 1,
			"publish": 1,
			"capacity": 60,
			"sign_ups_close_on": _near_datetime(14, "23:59:00"),
			"sign_up_fund": funds["General"],
			"selections": [
				{"selection": "Adult", "price": 60, "description": "Meals and a bed in the lodge."},
				{"selection": "Child", "price": 30, "description": "Ages 12 and under, in a family room."},
			],
			"discounts": [{"kind": "Code", "code": "FAMILY10", "percent": 10}],
		},
	]
	for fn in events:
		existing = frappe.db.exists(
			"Cit Event",
			{
				"event_name": fn["event_name"],
				"start_date": fn["start_date"],
			},
		)
		if existing:
			continue
		doc = frappe.get_doc({"doctype": "Cit Event", **fn})
		doc.insert(ignore_permissions=True)


# ---------------------------------------------------------------------------
# Sign-Up Items
# ---------------------------------------------------------------------------

_SIGN_UP_ITEMS = [
	("Drinks", "Beverages for the event (coffee, juice, water, etc.)"),
	("Snacks", "Light snacks or appetizers"),
	("Desserts", "Cakes, cookies, brownies, or other desserts"),
	("Paper Products", "Paper plates, cups, napkins, utensils"),
	("Setup/Cleanup", "Help setting up tables, chairs, and decorations"),
	("Serving", "Help serving food or beverages"),
]


def _create_sign_up_items():
	"""Create sample sign-up items and return dict mapping name → name."""
	refs = {}
	for item_name, description in _SIGN_UP_ITEMS:
		name = _insert_if_missing(
			"Cit Sign-Up Item",
			{"item": item_name},
			item=item_name,
			description=description,
		)
		refs[item_name] = name
	return refs


# ---------------------------------------------------------------------------
# Event Sign-Ups
# ---------------------------------------------------------------------------


def _create_event_sign_ups(people, sign_up_items):
	"""Create sample event sign-ups for picnic and other events."""
	picnic = frappe.db.get_value("Cit Event", {"event_name": "Church Picnic"}, "name")
	if not picnic:
		return

	sign_ups = [
		{
			"event": picnic,
			"person": people["Aquila Pontus"],
			"attending": 1,
			"items": [
				{"item": sign_up_items["Drinks"], "quantity_needed": 2},
			],
		},
		{
			"event": picnic,
			"person": people["Priscilla Pontus"],
			"attending": 1,
			"items": [
				{"item": sign_up_items["Desserts"], "quantity_needed": 1},
			],
		},
		{
			"event": picnic,
			"person": people["Abraham Hebron"],
			"attending": 1,
			"items": [
				{"item": sign_up_items["Snacks"], "quantity_needed": 1},
			],
		},
		{
			"event": picnic,
			"person": people["Sarah Hebron"],
			"attending": 1,
			"items": [
				{"item": sign_up_items["Paper Products"], "quantity_needed": 1},
			],
		},
		{
			"event": picnic,
			"person": people["Boaz Bethlehem"],
			"attending": 1,
			"items": [
				{"item": sign_up_items["Setup/Cleanup"], "quantity_needed": 1},
			],
		},
		{
			"event": picnic,
			"person": people["Ruth Bethlehem"],
			"attending": 1,
			"items": [
				{"item": sign_up_items["Serving"], "quantity_needed": 1},
			],
		},
		{
			"event": picnic,
			"person": people["Naomi Bethlehem"],
			"attending": 1,
			"items": [
				{"item": sign_up_items["Snacks"], "quantity_needed": 1},
				{"item": sign_up_items["Drinks"], "quantity_needed": 1},
			],
		},
		{
			"event": picnic,
			"person": people["Lydia Thyatira"],
			"attending": 1,
			"items": [
				{"item": sign_up_items["Desserts"], "quantity_needed": 1},
			],
		},
		{
			# The demo portal login shows this sign-up on its Sign-Ups page.
			"event": picnic,
			"person": people["Demo User"],
			"attending": 1,
			"items": [
				{"item": sign_up_items["Paper Products"], "quantity_needed": 1},
			],
		},
	]

	for signup in sign_ups:
		existing = frappe.db.exists(
			"Cit Event Sign-Up",
			{
				"event": signup["event"],
				"person": signup["person"],
			},
		)
		if existing:
			continue

		# Build child table items with proper field names
		items_child = []
		for item in signup.pop("items", []):
			items_child.append(
				{
					"item": item["item"],
					"my_quantity": item["quantity_needed"],
				}
			)

		doc = frappe.get_doc(
			{
				"doctype": "Cit Event Sign-Up",
				"table_iprj": items_child,
				**signup,
			}
		)
		doc.insert(ignore_permissions=True)


def _create_paid_sign_ups(people):
	"""Two households signed up for Family Camp and paid at the office, one with the family discount code."""
	camp = frappe.db.get_value("Cit Event", {"event_name": _FAMILY_CAMP}, "name")
	sign_ups = [
		("Boaz Bethlehem", [("Ruth Bethlehem", "Adult"), ("Obed Bethlehem", "Child")], "FAMILY10"),
		("Aquila Pontus", [("Priscilla Pontus", "Adult")], None),
	]
	for registrant, others, code in sign_ups:
		if frappe.db.exists("Cit Event Sign-Up", {"event": camp, "person": people[registrant]}):
			continue
		doc = frappe.get_doc(
			{
				"doctype": "Cit Event Sign-Up",
				"event": camp,
				"person": people[registrant],
				"discount_code": code,
				"attendees": [
					{"person": people[registrant], "selection": "Adult"},
					*({"person": people[person], "selection": selection} for person, selection in others),
				],
			}
		).insert(ignore_permissions=True)
		doc.record_payment(doc.amount_to_pay, get_seat_limits(camp))


def _create_event_check_ins(people):
	"""Create sample check-in records against the Sunday Worship event."""
	event = frappe.db.get_value("Cit Event", {"event_name": "Sunday Worship"}, "name")
	if not event:
		return
	event_doc = frappe.get_doc("Cit Event", event)
	check_in_people = [
		"Aquila Pontus",
		"Priscilla Pontus",
		"Abraham Hebron",
		"Sarah Hebron",
		"Boaz Bethlehem",
		"Naomi Bethlehem",
		"Demo User",
	]
	for key in check_in_people:
		person = people.get(key)
		if not person:
			continue
		if frappe.db.exists("Cit Event Check-In", {"event": event, "person": person}):
			continue
		# These are long-time members, so the newcomer workflow must not follow them up.
		with _as_quiet_import():
			frappe.new_doc("Cit Event Check-In").update(
				{
					"event": event,
					"event_type": event_doc.type,
					"start_date": event_doc.start_date,
					"start_time": event_doc.start_time,
					"person": person,
				}
			).insert(ignore_permissions=True)


def _create_past_sunday_attendance(people):
	"""Two past Sunday Worship services, each with regulars and Demo User in the attendance table.

	Gives the member portal's Attendance page real history to show for the demo login.
	"""
	event_type = _resolve_link("Cit Event Type", "type", "Sunday Morning Service")
	if not event_type:
		return
	confirmed = frappe.db.get_value("Cit Event Attendance Type", {"type": "Confirmed"}, "name")
	if not confirmed:
		return
	attenders = [
		people.get(key)
		for key in ("Demo User", "Aquila Pontus", "Priscilla Pontus", "Abraham Hebron", "Sarah Hebron")
	]
	attenders = [p for p in attenders if p]
	for days_ago in (7, 14):
		start_date = _near_date(-days_ago)
		if frappe.db.exists("Cit Event", {"event_name": "Sunday Worship", "start_date": start_date}):
			continue
		doc = frappe.get_doc(
			{
				"doctype": "Cit Event",
				"event_name": "Sunday Worship",
				"type": event_type,
				"start_date": start_date,
				"start_time": "10:00:00",
				"end_time": "11:30:00",
				"description": "Sunday morning worship service with sermon, hymns, and fellowship.",
				"allow_sign_ups": 0,
				"attendance": [{"person": p, "attendance_type": confirmed} for p in attenders],
			}
		)
		doc.insert(ignore_permissions=True)


# ---------------------------------------------------------------------------
# Bible Memory
# ---------------------------------------------------------------------------


def _create_bible_memory_items():
	"""Create sample Bible Memory Items + Memory Sessions for the Church Manager and the demo login,
	in the church's default translation. A site with no translation gets none.

	References are written as they are stored, so a second run finds them."""
	translation = get_default_translation(root_church())
	if not translation:
		return
	manager_specs = [
		{
			"reference": "John 3:16",
			"progress": 100,
			"memorized": 1,
			"memorized_on": _near_date(-14),
			"times_memorized": 4,
			"sessions": [
				{"mode": "Type", "mistakes": 1, "progress_delta": 10, "day_offset": -16},
				{"mode": "Type", "mistakes": 0, "progress_delta": 50, "day_offset": -15},
				{"mode": "Blur", "mistakes": 0, "progress_delta": 5, "day_offset": -14},
				{"mode": "Type", "mistakes": 0, "progress_delta": 50, "day_offset": -14},
			],
		},
		{
			"reference": "Psalms 23:1-6",
			"progress": 60,
			"memorized": 0,
			"times_memorized": 0,
			"sessions": [
				{"mode": "Blur", "mistakes": 0, "progress_delta": 5, "day_offset": -7},
				{"mode": "Type", "mistakes": 2, "progress_delta": 10, "day_offset": -5},
				{"mode": "Type", "mistakes": 3, "progress_delta": 0, "day_offset": -3},
				{"mode": "Blur", "mistakes": 0, "progress_delta": 5, "day_offset": -2},
			],
		},
		{
			"reference": "Romans 8:28",
			"progress": 25,
			"memorized": 0,
			"times_memorized": 0,
			"assigned_by": _CHURCH_MANAGER_EMAIL,
			"sessions": [
				{"mode": "Blur", "mistakes": 0, "progress_delta": 5, "day_offset": -4},
			],
		},
		{
			"reference": "Philippians 4:13",
			"progress": 0,
			"memorized": 0,
			"times_memorized": 0,
			"sessions": [],
		},
	]
	demo_specs = [
		{
			"reference": "Matthew 10:8",
			"progress": 40,
			"memorized": 0,
			"times_memorized": 0,
			"sessions": [
				{"mode": "Type", "mistakes": 2, "progress_delta": 20, "day_offset": -5},
				{"mode": "Blur", "mistakes": 0, "progress_delta": 20, "day_offset": -2},
			],
		},
	]
	for user, specs in ((_CHURCH_MANAGER_EMAIL, manager_specs), (_DEMO_EMAIL, demo_specs)):
		_insert_bible_memory_for(user, specs, translation)


def _insert_bible_memory_for(user, specs, translation):
	"""Insert the Bible Memory Items and Memory Sessions of *specs* under *user*. Skipped if the user is missing."""
	if not frappe.db.exists("User", user):
		return
	for spec in specs:
		passage = {"bible_reference": spec["reference"], "translation": translation}
		if frappe.db.exists("Cit Bible Memory Item", {"user": user, **passage}):
			continue
		item = frappe.get_doc(
			{
				"doctype": "Cit Bible Memory Item",
				"user": user,
				**passage,
				"progress": spec["progress"],
				"memorized": spec["memorized"],
				"memorized_on": spec.get("memorized_on"),
				"times_memorized": spec.get("times_memorized", 0),
				"assigned_by": spec.get("assigned_by"),
			}
		)
		item.insert(ignore_permissions=True)
		for s in spec["sessions"]:
			frappe.get_doc(
				{
					"doctype": "Cit Memory Session",
					"bible_memory_item": item.name,
					"user": user,
					"mode": s["mode"],
					"mistakes": s["mistakes"],
					"progress_delta": s["progress_delta"],
					"completed": 1,
				}
			).insert(ignore_permissions=True)


# ---------------------------------------------------------------------------
# Sermons
# ---------------------------------------------------------------------------


def _create_sermons(people, series_refs=None, handout=None):
	"""Create sample sermons with Scripture slides in the church's default translation, and slides
	showing people, missionaries, and beliefs."""
	translation = get_default_translation(root_church())

	def belief(title):
		return frappe.db.get_value("Cit Belief", {"title": title}, "name")

	def missionary(title):
		return frappe.db.get_value("Cit Missionary", {"title": title}, "name")

	sermons = [
		{
			"title": "The Good Shepherd",
			"prepared_by": people["Aquila Pontus"],
			"publish": 1,
			"sermon_date": _near_date(-14),
			"media_url": "https://lets.church/media/sample-the-good-shepherd",
			"handout": handout,
			"notes": (
				"<p>A sermon on Psalm 23 exploring the intimate care that God, "
				"our Shepherd, provides for His sheep.</p>"
				"<h3>Outline</h3>"
				"<ol>"
				"<li>The Shepherd's Provision (vv. 1-3)</li>"
				"<li>The Shepherd's Protection (v. 4)</li>"
				"<li>The Shepherd's Promise (vv. 5-6)</li>"
				"</ol>"
			),
			"slides": [
				{
					"scripture": "Psalms 23:1-6",
					"translation": translation,
					"notes": "<p>Read the full Psalm slowly before beginning the exposition.</p>",
				},
				{"slide_type": "Cit Belief", "slide": belief("God")},
				{
					"slide_type": "Cit Person",
					"slide": people.get("Priscilla Pontus"),
					"notes": "<p>Pause to pray for Priscilla and others recovering this week.</p>",
				},
				{
					"slide_type": "Cit Missionary",
					"slide": missionary("Barnabas & Paul"),
					"notes": "<p>Remind the congregation that the Shepherd cares for sheep across the world.</p>",
				},
				{"scripture": "John 3:16", "translation": translation},
			],
		},
		{
			"title": "Walking by Faith",
			"prepared_by": people["Aquila Pontus"],
			"publish": 1,
			"sermon_date": _near_date(-7),
			"media_url": "https://lets.church/media/sample-walking-by-faith",
			"notes": (
				"<p>A study of Hebrews 11:1 and what it means to walk by faith "
				"rather than by sight in our daily lives.</p>"
				"<h3>Key Points</h3>"
				"<ul>"
				"<li>Faith defined: substance and evidence</li>"
				"<li>Examples from the hall of faith</li>"
				"<li>Applying faith to modern challenges</li>"
				"</ul>"
			),
			"slides": [
				{"scripture": "Romans 8:28"},
				{"slide_type": "Cit Belief", "slide": belief("Salvation")},
				{
					"slide_type": "Cit Missionary",
					"slide": missionary("Phoebe Cenchreae"),
					"notes": "<p>Phoebe's story is a living example of stepping out in faith.</p>",
				},
				{"slide_type": "Cit Person", "slide": people.get("Boaz Bethlehem")},
				{"scripture": "Philippians 4:13"},
			],
		},
		{
			"title": "The Power of Prayer",
			"prepared_by": people["Abraham Hebron"],
			"publish": 1,
			"sermon_date": _near_date(-21),
			"notes": (
				"<p>An encouraging message on the privilege and power of prayer, "
				"drawing from multiple passages throughout Scripture.</p>"
				"<h3>Points</h3>"
				"<ol>"
				"<li>Prayer as communion with God</li>"
				"<li>Prayer as a weapon in spiritual warfare</li>"
				"<li>Prayer as a means of transformation</li>"
				"</ol>"
			),
			"slides": [
				{"scripture": "Jeremiah 29:11"},
				{"slide_type": "Cit Belief", "slide": belief("The Bible")},
				{
					"slide_type": "Cit Person",
					"slide": people.get("Sarah Hebron"),
					"notes": "<p>Invite Sarah to share her recent answered prayer.</p>",
				},
				{
					"slide_type": "Cit Missionary",
					"slide": missionary("Thomas Didymus"),
					"notes": "<p>Sensitive: share only the prayer points, not the field.</p>",
				},
				{"scripture": "John 3:16", "translation": translation},
			],
		},
	]
	# Group two of the sermons under the sample series; leave one standalone
	# so the website shows both a series card and a standalone sermon card.
	if series_refs:
		series_name = series_refs.get("Foundations of Faith")
		for s in sermons:
			if s["title"] in ("The Good Shepherd", "Walking by Faith"):
				s["series"] = series_name

	for sermon in sermons:
		existing = frappe.db.exists("Cit Sermon", {"title": sermon["title"]})
		if existing:
			continue
		sermon["slides"] = [s for s in sermon.get("slides", []) if s.get("slide") or s.get("scripture")]
		doc = frappe.get_doc({"doctype": "Cit Sermon", **sermon})
		doc.insert(ignore_permissions=True)


# ---------------------------------------------------------------------------
# Beliefs
# ---------------------------------------------------------------------------


def _create_beliefs():
	"""Create sample belief statements for the church website."""
	beliefs = [
		{
			"title": "The Bible",
			"belief_statement": (
				"<p>We believe the Bible is the inspired, infallible, and authoritative "
				"Word of God. It is sufficient for all matters of faith and practice, "
				"and is the final authority for the life of the believer.</p>"
			),
			"publish": 1,
			"bible_references": "2 Timothy 3:16",
		},
		{
			"title": "God",
			"belief_statement": (
				"<p>We believe in one God, eternally existing in three persons: "
				"Father, Son, and Holy Spirit. He is the Creator of all things, "
				"infinite in power, wisdom, and love.</p>"
			),
			"publish": 1,
			"bible_references": "Genesis 1:1; Matthew 28:19; John 1:1",
		},
		{
			"title": "Salvation",
			"belief_statement": (
				"<p>We believe that all have sinned and fall short of the glory of God. "
				"Salvation is a gift of God's grace, received through faith in Jesus "
				"Christ alone, and not by works.</p>"
			),
			"publish": 1,
			"bible_references": "John 3:16; Romans 3:23; Ephesians 2:8",
		},
		{
			"title": "Baptism",
			"belief_statement": (
				"<p>We believe that baptism by immersion is an act of obedience "
				"symbolizing the believer's identification with Christ in His death, "
				"burial, and resurrection.</p>"
			),
			"publish": 1,
			"bible_references": "Acts 2:38",
		},
		{
			"title": "The Lord's Supper",
			"belief_statement": (
				"<p>We believe the Lord's Supper is an ordinance given by Christ to "
				"His church as a memorial of His sacrifice. It is to be observed "
				"regularly until He comes again.</p>"
			),
			"publish": 1,
			"bible_references": "1 Corinthians 11:26",
		},
		{
			"title": "The Return of Christ",
			"belief_statement": (
				"<p>We believe in the personal, visible, and bodily return of the "
				"Lord Jesus Christ. This blessed hope has a purifying effect on "
				"the life of the believer.</p>"
			),
			"publish": 1,
			"bible_references": "1 Thessalonians 4:16",
		},
	]

	for belief in beliefs:
		if frappe.db.exists("Cit Belief", {"title": belief["title"]}):
			continue
		frappe.get_doc({"doctype": "Cit Belief", **belief}).insert(ignore_permissions=True)


# ---------------------------------------------------------------------------
# Group Roles (supporting data for Groups)
# ---------------------------------------------------------------------------


def _get_group_role_refs():
	"""Return dict mapping role → name for roles created by after_install."""
	return {
		role: frappe.db.get_value("Cit Group Role", {"role": role}, "name") for role in ("Leader", "Member")
	}


# ---------------------------------------------------------------------------
# Groups
# ---------------------------------------------------------------------------


def _create_groups(people, group_roles):
	"""Create sample groups with members. Returns dict mapping group_name → name."""
	groups = [
		{
			"group_name": "Worship Team",
			"description": "Musicians and singers who lead the congregation in worship each Sunday (1 Chronicles 15:16).",
			"members": [
				{"person": people["Aquila Pontus"], "group_role": group_roles["Leader"]},
				{"person": people["Lydia Thyatira"], "group_role": group_roles["Member"]},
				{"person": people["Thomas Didymus"], "group_role": group_roles["Member"]},
			],
		},
		{
			"group_name": "Men's Bible Study",
			"description": "A weekly men's group studying through the book of Romans, searching the Scriptures daily (Acts 17:11).",
			"group_type": "Small Group",
			"public": 1,
			"show_in_portal": 1,
			"requires_approval": 1,
			"members": [
				{"person": people["Abraham Hebron"], "group_role": group_roles["Leader"]},
				{"person": people["Boaz Bethlehem"], "group_role": group_roles["Member"]},
				{"person": people["Barnabas Cyprus"], "group_role": group_roles["Member"]},
				{"person": people["Demo User"], "group_role": group_roles["Member"]},
			],
		},
		{
			"group_name": "Building Committee",
			"description": "Oversees building maintenance, repairs and future expansion projects (Nehemiah 2:18).",
			"members": [
				{"person": people["Boaz Bethlehem"], "group_role": group_roles["Leader"]},
				{"person": people["Naomi Bethlehem"], "group_role": group_roles["Member"]},
			],
		},
		{
			"group_name": "Children's Church",
			"description": "Bible lessons and songs for children during the Sunday sermon (Mark 10:14).",
			"group_type": "Class",
			# Every leader needs a cleared Child Safety Training before they are added.
			"needs_background_check": 1,
			"checks_apply_to": "Leaders",
			"required_checks": [{"check_type": CHILD_SAFETY_TRAINING}],
			"block_without_checks": 1,
			"members": [
				{"person": people["Ruth Bethlehem"], "group_role": group_roles["Leader"]},
				{"person": people["Obed Bethlehem"], "group_role": group_roles["Member"]},
			],
		},
		{
			"group_name": _NEWCOMERS_CLASS,
			"description": "A four-week class for new people about what the church believes and how to get involved (Acts 18:26).",
			"group_type": "Class",
			"public": 1,
			"show_in_portal": 1,
			"members": [{"person": people["Aquila Pontus"], "group_role": group_roles["Leader"]}],
		},
	]
	refs = {}
	for grp in groups:
		existing = frappe.db.get_value(
			"Cit Group",
			{"group_name": grp["group_name"]},
			"name",
		)
		if existing:
			refs[grp["group_name"]] = existing
			continue
		doc = frappe.get_doc({"doctype": "Cit Group", **grp})
		doc.insert(ignore_permissions=True)
		refs[grp["group_name"]] = doc.name
	return refs


def _create_background_checks(people):
	"""Ruth finished the child safety course, so she may lead Children's Church."""
	_insert_if_missing(
		"Cit Background Check",
		{"person": people["Ruth Bethlehem"], "check_type": CHILD_SAFETY_TRAINING},
		person=people["Ruth Bethlehem"],
		check_type=CHILD_SAFETY_TRAINING,
		status="Cleared",
		requested_on=_near_date(-45),
		completed_on=_near_date(-30),
	)


def _create_group_join_request(people, groups):
	"""Onesimus asked to join the Men's Bible Study, which approves each new member."""
	_insert_if_missing(
		"Cit Group Join Request",
		{"person": people["Onesimus Colossae"], "group": groups["Men's Bible Study"]},
		person=people["Onesimus Colossae"],
		group=groups["Men's Bible Study"],
		message="I have been reading Romans on my own and would like to study it with others.",
	)


def _create_group_meetings(groups):
	"""A meeting in the next week for two groups, so the portal's week of Aquila and the demo login is not empty."""
	group_meeting = _resolve_link("Cit Event Type", "type", "Group Meeting")
	meetings = (
		("Worship Team Rehearsal", "Worship Team", 2, "19:00:00", "20:30:00"),
		("Men's Bible Study", "Men's Bible Study", 5, "07:00:00", "08:00:00"),
	)
	for event_name, group, day_offset, start_time, end_time in meetings:
		_insert_if_missing(
			"Cit Event",
			{"event_name": event_name, "start_date": _near_date(day_offset)},
			event_name=event_name,
			type=group_meeting,
			group=groups[group],
			start_date=_near_date(day_offset),
			start_time=start_time,
			end_time=end_time,
		)


def _create_group_file(groups):
	"""A reading plan for the Men's Bible Study, so the demo login's Group Files page is not empty.

	Files of a group are private, so it is a small private text file. Deleting the Group File deletes it.
	"""
	group = groups["Men's Bible Study"]
	if frappe.db.exists("Cit Group File", {"group": group, "title": "Romans Reading Plan"}):
		return
	plan = frappe.get_doc(
		{
			"doctype": "File",
			"file_name": "romans-reading-plan.txt",
			"is_private": 1,
			"content": "Romans Reading Plan\n\nWeek 1: Romans 1 to 3\nWeek 2: Romans 4 to 6\nWeek 3: Romans 7 and 8\n"
			"Week 4: Romans 9 to 11\nWeek 5: Romans 12 to 14\nWeek 6: Romans 15 and 16\n",
		}
	).insert(ignore_permissions=True)
	frappe.get_doc(
		{
			"doctype": "Cit Group File",
			"title": "Romans Reading Plan",
			"group": group,
			"attached_file": plan.file_url,
		}
	).insert(ignore_permissions=True)


# ---------------------------------------------------------------------------
# Ministries
# ---------------------------------------------------------------------------


def _create_ministries(groups):
	"""Create sample ministries, optionally linked to groups."""
	ministries = [
		{
			"ministry_name": "Worship Ministry",
			"description": "Leading the congregation in musical worship.",
			"group": groups.get("Worship Team"),
			"start_date": "2020-01-05",
			"publish": 1,
		},
		{
			"ministry_name": "Men's Ministry",
			"description": "Equipping men to grow in faith through Bible study and fellowship.",
			"group": groups.get("Men's Bible Study"),
			"start_date": "2021-09-12",
			"publish": 1,
		},
		{
			"ministry_name": "Facilities Ministry",
			"description": "Maintaining and improving the church building and grounds.",
			"group": groups.get("Building Committee"),
			"start_date": "2018-06-01",
		},
	]
	for ministry in ministries:
		name = _insert_if_missing("Cit Ministry", {"ministry_name": ministry["ministry_name"]}, **ministry)
		_backdate("Cit Ministry", name, ministry["start_date"])


def _create_ministry_team_positions(people):
	"""One Worship Ministry position with Demo User on it, so the Serving page shows a team role."""
	ministry = frappe.db.get_value("Cit Ministry", {"ministry_name": "Worship Ministry"}, "name")
	demo = people.get("Demo User")
	if not ministry or not demo:
		return
	_insert_if_missing(
		"Cit Ministry Team Position",
		{"position_name": "Sound Desk", "ministry": ministry},
		position_name="Sound Desk",
		ministry=ministry,
		description="Runs the sound board during Sunday services.",
		people=[{"person": demo, "max_times_per_month": 2}],
	)


def _create_demo_serving(people):
	"""Demo User is asked to run the sound desk at the Evening Service, so the Serving page has a request to answer.

	The request counts as already asked and reminded, so the daily team job sends no email for it.
	"""
	demo = people.get("Demo User")
	position = frappe.db.get_value("Cit Ministry Team Position", {"position_name": "Sound Desk"}, "name")
	event = frappe.db.get_value("Cit Event", {"event_name": "Evening Service"}, "name")
	if not demo or not position or not event:
		return
	name = _insert_if_missing(
		"Cit Ministry Team Assignment",
		{"event": event, "position": position, "person": demo},
		event=event,
		position=position,
		person=demo,
		status="Pending",
	)
	frappe.db.set_value(
		"Cit Ministry Team Assignment",
		name,
		{"requested_on": _near_datetime(-1), "reminded_on": _near_datetime(-1)},
		update_modified=False,
	)


# ---------------------------------------------------------------------------
# Fund Transfers (submittable, saved as Draft)
# ---------------------------------------------------------------------------


def _create_fund_transfers(funds):
	"""Create sample fund transfers (saved as Draft)."""
	transfers = [
		{
			"from_fund": funds["General"],
			"to_fund": funds["Building"],
			"amount": 500,
			"date": _near_datetime(-3),
			"notes": "Quarterly transfer to building maintenance reserve.",
		},
		{
			"from_fund": funds["General"],
			"to_fund": funds["Benevolence"],
			"amount": 200,
			"date": _near_datetime(-7),
			"notes": "Monthly benevolence fund allocation.",
		},
	]
	for xfer in transfers:
		existing = frappe.db.exists(
			"Cit Fund Transfer",
			{
				"from_fund": xfer["from_fund"],
				"to_fund": xfer["to_fund"],
				"date": xfer["date"],
			},
		)
		if existing:
			continue
		doc = frappe.get_doc({"doctype": "Cit Fund Transfer", **xfer})
		doc.insert(ignore_permissions=True)


# ---------------------------------------------------------------------------
# Prayers
# ---------------------------------------------------------------------------


def _create_prayers(people):
	"""Create sample prayers with topics linking to existing Prayer Requests."""
	# Look up Prayer Request names by their unique attributes
	# type field stores hash names, so resolve first
	_prt = {t: _resolve_link("Cit Prayer Request Type", "type", t) for t in ("Health", "Salvation", "Praise")}
	pr_aquila = frappe.db.get_value(
		"Cit Prayer Request",
		{"requestor": people["Priscilla Pontus"], "type": _prt["Health"]},
		"name",
	)
	pr_onesimus = frappe.db.get_value(
		"Cit Prayer Request",
		{"requestor": people["Lydia Thyatira"], "type": _prt["Salvation"]},
		"name",
	)
	pr_praise = frappe.db.get_value(
		"Cit Prayer Request",
		{"requestor": people["Sarah Hebron"], "type": _prt["Praise"]},
		"name",
	)

	prayers = [
		{
			"person": people["Aquila Pontus"],
			"content": (
				"Heavenly Father, we come before You this Lord's Day morning with "
				"grateful hearts. We lift up those among us who are hurting, those "
				"facing illness, loss, and uncertainty. Grant them Your peace and "
				"healing. We pray for Onesimus, that You would draw him to Yourself. "
				"In Jesus' name, Amen."
			),
			"topics": [
				{
					"topic_type": "Cit Prayer Request",
					"topic": pr_aquila,
					"prayer": "Prayed for Pastor Aquila's recovery from knee surgery.",
				},
				{
					"topic_type": "Cit Prayer Request",
					"topic": pr_onesimus,
					"prayer": "Prayed for Onesimus' salvation.",
				},
			],
		},
		{
			"person": people["Abraham Hebron"],
			"content": (
				"Lord, we gather midweek to seek Your face. We thank You for "
				"answered prayers, for the safe arrival of Abraham and Sarah's grandson. "
				"We ask for Your guidance as our church considers the building "
				"expansion project. Give wisdom to the committee and provide the "
				"resources according to Your will. Amen."
			),
			"topics": [
				{
					"topic_type": "Cit Prayer Request",
					"topic": pr_praise,
					"prayer": "Gave thanks for the answered prayer of a healthy grandson.",
				},
			],
		},
	]

	for pr in prayers:
		existing = frappe.db.exists(
			"Cit Prayer",
			{
				"person": pr["person"],
			},
		)
		if existing:
			continue

		# Filter out topics where the Prayer Request wasn't found
		topics = [t for t in pr.pop("topics") if t.get("topic")]

		doc = frappe.get_doc(
			{
				"doctype": "Cit Prayer",
				"topics": topics,
				**pr,
			}
		)
		doc.insert(ignore_permissions=True)


# ---------------------------------------------------------------------------
# Songs
# ---------------------------------------------------------------------------


def _create_songs():
	"""Create sample songs with lyric slides."""
	songs = [
		{
			"title": "Amazing Grace",
			"ccli": "4755360",
			"default_key": "G",
			"tempo": 72,
			"arrangements": [
				{
					"arrangement_name": "Congregational",
					"song_key": "G",
					"tempo": 72,
					"chordpro": (
						"{title: Amazing Grace}\n"
						"[G]Amazing [G7]grace! How [C]sweet the [G]sound\n"
						"That saved a wretch like [D]me!\n"
						"I [G]once was lost, but [G7]now am [C]found;\n"
						"Was [G]blind, but [D]now I [G]see."
					),
				},
				{
					"arrangement_name": "Acoustic",
					"song_key": "D",
					"tempo": 66,
					"notes": "Guitar and voice only.",
				},
			],
			"media": [
				{
					"media_type": "Video",
					"label": "Congregational singing",
					"url": "https://lets.church/media/sample-amazing-grace",
					"arrangement": "Congregational",
				},
			],
			"slides": [
				{
					"content": "<p>Amazing grace! How sweet the sound<br>That saved a wretch like me!<br>I once was lost, but now am found;<br>Was blind, but now I see.</p>"
				},
				{
					"content": "<p>'Twas grace that taught my heart to fear,<br>And grace my fears relieved;<br>How precious did that grace appear<br>The hour I first believed.</p>"
				},
				{
					"content": "<p>Through many dangers, toils, and snares,<br>I have already come;<br>'Tis grace hath brought me safe thus far,<br>And grace will lead me home.</p>"
				},
			],
		},
		{
			"title": "How Great Thou Art",
			"ccli": "14181",
			"slides": [
				{
					"content": "<p>O Lord my God, when I in awesome wonder<br>Consider all the worlds Thy hands have made,<br>I see the stars, I hear the rolling thunder,<br>Thy power throughout the universe displayed.</p>"
				},
				{
					"content": "<p>Then sings my soul, my Saviour God, to Thee:<br>How great Thou art! How great Thou art!<br>Then sings my soul, my Saviour God, to Thee:<br>How great Thou art! How great Thou art!</p>"
				},
			],
		},
		{
			"title": "Holy, Holy, Holy",
			"ccli": "1156",
			"slides": [
				{
					"content": "<p>Holy, holy, holy! Lord God Almighty!<br>Early in the morning our song shall rise to Thee;<br>Holy, holy, holy, merciful and mighty!<br>God in three Persons, blessed Trinity!</p>"
				},
				{
					"content": "<p>Holy, holy, holy! All the saints adore Thee,<br>Casting down their golden crowns around the glassy sea;<br>Cherubim and seraphim falling down before Thee,<br>Who wert, and art, and evermore shalt be.</p>"
				},
			],
		},
	]
	for song in songs:
		existing = frappe.db.exists("Cit Song", {"title": song["title"]})
		if existing:
			continue
		doc = frappe.get_doc({"doctype": "Cit Song", **song})
		doc.insert(ignore_permissions=True)


# ---------------------------------------------------------------------------
# Locations
# ---------------------------------------------------------------------------

_LOCATIONS = [
	# (name, parent_key, is_group)
	("Main Campus", None, True),
	("Sanctuary", "Main Campus", False),
	("Fellowship Hall", "Main Campus", False),
	("Kitchen", "Main Campus", False),
	("Parking Lot", "Main Campus", False),
]


def _create_locations():
	"""Create sample locations in tree order. Returns dict mapping label → name."""
	refs = {}
	for label, parent_key, is_group in _LOCATIONS:
		existing = frappe.db.get_value("Cit Location", {"location_name": label}, "name")
		if existing:
			refs[label] = existing
			continue
		doc = frappe.get_doc(
			{
				"doctype": "Cit Location",
				"location_name": label,
				"is_group": 1 if is_group else 0,
				"parent_location": refs.get(parent_key),
			}
		)
		doc.insert(ignore_permissions=True)
		refs[label] = doc.name
	return refs


# ---------------------------------------------------------------------------
# Church Assets
# ---------------------------------------------------------------------------


def _create_church_assets(locations):
	"""Create sample church assets linked to locations."""
	assets = [
		{
			"title": "Yamaha Grand Piano",
			"acquisition_date": "2010-03-15",
			"location": locations.get("Sanctuary"),
			"notes": "<p>Yamaha C3X grand piano. Tuned twice yearly by Davidson Piano Services.</p>",
		},
		{
			"title": "Epson Projector",
			"acquisition_date": "2020-08-10",
			"location": locations.get("Fellowship Hall"),
			"is_bookable": 1,
			"notes": "<p>Epson PowerLite projector used for presentations and movie nights.</p>",
		},
		{
			"title": "Commercial Refrigerator",
			"acquisition_date": "2015-01-20",
			"location": locations.get("Kitchen"),
			"notes": "<p>True brand two-door commercial refrigerator for church dinners and events.</p>",
		},
		{
			"title": "15-Passenger Van",
			"acquisition_date": "2018-06-01",
			"location": locations.get("Parking Lot"),
			"notes": "<p>Ford Transit 15-passenger van used for youth trips and senior outings.</p>",
		},
	]
	for asset in assets:
		existing = frappe.db.exists("Cit Asset", {"title": asset["title"]})
		if existing:
			continue
		doc = frappe.get_doc({"doctype": "Cit Asset", **asset})
		doc.insert(ignore_permissions=True)


def _create_equipment_loan(people):
	"""The projector is out on loan: an approved booking of equipment only, already checked out."""
	purpose = "Youth movie night at the Pontus home"
	if frappe.db.exists("Cit Room Booking", {"purpose": purpose}):
		return
	frappe.get_doc(
		{
			"doctype": "Cit Room Booking",
			"requester": people["Priscilla Pontus"],
			"purpose": purpose,
			"assets": [{"asset": frappe.db.get_value("Cit Asset", {"title": "Epson Projector"}, "name")}],
			"start_datetime": _near_datetime(-1, "17:00:00"),
			"end_datetime": _near_datetime(2, "12:00:00"),
			"status": "Approved",
			"checked_out_on": _near_datetime(-1, "16:30:00"),
		}
	).insert(ignore_permissions=True)


# ---------------------------------------------------------------------------
# Church Tasks (tree structure)
# ---------------------------------------------------------------------------


def _create_church_tasks(people):
	"""Create sample church tasks with hierarchy, and an open work order for the van."""
	# Parent task (is_group)
	parent_title = "Prepare for Upcoming Service"
	parent_name = frappe.db.get_value(
		"Cit Task",
		{"title": parent_title},
		"name",
	)
	if not parent_name:
		parent_doc = frappe.get_doc(
			{
				"doctype": "Cit Task",
				"title": parent_title,
				"status": "In Progress",
				"due_date": _near_datetime(7),
				"is_group": 1,
				"notes": "<p>Everything that needs to be done before next week's service.</p>",
			}
		)
		parent_doc.insert(ignore_permissions=True)
		parent_name = parent_doc.name

	# Sub-tasks
	sub_tasks = [
		{
			"title": "Set up candles and holders",
			"status": "Assigned",
			"due_date": _near_datetime(6, "17:00:00"),
			"notes": "<p>Place candles and drip guards on every pew. Extra supplies are in the storage closet.</p>",
		},
		{
			"title": "Prepare song slides",
			"status": "In Progress",
			"due_date": _near_datetime(5, "12:00:00"),
			"notes": "<p>Create presentation slides for Silent Night, O Holy Night, and Joy to the World.</p>",
		},
	]
	for task in sub_tasks:
		existing = frappe.db.exists(
			"Cit Task",
			{
				"title": task["title"],
			},
		)
		if existing:
			continue
		doc = frappe.get_doc(
			{
				"doctype": "Cit Task",
				"parent_task": parent_name,
				**task,
			}
		)
		doc.insert(ignore_permissions=True)

	# Standalone tasks
	standalone_tasks = [
		{
			"title": "Fix Fellowship Hall sink",
			"status": "In Progress",
			"due_date": _near_datetime(3),
			"notes": "<p>The faucet in the Fellowship Hall kitchen is leaking. Parts have been ordered from the hardware store.</p>",
		},
		{
			"title": "Order new hymnals",
			"status": "Open",
			"due_date": _near_datetime(30),
			"notes": "<p>We need 25 additional hymnals for the new pew section. Get quotes from at least two suppliers.</p>",
		},
		{
			"title": "Replace worn tires on the van",
			"task_type": "Work Order",
			"status": "Open",
			"asset": frappe.db.get_value("Cit Asset", {"title": "15-Passenger Van"}, "name"),
			"requester": people["Boaz Bethlehem"],
			"due_date": _near_datetime(10),
			"notes": "<p>The front tires are below the safe tread depth. Replace them before the next youth trip.</p>",
		},
	]
	for task in standalone_tasks:
		existing = frappe.db.exists(
			"Cit Task",
			{
				"title": task["title"],
			},
		)
		if existing:
			continue
		doc = frappe.get_doc({"doctype": "Cit Task", **task})
		doc.insert(ignore_permissions=True)


# ---------------------------------------------------------------------------
# Assignments
# ---------------------------------------------------------------------------


def _create_assignments(people):
	"""Assign sample records to Sarah and to whoever loads the sample data, so the
	Summary's "My Assignments" list has something in it. Deleting a record
	deletes its assignments."""
	assignments = [
		(
			"Cit Alms Request",
			{"recipient": people["Onesimus Colossae"], "status": "Pending"},
			"Review Onesimus' request for help with his electric bill.",
			"High",
			1,
		),
		(
			"Cit Person",
			{"name": people["Onesimus Colossae"]},
			"Invite Onesimus to lunch after Sunday service.",
			"Medium",
			3,
		),
		(
			"Cit Prayer Request",
			{"title": "Ruth's Medical Tests"},
			"Call Ruth to ask how her medical tests went.",
			"Medium",
			4,
		),
		(
			"Cit Task",
			{"title": "Set up candles and holders"},
			"Set up candles before the service.",
			"Low",
			6,
		),
		(
			"Cit Event",
			{"event_name": "Church Picnic"},
			"Confirm the volunteers for the Church Picnic.",
			"Medium",
			7,
		),
	]
	users = {_CHURCH_MANAGER_EMAIL, frappe.session.user}
	for doctype, filters, description, priority, day_offset in assignments:
		name = frappe.get_last_doc(doctype, filters=filters).name
		for user in users:
			assignment = {"reference_type": doctype, "reference_name": name, "allocated_to": user}
			_insert_if_missing(
				"ToDo",
				assignment,
				**assignment,
				description=description,
				priority=priority,
				date=_near_date(day_offset),
			)


def _create_vendors(expense_types):
	"""Create sample vendors used for church expenses."""
	vendors = [
		{
			"vendor_name": "Siloam Power & Water",
			"is_business": 1,
			"default_expense_type": expense_types.get("Utilities"),
			"email": "billing@siloam.example.com",
			"phone": "+1 202-555-1010",
			"notes": "Monthly electricity and water service (John 9:7).",
		},
		{
			"vendor_name": "Baruch Print & Mail",
			"is_business": 1,
			"default_expense_type": expense_types.get("Office Supplies"),
			"email": "orders@baruchprint.example.com",
			"phone": "+1 202-555-1020",
			"notes": "Bulletins, mailers and office supplies, written as carefully as a scroll (Jeremiah 36:4).",
		},
		{
			"vendor_name": "Bezalel Building Services",
			"is_business": 1,
			"default_expense_type": expense_types.get("Maintenance"),
			"email": "service@bezalel.example.com",
			"phone": "+1 202-555-1030",
			"notes": "HVAC and general building maintenance, with skill in every craft (Exodus 31:3).",
		},
	]
	for v in vendors:
		_insert_if_missing("Cit Vendor", {"vendor_name": v["vendor_name"]}, **v)


def _create_meeting_minutes(people):
	"""Create a sample church council minutes record with attendees."""
	if frappe.db.exists("Cit Meeting Minutes", {"title": "Church Council Meeting"}):
		return
	attendees = []
	for key, role in (
		("Aquila Pontus", "Pastor"),
		("Abraham Hebron", "Elder"),
		("Boaz Bethlehem", "Deacon"),
		("Naomi Bethlehem", "Secretary"),
	):
		if people.get(key):
			attendees.append({"person": people[key], "role": role})
	frappe.get_doc(
		{
			"doctype": "Cit Meeting Minutes",
			"title": "Church Council Meeting",
			"meeting_date": _near_date(-5),
			"status": "Approved",
			"recorded_by": people.get("Naomi Bethlehem"),
			"approved_on": _near_date(-3),
			"attendees": attendees,
			"minutes": (
				"<h3>Agenda</h3>"
				"<ol><li>Opening prayer</li><li>Treasurer's report</li>"
				"<li>Benevolence requests</li><li>Church discipline</li><li>Upcoming events</li></ol>"
				"<h3>Decisions</h3>"
				"<p>Approved Lydia's benevolence request for her van repair. "
				"Scheduled the annual church picnic for next month.</p>"
				"<p>Simon Magus offered money for the gift of God and did not repent when the "
				"elders went to him (Acts 8:18 to 23). Following Matthew 18:15 to 17, the church "
				"removed him from membership. We keep praying for him and will welcome him back "
				"when he repents.</p>"
			),
		}
	).insert(ignore_permissions=True)


# ---------------------------------------------------------------------------
# Website and media
# ---------------------------------------------------------------------------

_LIVE_STREAM_URL = "https://lets.church/media/sample-live-stream"
_MEMBERS_PAGE = "members-corner"


def _create_bulletin():
	"""A published bulletin for Sunday Worship that shares its announcements on /announcements."""
	event = frappe.db.get_value("Cit Event", {"event_name": "Sunday Worship"}, "name")
	if frappe.db.exists("Cit Bulletin", {"event": event}):
		return
	frappe.get_doc(
		{
			"doctype": "Cit Bulletin",
			"event": event,
			"publish": 1,
			"share_announcements": 1,
			"welcome": (
				"<p>Welcome! Like the disciples at Antioch, we are glad to be called Christians (Acts 11:26). "
				"If this is your first visit, please fill in a connection card.</p>"
			),
			"announcements": (
				"<ul>"
				"<li>Family Camp sign-ups close in two weeks. Use the code FAMILY10 for a family discount.</li>"
				"<li>The Rise Up and Build campaign for a new roof has started (Nehemiah 2:18). "
				"Pledge cards are at the welcome desk.</li>"
				"<li>The next membership class starts soon. Tell us on the Membership Class Interest form.</li>"
				"</ul>"
			),
		}
	).insert(ignore_permissions=True)


def _refuse_beside_the_earlier_sample_data():
	"""Refuse to load while the earlier sample data is here, because its loans and logins clash with these."""
	if frappe.db.exists("User", {"name": ["in", _EARLIER_LOGINS]}):
		frappe.throw(
			_(
				"This site still has the earlier sample data. Click Delete All Data on the Sample Data page "
				"first, then create the sample data again."
			)
		)


def _name_the_church():
	"""Name the starter church after the church at Antioch, and keep a name that the church gave itself."""
	church = get_root_church()
	if _get_church_names(church) == _STARTER_CHURCH and not _is_taken(_SAMPLE_CHURCH):
		_rename_church(church, _SAMPLE_CHURCH)


def _restore_church_name():
	"""Give the starter church its name back, unless the church renamed it since the sample data did."""
	church = get_root_church()
	if _get_church_names(church) == _SAMPLE_CHURCH and not _is_taken(_STARTER_CHURCH):
		_rename_church(church, _STARTER_CHURCH)


def _is_taken(names):
	"""Whether a church already has the name or the abbreviation of *names*."""
	church_name, abbreviation = names
	return bool(
		frappe.db.exists("Cit Church", {"church_name": church_name})
		or frappe.db.exists("Cit Church", {"abbreviation": abbreviation})
	)


def _delete_sample_addresses():
	"""Delete the sample homes. Address is shared with the church and other records, so only these go."""
	_delete_docs("Address", {"address_title": ["in", [*_HOME_ADDRESSES, *_EARLIER_HOME_ADDRESSES]]})


def _get_church_names(church):
	"""(church name, abbreviation) of *church*."""
	return tuple(frappe.db.get_value("Cit Church", church, ["church_name", "abbreviation"]))


def _rename_church(church, names):
	"""Give *church* the name and abbreviation *names*, without a save, so a delete can put the old ones back."""
	church_name, abbreviation = names
	frappe.db.set_value(
		"Cit Church",
		church,
		{"church_name": church_name, "abbreviation": abbreviation},
		update_modified=False,
	)
	frappe.clear_document_cache("Cit Church", church)
	# Every cached page shows the church name in its navbar.
	clear_website_cache()


def _set_live_stream():
	"""Give the church a live stream link when it has none, so the streamed Sunday Worship shows Watch Live."""
	church = get_root_church()
	if not frappe.db.get_value("Cit Church", church, "live_stream_url"):
		frappe.db.set_value("Cit Church", church, "live_stream_url", _LIVE_STREAM_URL, update_modified=False)
		frappe.clear_document_cache("Cit Church", church)


def _clear_live_stream():
	"""Take the sample link off the church, and leave a link the church set itself."""
	church = get_root_church()
	if frappe.db.get_value("Cit Church", church, "live_stream_url") == _LIVE_STREAM_URL:
		frappe.db.set_value("Cit Church", church, "live_stream_url", None, update_modified=False)
		frappe.clear_document_cache("Cit Church", church)


def _create_members_page():
	"""An unpublished Web Page that only signed-in members open. Publishing it adds it to the website menu."""
	if frappe.db.exists("Web Page", {"route": _MEMBERS_PAGE}):
		return
	frappe.get_doc(
		{
			"doctype": "Web Page",
			"title": "Members' Corner",
			"route": _MEMBERS_PAGE,
			"published": 0,
			"members_only": 1,
			# Frappe's defaults drop the page container and the title.
			"full_width": 0,
			"show_title": 1,
			"content_type": "Rich Text",
			"main_section": (
				"<p><em>A sample page that only signed-in members can open. Tick Published to put it on "
				"the website and in the menu.</em></p>"
				"<p>News for members: the annual business meeting is next month.</p>"
			),
		}
	).insert(ignore_permissions=True)


def _delete_members_page():
	"""Delete the members page, which takes its menu link with it, and the two saves of Website Settings."""
	created = frappe.db.get_value("Web Page", {"route": _MEMBERS_PAGE}, "creation")
	if not created:
		return
	_delete_docs("Web Page", {"route": _MEMBERS_PAGE})
	frappe.db.delete(
		"Version",
		{
			"ref_doctype": "Website Settings",
			"creation": [">=", created],
			"data": ["like", f'%"/{_MEMBERS_PAGE}"%'],
		},
	)


def _create_sermon_handout():
	"""A fill-in-the-blanks handout: each [bracketed phrase] prints as a blank. Returns its name."""
	title = "The Good Shepherd"
	return _insert_if_missing(
		"Cit Sermon Handout",
		{"title": title},
		title=title,
		content=(
			"<h3>The Good Shepherd (Psalm 23)</h3>"
			"<ol>"
			"<li>The Lord is my [shepherd]; I shall not [want] (v. 1).</li>"
			"<li>He leads me beside still [waters] and restores my [soul] (vv. 2 to 3).</li>"
			"<li>Even in the valley I will fear no [evil], for You are [with me] (v. 4).</li>"
			"</ol>"
		),
	)


def _create_sermon_series(people):
	"""Create a sample sermon series. Returns dict mapping title → name."""
	refs = {}
	series = [
		{
			"series_name": "Foundations of Faith",
			"speaker": people.get("Aquila Pontus"),
			"start_date": _near_date(-30),
			"end_date": _near_date(14),
			"publish": 1,
			"description": (
				"<p>A journey through the bedrock truths of the Christian life: "
				"who God is, how He shepherds us, and how we walk by faith in "
				"response.</p>"
			),
		},
	]
	for s in series:
		name = _insert_if_missing("Cit Sermon Series", {"series_name": s["series_name"]}, **s)
		refs[s["series_name"]] = name
	return refs


def _create_rooms(locations):
	"""Create sample bookable rooms. Returns dict mapping room_name → name."""
	refs = {}
	rooms = [
		{
			"room_name": "Solomon's Porch",
			"location": locations.get("Sanctuary"),
			"capacity": 300,
			"is_bookable": 1,
			"requires_approval": 1,
			"approvers": [{"user": _CHURCH_MANAGER_EMAIL}],
			"description": "The main worship space, named for where the first believers met (Acts 5:12).",
		},
		{
			"room_name": "Upper Room",
			"location": locations.get("Fellowship Hall"),
			"capacity": 120,
			"is_bookable": 1,
			"description": "Multi-purpose hall for meals and gatherings (Mark 14:15).",
			"setups": [
				{"setup_name": "Banquet", "capacity": 100, "description": "Round tables of eight."},
				{"setup_name": "Theatre", "capacity": 120, "description": "Rows of chairs facing the stage."},
			],
		},
		{
			"room_name": "Hall of Tyrannus",
			"location": locations.get("Fellowship Hall"),
			"capacity": 20,
			"is_bookable": 1,
			"requires_approval": 1,
			"description": "Meeting room for committees and small groups (Acts 19:9).",
		},
	]
	for r in rooms:
		name = _insert_if_missing("Cit Room", {"room_name": r["room_name"]}, **r)
		refs[r["room_name"]] = name
	return refs


def _create_room_bookings(rooms, people):
	"""Create sample room bookings (each in a different room to avoid conflicts)."""
	an_event = frappe.db.get_value("Cit Event", {}, "name")
	bookings = [
		{
			"room": rooms.get("Hall of Tyrannus"),
			"requester": people.get("Naomi Bethlehem"),
			"purpose": "Deacons' monthly meeting",
			"start_datetime": _near_datetime(3, "18:00:00"),
			"end_datetime": _near_datetime(3, "19:30:00"),
			"status": "Approved",
		},
		{
			"room": rooms.get("Upper Room"),
			"requester": people.get("Ruth Bethlehem"),
			"purpose": "Women's ministry luncheon",
			"setup": "Banquet",
			"start_datetime": _near_datetime(6, "11:30:00"),
			"end_datetime": _near_datetime(6, "14:00:00"),
			"status": "Requested",
		},
		{
			"room": rooms.get("Solomon's Porch"),
			"requester": people.get("Aquila Pontus"),
			"purpose": "Special prayer service",
			"start_datetime": _near_datetime(10, "19:00:00"),
			"end_datetime": _near_datetime(10, "20:30:00"),
			# Waits for Sarah, the room's approver.
			"status": "Requested",
			"event": an_event,
		},
		{
			# The demo portal login shows this request on its Room Requests page.
			# Sarah approves this room, so the request waits for a sample login.
			"room": rooms.get("Solomon's Porch"),
			"requester": people.get("Demo User"),
			"purpose": "Practice for the youth music night",
			"start_datetime": _near_datetime(9, "18:30:00"),
			"end_datetime": _near_datetime(9, "19:30:00"),
			"status": "Requested",
			"owner": _DEMO_EMAIL,
		},
	]
	for b in bookings:
		if not b.get("room") or not b.get("requester"):
			continue
		if frappe.db.exists("Cit Room Booking", {"room": b["room"], "start_datetime": b["start_datetime"]}):
			continue
		owner = b.pop("owner", None)
		doc = frappe.get_doc({"doctype": "Cit Room Booking", **b}).insert(ignore_permissions=True)
		if owner and frappe.db.exists("User", owner):
			# A member reads only the room requests they made.
			doc.db_set("owner", owner, update_modified=False)


# ---------------------------------------------------------------------------
# Follow-up, notes, consent and connection cards
# ---------------------------------------------------------------------------

_NEWCOMER_WORKFLOW = "Newcomer Follow-up"
_NEWCOMERS_CLASS = "Newcomers Class"


def _create_follow_up(people):
	"""A newcomer workflow that starts on a first check-in or a connection card, with a card part way along."""
	workflow = _insert_if_missing(
		"Cit Follow-up Workflow",
		{"workflow_name": _NEWCOMER_WORKFLOW},
		workflow_name=_NEWCOMER_WORKFLOW,
		description="Welcome someone new and help them find their place.",
		steps=[
			{"step": "Welcome Call", "assign_to": _CHURCH_MANAGER_EMAIL, "due_in_days": 2},
			{"step": "Coffee Invitation", "assign_to": "boaz.bethlehem@example.com", "due_in_days": 7},
			{"step": "Connect to a Group", "due_in_days": 14},
		],
		triggers=[{"trigger": "First Check-In"}, {"trigger": "Connection Card"}],
		actions=[
			{
				"run_on": "Step Reached",
				"step": "Connect to a Group",
				"action": "Add to Group",
				"group": frappe.db.get_value("Cit Group", {"group_name": _NEWCOMERS_CLASS}, "name"),
			}
		],
	)

	card = frappe.get_doc(
		"Cit Follow-up Card",
		add_card(people["Onesimus Colossae"], workflow, reason="Has been coming for a month"),
	)
	if card.step == "Welcome Call":
		card.step = "Coffee Invitation"
		card.save(ignore_permissions=True)


_PERSON_NOTES = [
	# (person, category, contact, alert, pinned, note)
	(
		"Aquila Pontus",
		GENERAL,
		"Call",
		0,
		0,
		"Called to thank him for leading the men's breakfast. He would like to start a Tuesday study.",
	),
	(
		"Naomi Bethlehem",
		PASTORAL_CARE,
		"Visit",
		0,
		1,
		"Visited after her sister's memorial. Still grieving; plans to join the grief support group.",
	),
	("Thomas Didymus", GENERAL, None, 1, 0, "Hard of hearing. Face him when you speak."),
	("Lydia Thyatira", GENERAL, None, 0, 1, "Prefers a text message to a phone call."),
	(
		"Simon Magus",
		PASTORAL_CARE,
		"Visit",
		0,
		1,
		"Offered the elders money for the power to give the Holy Spirit by laying on hands (Acts 8:18 to 19). "
		"Told to repent, he asked us to pray for him instead (Acts 8:22 to 24). Removed from membership. "
		"Keep praying for him, and welcome him back when he repents.",
	),
]


def _create_person_notes(people):
	for person, category, contact, alert, pinned, note in _PERSON_NOTES:
		_insert_if_missing(
			"Cit Person Note",
			{"person": people[person], "category": category},
			person=people[person],
			category=category,
			contact_method=contact,
			is_alert=alert,
			is_pinned=pinned,
			note=note,
		)


def _create_consents(people):
	"""One person who asked for no email, and one who agreed to Church News on a paper card."""
	for person, purpose, status, method in (
		("Lydia Thyatira", None, WITHDRAWN, "Verbal"),
		("Barnabas Cyprus", CHURCH_NEWS, GIVEN, "Paper Form"),
	):
		_insert_if_missing(
			"Cit Communication Consent",
			{"person": people[person], "channel": EMAIL},
			person=people[person],
			channel=EMAIL,
			purpose=purpose,
			status=status,
			method=method,
		)


def _create_connection_cards(people):
	"""A new guest, a returning one already in the directory, and a robot's card that becomes Spam.

	Each card is processed here, since the job queued on insert runs only after a commit.
	"""
	onesimus = frappe.db.get_value(
		"Cit Person", people["Onesimus Colossae"], ["first_name", "last_name"], as_dict=True
	)
	cards = [
		{
			"first_name": "Cornelius",
			"last_name": "Caesarea",
			"email": "cornelius.caesarea@example.com",
			"visit": "First-Time Guest",
			"how_heard": "A friend invited me",
			"message": "My whole household would like to hear more (Acts 10:33).",
			"interests": [{"interest": "Join a group"}],
		},
		{
			**onesimus,
			"email": get_primary_email("Cit Person", people["Onesimus Colossae"]),
			"visit": "Returning Guest",
			"message": "Could someone tell me about baptism?",
			"interests": [{"interest": "Learn about baptism"}],
		},
		{
			"first_name": "Cheap",
			"last_name": "Offers",
			"email": "offers@example.com",
			"website": "https://example.com",
		},
	]
	for card in cards:
		if frappe.db.exists("Cit Connection Card", {"email": card["email"]}):
			continue
		interests = [
			row
			for row in card.get("interests", [])
			if frappe.db.exists("Cit Connection Card Interest", row["interest"])
		]
		doc = frappe.get_doc({"doctype": "Cit Connection Card", **card, "interests": interests})
		doc.insert(ignore_permissions=True)
		doc.process()


def _create_pathway():
	"""A pathway from a first visit to serving, each step a smart list of the sample people."""
	for _step, smart_list, filters in _PATHWAY_STEPS:
		_insert_if_missing(
			"Report",
			{"name": smart_list},
			report_name=smart_list,
			ref_doctype="Cit Person",
			report_type="Report Builder",
			is_standard="No",
			json=json.dumps(
				{
					"filters": filters,
					"fields": _SMART_LIST_FIELDS,
					"order_by": "`tabCit Person`.`full_name` asc",
				}
			),
		)
	_insert_if_missing(
		"Cit Pathway",
		{"pathway_name": _PATHWAY},
		pathway_name=_PATHWAY,
		description="From a first visit to serving on a team.",
		steps=[{"step": step, "smart_list": smart_list} for step, smart_list, _filters in _PATHWAY_STEPS],
	)
