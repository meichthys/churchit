# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The sample data loader behind the setup wizard opt-in and the Settings workspace link.

The loader inserts through the normal document API across nearly every module, so
these double as an integration check: a validation added anywhere that the sample
records violate surfaces here rather than on a new user's first install.
"""

from collections import deque
from unittest.mock import patch

import frappe
from frappe.desk.doctype.dashboard_chart import dashboard_chart
from frappe.desk.doctype.number_card.number_card import calculate_previous_result
from frappe.email.doctype.email_queue.email_queue import EmailQueue
from frappe.permissions import add_user_permission
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, background_jobs, get_first_day_of_week, getdate, today

from churchit.church_scope import is_feature_enabled
from churchit.cit_finances.doctype.cit_giving_statement.cit_giving_statement import generate_statements
from churchit.cit_payroll import access
from churchit.cit_people import household
from churchit.cit_people.dashboard_chart_source.life_events import life_events
from churchit.cit_people.doctype.cit_discipline_case.cit_discipline_case import REMOVED_FROM_MEMBERSHIP
from churchit.cit_people.doctype.cit_inactive_reason.cit_inactive_reason import REMOVED
from churchit.cit_people.member_access import is_portal_member
from churchit.cit_people.membership import CONTACT, INACTIVE
from churchit.cit_people.report.person_anniversaries_this_month import (
	person_anniversaries_this_month as anniversaries_this_month,
)
from churchit.cit_people.report.person_positions_ending_this_month import (
	person_positions_ending_this_month as positions_ending_this_month,
)
from churchit.dashboard import count_people
from churchit.patches.after_install import DEFAULT_CHURCH_ABBREVIATION, DEFAULT_CHURCH_NAME
from churchit.portal.home import get_home
from churchit.setup import sample_data
from churchit.tests.helpers import (
	RollbackEachTest,
	ensure_root_church,
	ensure_user,
	make_person,
	make_translation,
)
from churchit.tests.payroll_helpers import make_run, submit_run, type_amounts

# One or two doctypes per module, enough to prove each section of the loader ran.
SEEDED_DOCTYPES = (
	"Cit Person",
	"Cit Family",
	"Cit Missionary",
	"Cit Missionary Agency",
	"Cit Fund",
	"Cit Expense",
	"Cit Collection",
	"Cit Budget",
	"Cit Event",
	"Cit Group",
	"Cit Ministry",
	"Cit Prayer Request",
	"Cit Prayer",
	"Cit Bible Memory Item",
	"Cit Sermon",
	"Cit Belief",
	"Cit Location",
	"Cit Room",
	"Cit Asset",
	"Cit Task",
	"Cit Song",
	"Cit Meeting Minutes",
	"Cit Weekly Metrics",
	"Cit Pledge Campaign",
	"Cit Pledge",
	"Cit Question Set",
	"Cit Form Response",
	"Cit Event Sign-Up",
	"Cit Group Join Request",
	"Cit Pickup Restriction",
	"Cit Background Check",
	"Cit Sermon Handout",
	"Cit Bulletin",
	"Cit Payroll Employer",
	"Cit Payroll Worker",
	"Cit Pay Run",
	"Cit Pay Slip",
	"Cit Payroll Due Item",
)


def counts():
	return {doctype: frappe.db.count(doctype) for doctype in SEEDED_DOCTYPES}


def get_database_state() -> dict:
	"""Every table's row count, the Series counters, the Singles values and the default Church."""
	church = frappe.db.get_value("Cit Church", ensure_root_church(), "*", as_dict=True)
	return {
		"rows": {
			table: frappe.db.sql(f"select count(*) from `{table}`")[0][0]
			for table in frappe.db.get_tables(cached=False)
		},
		"series": dict(frappe.db.sql("select name, current from tabSeries")),
		"singles": {
			(doctype, field): value
			for doctype, field, value in frappe.db.sql("select doctype, field, value from tabSingles")
			if field not in ("modified", "modified_by")
		},
		"church": {key: value for key, value in church.items() if key not in ("modified", "modified_by")},
	}


def get_changes(before: dict, after: dict) -> dict:
	return {
		key: (before.get(key), after.get(key))
		for key in before.keys() | after.keys()
		if before.get(key) != after.get(key)
	}


def add_outgoing_email_account():
	# A run commits, so an earlier run on this site may have left the account.
	if frappe.db.exists("Email Account", "_Test Sample Data Outgoing"):
		return

	frappe.get_doc(
		{
			"doctype": "Email Account",
			"email_account_name": "_Test Sample Data Outgoing",
			"email_id": "_test_sample_outgoing@example.com",
			"enable_outgoing": 1,
			"default_outgoing": 1,
			"smtp_server": "localhost",
			"no_smtp_authentication": 1,
		}
	).insert(ignore_permissions=True)


class QueuedJobs:
	"""Holds what `frappe.enqueue` queues, to run it the way a worker does after a commit.

	In a test, enqueue pushes a job to the real queue at once, where a worker runs it
	against the committed database, and a job queued after commit never runs at all.
	"""

	enqueue_now = staticmethod(background_jobs.enqueue)

	def __init__(self):
		self.jobs = deque()

	@classmethod
	def start(cls, case) -> "QueuedJobs":
		"""Hold the jobs queued while the test class *case* runs."""
		jobs = cls()
		for target in ("frappe.enqueue", "frappe.utils.background_jobs.enqueue"):
			enqueue = patch(target, jobs.enqueue)
			enqueue.start()
			case.addClassCleanup(enqueue.stop)
		return jobs

	def enqueue(self, method, **kwargs):
		if kwargs.get("now"):
			return self.enqueue_now(method, **kwargs)
		self.jobs.append((method, kwargs))

	def run(self):
		"""Stand in for a commit: its callbacks, then every queued job, and the jobs those queue."""
		frappe.db.after_commit.run()
		while self.jobs:
			method, kwargs = self.jobs.popleft()
			self.enqueue_now(method, **{**kwargs, "now": True})


class TestSampleDataLoader(FrappeTestCase):
	"""Loaded once for the class: the test transaction spans every method here."""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		# A new site has no translation until the setup wizard adds the ones the church picks.
		translation = make_translation(cls, "_TSD", [("JHN", 3, 16, "For God so loved the world.")])
		frappe.db.set_value("Cit Church", ensure_root_church(), "default_bible_translation", translation)
		# A test site may still hold the earlier sample data, which the load refuses.
		cls.jobs = QueuedJobs.start(cls)
		sample_data.delete_sample_data()
		cls.jobs.run()
		sample_data.create_sample_data()

	def test_seeds_every_module(self):
		empty = [doctype for doctype in SEEDED_DOCTYPES if not frappe.db.count(doctype)]
		self.assertEqual(empty, [], "loader produced no records for these doctypes")

	def test_a_renamed_church_still_loads(self):
		"""The church renames the starter church first thing; create and delete find the root church, not a name."""
		root = ensure_root_church()
		old_name = frappe.db.get_value("Cit Church", root, "church_name")
		frappe.db.set_value("Cit Church", root, "church_name", "_Test Renamed Church")
		self.addCleanup(frappe.db.set_value, "Cit Church", root, "church_name", old_name)

		self.assertEqual(sample_data.get_root_church(), root)
		sample_data.create_sample_data()
		self.assertEqual(frappe.db.get_value("Cit Church", root, "church_name"), "_Test Renamed Church")
		self.assertEqual(frappe.db.count("Cit Payroll Employer"), 1)

	def test_the_starter_church_takes_a_name_from_the_bible_until_the_delete(self):
		root = self.use_the_starter_names()

		sample_data._name_the_church()
		self.assertEqual(sample_data._get_church_names(root), ("Church at Antioch", "ANTIOCH"))
		sample_data._restore_church_name()
		self.assertEqual(
			sample_data._get_church_names(root), (DEFAULT_CHURCH_NAME, DEFAULT_CHURCH_ABBREVIATION)
		)

	def test_the_delete_keeps_the_bible_name_when_a_branch_took_the_starter_abbreviation(self):
		"""Church names and abbreviations are unique, so the delete must not fail on a branch named Main Campus."""
		root = self.use_the_starter_names()
		sample_data._name_the_church()
		# A real branch needs multi-church, which stamps every record; the clash needs only a second row.
		frappe.get_doc(
			{
				"doctype": "Cit Church",
				"name": "_Test Main Campus",
				"church_name": "_Test Main Campus",
				"abbreviation": DEFAULT_CHURCH_ABBREVIATION,
				"parent_church": root,
			}
		).db_insert()

		sample_data._restore_church_name()
		self.assertEqual(sample_data._get_church_names(root), ("Church at Antioch", "ANTIOCH"))

	def use_the_starter_names(self):
		"""Give the root church its starting name and abbreviation until the test ends, and return it."""
		frappe.db.savepoint("starter_names")
		self.addCleanup(frappe.db.rollback, save_point="starter_names")
		self.addCleanup(frappe.clear_document_cache, "Cit Church")
		root = ensure_root_church()
		frappe.db.set_value(
			"Cit Church",
			root,
			{"church_name": DEFAULT_CHURCH_NAME, "abbreviation": DEFAULT_CHURCH_ABBREVIATION},
		)
		return root

	def test_one_member_was_removed_from_membership_by_a_discipline_case(self):
		"""The pastor opens Simon's case, and the Church Manager does not."""
		simon = frappe.db.get_value(
			"Cit Person",
			{"first_name": "Simon", "last_name": "Magus"},
			["name", "membership", "membership_status", "inactive_reason"],
			as_dict=True,
		)
		self.assertEqual(
			(simon.membership, simon.membership_status, simon.inactive_reason), (CONTACT, INACTIVE, REMOVED)
		)
		case = frappe.get_doc("Cit Discipline Case", {"person": simon.name})
		self.assertEqual((case.status, case.stage), (REMOVED_FROM_MEMBERSHIP, "Before the Church"))
		self.assertTrue(case.has_permission("read", user=sample_data._CHURCH_MEMBER_EMAIL))
		self.assertFalse(case.has_permission("read", user=sample_data._CHURCH_MANAGER_EMAIL))

	def test_delete_takes_what_the_earlier_sample_data_made(self):
		"""The earlier sample data made logins whose password is their email, homes and skills."""
		frappe.db.savepoint("earlier_sample_data")
		self.addCleanup(frappe.db.rollback, save_point="earlier_sample_data")
		email = sample_data._EARLIER_LOGINS[0]
		if not frappe.db.exists("User", email):
			frappe.get_doc(
				{"doctype": "User", "email": email, "first_name": "Mary", "send_welcome_email": 0}
			).insert(ignore_permissions=True)
		address = frappe.get_doc(
			{
				"doctype": "Address",
				"address_title": sample_data._EARLIER_HOME_ADDRESSES[0],
				"address_type": "Personal",
				"address_line1": "12 Oak Street",
				"city": "Springfield",
				"country": "United States",
			}
		).insert(ignore_permissions=True)
		skill, description = sample_data._EARLIER_SKILLS[0]
		if not frappe.db.exists("Cit Skill", skill):
			frappe.get_doc(
				{"doctype": "Cit Skill", "skill_name": skill, "category": "Skill", "description": description}
			).insert(ignore_permissions=True)

		with patch.object(sample_data, "_CHURCH_MANAGER_EMAIL", "_test.nobody@example.com"):
			self.assertTrue(sample_data.get_status()["is_loaded"], "an earlier login is sample data")

		sample_data._delete_sample_users()
		sample_data._delete_sample_addresses()
		skills = next(
			filters for _submit, doctype, filters in sample_data._DELETE_STEPS if doctype == "Cit Skill"
		)
		sample_data._delete_docs("Cit Skill", skills)
		self.assertFalse(frappe.db.exists("User", email))
		self.assertFalse(frappe.db.exists("Address", address.name))
		self.assertFalse(frappe.db.exists("Cit Skill", skill))

	def test_create_refuses_while_the_earlier_sample_data_is_here(self):
		frappe.db.savepoint("earlier_login")
		self.addCleanup(frappe.db.rollback, save_point="earlier_login")
		email = sample_data._EARLIER_LOGINS[0]
		if not frappe.db.exists("User", email):
			frappe.get_doc(
				{"doctype": "User", "email": email, "first_name": "Mary", "send_welcome_email": 0}
			).insert(ignore_permissions=True)

		with self.assertRaisesRegex(frappe.ValidationError, "earlier sample data"):
			sample_data.create_sample_data()

	def test_create_says_one_message_only(self):
		frappe.clear_messages()
		frappe.msgprint("internal chatter")
		with patch.object(sample_data, "create_sample_data"):
			sample_data.create()
		messages = [message["message"] for message in frappe.get_message_log()]
		self.assertEqual(messages, ["Sample data has been created."])

	def test_running_twice_adds_nothing(self):
		"""The module docstring promises a second run is safe."""
		before = counts()
		sample_data.create_sample_data()
		self.assertEqual(counts(), before)

	def test_demo_passwords_are_set_on_every_run(self):
		"""Every login's password is the email, except demo@demo.com which the
		README advertises as Matthew10:8b."""
		from frappe.utils.password import check_password

		frappe.utils.password.update_password(sample_data._CHURCH_MANAGER_EMAIL, "something-else")
		frappe.utils.password.update_password(sample_data._DEMO_EMAIL, "something-else")
		sample_data.create_sample_data()
		self.assertEqual(
			check_password(sample_data._CHURCH_MANAGER_EMAIL, sample_data._CHURCH_MANAGER_EMAIL),
			sample_data._CHURCH_MANAGER_EMAIL,
		)
		self.assertEqual(
			check_password(sample_data._DEMO_EMAIL, sample_data._DEMO_PASSWORD),
			sample_data._DEMO_EMAIL,
		)

	def test_the_login_page_gets_the_demo_login_while_it_is_enabled(self):
		self.assertEqual(
			sample_data.get_demo_login(),
			{"email": sample_data._DEMO_EMAIL, "password": sample_data._DEMO_PASSWORD},
		)

	def test_the_login_page_gets_nothing_once_the_demo_login_is_disabled_or_gone(self):
		frappe.db.set_value("User", sample_data._DEMO_EMAIL, "enabled", 0)
		self.addCleanup(frappe.db.set_value, "User", sample_data._DEMO_EMAIL, "enabled", 1)
		self.assertEqual(sample_data.get_demo_login(), {})

		with patch.object(sample_data, "_DEMO_EMAIL", "_test-no-demo@example.com"):
			self.assertEqual(sample_data.get_demo_login(), {})

	def test_demo_logins_are_linked_to_their_person(self):
		for email, person, _role_profile in sample_data._SAMPLE_USERS:
			self.assertTrue(frappe.db.exists("User", email), f"{email} was not created")
			linked = frappe.db.get_value("Cit Person", {"user": email}, "full_name")
			self.assertEqual(linked, person, f"{email} is linked to the wrong Person")

	def test_demo_logins_cover_staff_a_leader_and_a_plain_member(self):
		"""The plain member shows the portal as members see it, since staff are System Users and Frappe hides
		its /me Portal link from them. The pastor's position gives him Discipline Cases in the desk."""
		types = {
			email: frappe.db.get_value("User", email, "user_type")
			for email, _person, _profile in sample_data._SAMPLE_USERS
		}
		self.assertEqual(types.pop(sample_data._DEMO_EMAIL), "Website User")
		self.assertEqual(set(types.values()), {"System User"})

		self.assertIn("Church Discipline", frappe.get_roles(sample_data._CHURCH_MEMBER_EMAIL))
		self.assertTrue(is_portal_member(sample_data._CHURCH_MEMBER_EMAIL))

	def test_the_member_has_giving_to_show_on_a_statement(self):
		person = frappe.db.get_value("Cit Person", {"user": sample_data._CHURCH_MEMBER_EMAIL}, "name")
		self.assertTrue(
			frappe.db.exists("Cit Donation", {"person": person, "parenttype": "Cit Collection"}),
			"the demo member needs gifts, or their statement renders empty",
		)

	def test_the_payroll_has_a_payment_to_make_and_a_payday_that_waits_for_hours(self):
		submitted = frappe.get_all("Cit Pay Run", {"docstatus": 1}, pluck="payday")
		self.assertTrue(submitted)
		self.assertLessEqual(max(submitted), getdate())
		self.assertEqual(set(frappe.get_all("Cit Payroll Due Item", pluck="docstatus")), {0, 1})

		draft = frappe.get_doc("Cit Pay Run", {"docstatus": 0})
		draft.run_method("onload")
		stops = [problem for problem in draft.get_onload().payroll["problems"] if problem["is_stop"]]
		self.assertEqual([stop["worker_name"] for stop in stops], [sample_data._HOURLY_WORKER])

	def test_someone_who_can_sign_in_is_the_treasurer(self):
		"""Turning payroll on gives the Treasurer the role that runs it."""
		self.assertTrue(any(holder["user"] for holder in access.get_holders("Treasurer")))

	def test_the_monthly_people_reports_always_have_a_row(self):
		"""Fixed dates left these empty for eleven months of the year."""
		for report in (anniversaries_this_month, positions_ending_this_month):
			_columns, rows = report.execute({})
			self.assertTrue(rows, f"{report.__name__} is empty after loading sample data")

	def test_a_group_is_public_so_the_portal_has_something_to_join(self):
		self.assertTrue(frappe.db.exists("Cit Group", {"public": 1, "show_in_portal": 1}))

	def test_the_members_page_waits_for_the_church_to_publish_it(self):
		sample_data._delete_members_page()
		sample_data._create_members_page()
		page = frappe.db.get_value(
			"Web Page", {"route": sample_data._MEMBERS_PAGE}, ["published", "members_only"]
		)
		self.assertEqual(page, (0, 1))

	def test_the_manager_and_the_loader_have_assignments(self):
		for user in (sample_data._CHURCH_MANAGER_EMAIL, frappe.session.user):
			self.assertTrue(frappe.db.exists("ToDo", {"allocated_to": user, "status": "Open"}), user)

	def test_the_yearly_cards_have_a_year_to_compare_with(self):
		"""Frappe shows a card's change only when records existed a year ago."""
		for card in ("Ministries", "Total Missionaries"):
			doc = frappe.get_doc("Number Card", card)
			self.assertTrue(calculate_previous_result(doc, doc.filters_json), card)

	def test_collections_are_submitted_so_funds_carry_a_balance(self):
		self.assertTrue(frappe.db.exists("Cit Collection", {"docstatus": 1}))
		self.assertTrue(any(frappe.get_all("Cit Fund", pluck="balance")))

	def test_both_members_cards_count_the_same_people(self):
		"""The Summary card counted every active person, Regular Attenders too."""
		people_card, summary_card = (
			count_people(frappe.db.get_value("Number Card", card, "filters_json"))["value"]
			for card in ("Members", "Total Members")
		)
		self.assertTrue(people_card)
		self.assertEqual(summary_card, people_card)

	def test_the_demo_login_lands_in_a_lived_in_portal(self):
		"""Every card on the member portal has something for the demo login to show."""
		demo = frappe.db.get_value("Cit Person", {"user": sample_data._DEMO_EMAIL}, "name")
		self.assertTrue(demo, "the demo login must be linked to a Person")
		checks = {
			"group membership": ("Cit Group Member", {"person": demo, "parenttype": "Cit Group"}),
			"past attendance": ("Cit Event Attendance", {"person": demo, "parenttype": "Cit Event"}),
			"check-in": ("Cit Event Check-In", {"person": demo}),
			"ministry team role": (
				"Cit Ministry Team Position Person",
				{"person": demo, "parenttype": "Cit Ministry Team Position"},
			),
			"prayer request": ("Cit Prayer Request", {"owner": sample_data._DEMO_EMAIL}),
			"Bible memory": ("Cit Bible Memory Item", {"user": sample_data._DEMO_EMAIL}),
			"pledge": ("Cit Pledge", {"person": demo}),
			"donation": ("Cit Donation", {"person": demo, "parenttype": "Cit Collection"}),
			"giving statement": ("Cit Giving Statement", {"person": demo}),
		}
		for label, (doctype, filters) in checks.items():
			self.assertTrue(frappe.db.exists(doctype, filters), f"demo login has no {label}")

	def test_the_portal_week_of_the_demo_login_and_the_member_is_not_empty(self):
		"""The portal opens on the member's week, which says "A quiet week" when nothing is in it."""
		for user in (sample_data._DEMO_EMAIL, sample_data._CHURCH_MEMBER_EMAIL):
			frappe.set_user(user)
			try:
				week = get_home()["week"]
			finally:
				frappe.set_user("Administrator")
			self.assertTrue(week, f"{user} has nothing this week")

	def test_the_demo_giving_statement_has_lines_from_its_collections(self):
		demo = frappe.db.get_value("Cit Person", {"user": sample_data._DEMO_EMAIL}, "name")
		statement = frappe.db.get_value(
			"Cit Giving Statement",
			{"person": demo, "from_date": "2025-01-01", "to_date": "2025-12-31"},
			"name",
		)
		self.assertTrue(statement)
		doc = frappe.get_doc("Cit Giving Statement", statement)
		self.assertTrue(doc.lines, "the 2025 statement has no donation lines")
		self.assertEqual(doc.total_amount, sum(line.amount for line in doc.lines))


class TestSampleDataRoundTrip(FrappeTestCase):
	"""A wipe, one load and one wipe for the whole class, then what the wipe had to leave behind.

	Its own class so the wipe does not strand the loader tests above.
	delete_sample_data() runs on unfiltered doctypes, so it clears every record of
	them on whatever site the suite runs against, not only the seeded ones. The
	first wipe makes the load start from nothing, as on a new site, even when the
	site already has sample data.

	The round trip is in setUpClass because a load and a wipe cost seconds each:
	one cycle, with what each test needs recorded on the way past, buys the same
	coverage as a cycle per test.
	"""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.jobs = QueuedJobs.start(cls)
		# With an outgoing account the load queues registrant emails; none is sent.
		send = patch.object(EmailQueue, "send")
		send.start()
		cls.addClassCleanup(send.stop)
		add_outgoing_email_account()

		sample_data.delete_sample_data()
		cls.jobs.run()
		cls.before = get_database_state()
		# A church's own record from before the load, which the delete takes with the rest of its doctype.
		cls.own_person = make_person("_Test Own Person").name

		frappe.clear_messages()
		cls.was_payroll_on = is_feature_enabled("enable_payroll")
		sample_data.create_sample_data()
		cls.is_payroll_on = is_feature_enabled("enable_payroll")
		cls.fund_warnings = [
			message["message"]
			for message in frappe.get_message_log()
			if message.get("title") == "Negative Fund Balance"
		]
		cls.negative_funds = frappe.get_all("Cit Fund", filters={"balance": ["<", 0]}, pluck="fund")
		cls.jobs.run()
		cls.queued_emails = frappe.db.count("Email Queue") - cls.before["rows"]["tabEmail Queue"]
		cls.check_in_cards = frappe.db.count("Cit Follow-up Card", {"source_type": "Cit Event Check-In"})
		sample_families = frappe.get_all(
			"Cit Family",
			{"family_name": ["in", [name for name, _members in sample_data._FAMILIES]]},
			pluck="name",
		)
		cls.spouse_roles = frappe.get_all(
			"Cit Family Members",
			filters={
				"parenttype": "Cit Family",
				"parent": ["in", sample_families],
				"member": ["in", frappe.get_all("Cit Person", {"spouse": ["is", "set"]}, pluck="name")],
			},
			pluck="household_role",
		)
		cls.charts_with_data = cls.get_charts_with_data()
		cls.this_week = frappe.get_all(
			"Cit Weekly Metrics",
			{"week_start": get_first_day_of_week(today())},
			["people_in_groups"],
		)
		cls.people_in_groups = frappe.db.count("Cit Person", {"group_count": [">", 0]})
		cls.hebron_salutation = household.salutation(
			frappe.db.get_value("Cit Family", {"family_name": "Hebron - Abraham"})
		)
		cls.home_addresses = frappe.get_all(
			"Address", {"address_title": ["in", list(sample_data._HOME_ADDRESSES)]}, pluck="name"
		)
		cls.linked_home_addresses = frappe.db.count(
			"Cit Postal Address", {"address": ["in", cls.home_addresses]}
		)
		generate_statements("2000-01-01", "2100-12-31")
		cls.statements = frappe.db.count("Cit Giving Statement")
		cls.draft_expense = bool(frappe.db.exists("Cit Expense", {"docstatus": 0}))
		cls.submitted_expense = bool(frappe.db.exists("Cit Expense", {"docstatus": 1}))
		cls.event_type = cls.add_records_a_user_would_make()
		# The first wipe took every record of these, so assignments on them are the sample's.
		cls.assignments = frappe.get_all(
			"ToDo",
			filters={
				"reference_type": [
					"in",
					["Cit Person", "Cit Alms Request", "Cit Prayer Request", "Cit Task", "Cit Event"],
				]
			},
			pluck="name",
		)

		sample_data.delete_sample_data()
		cls.jobs.run()
		cls.after = get_database_state()

	@classmethod
	def get_charts_with_data(cls) -> list[str]:
		charts = []
		for name in ("Members", "Baptisms by Year"):
			chart = frappe.get_doc("Dashboard Chart", name)
			data = life_events.get(
				filters=chart.filters_json, timespan=chart.timespan, time_interval=chart.time_interval
			)
			if any(data["datasets"][0]["values"]):
				charts.append(name)
		for name in ("Attendance by Week", "Giving by Week"):
			if any(dashboard_chart.get(chart_name=name, refresh=1)["datasets"][0]["values"]):
				charts.append(name)
		return charts

	@classmethod
	def add_records_a_user_would_make(cls):
		"""Records nothing seeds but that link to sample records, so the wipe has to take them too."""
		person = frappe.get_all("Cit Person", limit=1, pluck="name")[0]
		fund = frappe.get_all("Cit Fund", limit=1, pluck="name")[0]
		event = frappe.get_all("Cit Event", limit=1, pluck="name")[0]
		check_type = frappe.get_all("Cit Background Check Type", limit=1, pluck="name")[0]
		frappe.get_doc({"doctype": "Cit Bulletin", "event": event}).insert()
		frappe.get_doc(
			{"doctype": "Cit Online Donation", "person": person, "fund": fund, "amount": 5}
		).insert()
		frappe.get_doc(
			{
				"doctype": "Cit Background Check",
				"person": person,
				"check_type": check_type,
				"status": "Requested",
				"requested_on": frappe.utils.today(),
			}
		).insert()

		event_type = frappe.get_all("Cit Event Type", limit=1, pluck="name")[0]
		frappe.db.set_value("Cit Event Type", event_type, "template_event", event)
		cls.add_an_earlier_payday()
		return event_type

	@classmethod
	def add_an_earlier_payday(cls):
		"""A payday from before the sample's, typed after them, so it has a later number."""
		run = make_run(frappe.get_last_doc("Cit Payroll Employer"), str(add_days(today(), -120)))
		hourly = frappe.get_doc("Cit Payroll Worker", {"legal_name": sample_data._HOURLY_WORKER})
		type_amounts(run, hourly, ("Wages", "Pay", 100))
		submit_run(run)

	def test_both_spouses_of_a_sample_household_are_adults(self):
		"""Setting the primary contact before the spouse link made each wife an Other Adult."""
		self.assertEqual(len(self.spouse_roles), 2 * len(sample_data._SPOUSES))
		self.assertEqual(set(self.spouse_roles), {household.ADULT})
		self.assertEqual(self.hebron_salutation, "Abraham & Sarah Hebron")

	def test_the_people_and_summary_charts_have_data(self):
		"""Membership and baptism dates in 2015 and no Weekly Metrics left these charts empty."""
		self.assertEqual(
			self.charts_with_data, ["Members", "Baptisms by Year", "Attendance by Week", "Giving by Week"]
		)

	def test_this_weeks_metrics_count_the_people_in_groups(self):
		"""The week was written before the queued summary refresh filled the group counts it reads."""
		self.assertGreater(self.people_in_groups, 0)
		self.assertEqual(sum(row.people_in_groups for row in self.this_week), self.people_in_groups)

	def test_delete_leaves_every_table_as_it_was(self):
		"""Rows the load made through Frappe (versions, comments, milestones, logs) go with the records."""
		for part in ("rows", "series", "singles", "church"):
			with self.subTest(part):
				self.assertEqual(get_changes(self.before[part], self.after[part]), {})

	def test_the_round_trip_covers_queued_emails(self):
		self.assertTrue(self.queued_emails, "the load queued no email, so the delete was not tested on any")

	def test_the_sample_check_ins_start_no_newcomer_card(self):
		"""The people checked in are long-time members, not newcomers."""
		self.assertEqual(self.check_in_cards, 0)

	def test_an_emptied_doctype_numbers_its_next_record_from_one(self):
		self.assertTrue(self.own_person.endswith("-0001"), self.own_person)
		frappe.db.savepoint("next_person")
		next_person = make_person("_Test After Delete").name
		frappe.db.rollback(save_point="next_person")
		self.assertEqual(next_person, self.own_person)

	def test_the_load_leaves_the_payroll_box_as_it_was(self):
		self.assertEqual(self.is_payroll_on, self.was_payroll_on)

	def test_no_sample_record_takes_a_fund_below_zero(self):
		self.assertEqual(self.fund_warnings, [])
		self.assertEqual(self.negative_funds, [])

	def test_delete_removes_what_create_made(self):
		# Ministry is the one step with a filter: the General ministry predates the
		# sample data and is meant to survive.
		remaining = [
			doctype for doctype in SEEDED_DOCTYPES if doctype != "Cit Ministry" and frappe.db.count(doctype)
		]
		self.assertEqual(remaining, [])
		self.assertFalse(frappe.db.exists("User", sample_data._CHURCH_MANAGER_EMAIL))

	def test_families_and_people_without_one_get_a_home_address_that_delete_removes(self):
		self.assertEqual(len(self.home_addresses), len(sample_data._HOME_ADDRESSES))
		self.assertEqual(self.linked_home_addresses, len(sample_data._HOME_ADDRESSES))
		self.assertFalse(frappe.db.exists("Address", {"name": ["in", self.home_addresses]}))

	def test_delete_leaves_the_church_saveable(self):
		"""The Church survives the wipe; a link left pointing into it would strand the record."""
		frappe.get_doc("Cit Church", ensure_root_church()).save(ignore_permissions=True)

	def test_delete_removes_statements_issued_from_sample_giving(self):
		"""Statements are generated, not seeded, but link to sample people, families
		and funds; leaving them behind strands those links as raw IDs."""
		self.assertTrue(self.statements, "the sample giving issued no statements to wipe")
		self.assertEqual(frappe.db.count("Cit Giving Statement"), 0)

	def test_delete_removes_records_that_users_make_from_sample_data(self):
		"""Not seeded, but they link to sample records and would otherwise dangle."""
		for doctype in ("Cit Bulletin", "Cit Online Donation", "Cit Background Check"):
			self.assertEqual(frappe.db.count(doctype), 0, doctype)
		self.assertFalse(frappe.db.get_value("Cit Event Type", self.event_type, "template_event"))

	def test_delete_removes_the_assignments(self):
		self.assertTrue(self.assignments, "the sample data assigned nothing to wipe")
		self.assertFalse(frappe.db.exists("ToDo", {"name": ["in", self.assignments]}))

	def test_delete_removes_draft_and_submitted_expenses_alike(self):
		self.assertTrue(self.draft_expense, "the sample data seeded no draft expense to wipe")
		self.assertTrue(self.submitted_expense, "the sample data seeded no submitted expense to wipe")
		self.assertEqual(frappe.db.count("Cit Expense"), 0)


# Tables that keep rows about a Person: (doctype, the field naming the doctype, the field naming the record).
PERSON_HISTORY = (
	("Version", "ref_doctype", "docname"),
	("Comment", "reference_doctype", "reference_name"),
	("Communication", "reference_doctype", "reference_name"),
	("Deleted Document", "deleted_doctype", "deleted_name"),
)


class TestDeleteClearsOldHistory(FrappeTestCase):
	"""A Person the church deleted before the load leaves rows that would attach to the next PRSN-0001."""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.jobs = QueuedJobs.start(cls)
		sample_data.delete_sample_data()
		cls.jobs.run()
		cls.old_person, cls.kept, cls.dropped = cls.delete_a_churchs_person()

		sample_data.create_sample_data()
		cls.jobs.run()
		sample_data.delete_sample_data()
		cls.jobs.run()
		cls.person_rows = {
			doctype: frappe.db.count(doctype, {type_field: "Cit Person"})
			for doctype, type_field, _ in PERSON_HISTORY
		}
		cls.new_person = make_person("_Test New Person").name

	@classmethod
	def delete_a_churchs_person(cls) -> tuple[str, str, str]:
		person = make_person("_Test Old Person")
		person.alergies = "Pollen"
		# Frappe keeps no Version of a save in a test unless asked.
		person.save(ignore_permissions=True, ignore_version=False)
		person.add_comment("Comment", "Asked about the membership class.")
		church_link = [{"link_doctype": "Cit Church", "link_name": ensure_root_church()}]
		kept, dropped = (
			frappe.get_doc(
				{
					"doctype": "Communication",
					"communication_medium": "Email",
					"subject": subject,
					"reference_doctype": "Cit Person",
					"reference_name": person.name,
					"timeline_links": links,
				}
			)
			.insert(ignore_permissions=True)
			.name
			for subject, links in (("_Test Also The Church's", church_link), ("_Test Only The Person's", []))
		)
		# As on a site where Frappe's clean-up job for the delete never ran.
		with patch("frappe.enqueue"):
			frappe.delete_doc("Cit Person", person.name, force=True, ignore_permissions=True)
		for doctype, type_field, name_field in PERSON_HISTORY:
			assert frappe.db.exists(doctype, {type_field: "Cit Person", name_field: person.name}), doctype
		return person.name, kept, dropped

	def test_the_next_person_takes_the_old_number(self):
		self.assertEqual(self.new_person, self.old_person)

	def test_no_row_of_the_old_person_is_left(self):
		self.assertEqual(self.person_rows, dict.fromkeys(self.person_rows, 0))

	def test_a_communication_a_kept_record_holds_stays_without_the_person(self):
		self.assertFalse(frappe.db.exists("Communication", self.dropped))
		self.assertIsNone(frappe.db.get_value("Communication", self.kept, "reference_name"))
		links = frappe.get_all("Communication Link", {"parent": self.kept}, pluck="link_doctype")
		self.assertEqual(links, ["Cit Church"])


class TestDeleteSampleUsers(FrappeTestCase):
	def test_no_permission_log_row_of_a_sample_users_permission_is_left(self):
		email = ensure_user("_test_sample_user@example.com", "_Test Sample", roles=())
		# On a multi-church site the new login already holds the root church, and this adds nothing.
		add_user_permission("Cit Church", ensure_root_church(), email, ignore_permissions=True)
		permissions = frappe.get_all("User Permission", {"user": email}, pluck="name")
		for permission in permissions:
			self.assertTrue(frappe.db.exists("Permission Log", {"for_document": permission}))

		with patch.object(sample_data, "_SAMPLE_USERS", ((email, "Nobody", "Church User"),)):
			sample_data._delete_sample_users()

		self.assertFalse(frappe.db.exists("User Permission", {"user": email}))
		self.assertFalse(frappe.db.exists("Permission Log", {"for_document": ["in", permissions]}))


class TestSampleDataStatus(FrappeTestCase):
	def tearDown(self):
		frappe.set_user("Administrator")

	def test_it_says_whether_any_sample_data_is_loaded_and_who_may_change_it(self):
		logins = [sample_data._CHURCH_MANAGER_EMAIL, *sample_data._EARLIER_LOGINS]
		self.assertEqual(
			sample_data.get_status()["is_loaded"], bool(frappe.db.exists("User", {"name": ["in", logins]}))
		)
		self.assertTrue(sample_data.get_status()["can_change"])

		frappe.set_user(
			ensure_user("_test_sample_status@example.com", "_Test Status", roles=("Church Manager",))
		)
		self.assertFalse(sample_data.get_status()["can_change"])
		with self.assertRaises(frappe.PermissionError):
			sample_data.create()

		frappe.set_user(ensure_user("_test_sample_member@example.com", "_Test Member"))
		with self.assertRaises(frappe.PermissionError):
			sample_data.get_status()


class TestSampleBibleMemory(RollbackEachTest):
	"""Sample Bible Memory is in the church's default translation, and a site with none gets none."""

	def setUp(self):
		super().setUp()
		ensure_user(sample_data._DEMO_EMAIL, "Demo")
		self.church = ensure_root_church()

	def test_the_passages_are_in_the_default_translation(self):
		translation = frappe.get_doc(
			{
				"doctype": "Cit Bible Translation",
				"abbreviation": "_TSM",
				"translation": "_Test",
				"source": "User Import",
			}
		).insert(ignore_permissions=True)
		frappe.db.set_value("Cit Church", self.church, "default_bible_translation", translation.name)
		sample_data._create_bible_memory_items()
		self.assertTrue(
			frappe.db.exists(
				"Cit Bible Memory Item", {"user": sample_data._DEMO_EMAIL, "translation": "_TSM"}
			)
		)

	def test_a_site_with_no_translation_gets_none(self):
		frappe.db.set_value("Cit Church", self.church, "default_bible_translation", None)
		before = frappe.db.count("Cit Bible Memory Item")
		sample_data._create_bible_memory_items()
		self.assertEqual(frappe.db.count("Cit Bible Memory Item"), before)


class TestThisWeekIn(FrappeTestCase):
	def test_today_stays_today_whatever_day_the_week_starts_on(self):
		now = getdate()
		for days_since_start in range(7):
			start = add_days(now, -days_since_start)
			week = {(add_days(start, n).month, add_days(start, n).day) for n in range(7)}
			with patch.object(sample_data, "this_week", return_value=(start, add_days(start, 6))):
				self.assertEqual(sample_data._this_week_in(0, 1996)[5:], str(now)[5:])
				for offset in range(7):
					day = getdate(sample_data._this_week_in(offset, 1996))
					self.assertIn((day.month, day.day), week)


class TestSetupWizardHook(FrappeTestCase):
	"""The opt-in gate, checked without paying for a full load."""

	def test_creates_when_opted_in(self):
		with patch.object(sample_data, "create_sample_data") as create:
			sample_data.setup_wizard_complete({"create_sample_data": 1})
		create.assert_called_once()

	def test_the_wizard_shows_no_record_messages(self):
		frappe.clear_messages()
		with patch.object(
			sample_data, "create_sample_data", side_effect=lambda: frappe.msgprint("Fund increased")
		):
			sample_data.setup_wizard_complete({"create_sample_data": 1})
		self.assertEqual(frappe.get_message_log(), [])

	def test_skips_when_not_opted_in(self):
		with patch.object(sample_data, "create_sample_data") as create:
			sample_data.setup_wizard_complete({})
			sample_data.setup_wizard_complete({"create_sample_data": 0})
			sample_data.setup_wizard_complete(None)
		create.assert_not_called()
