# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

import json
from unittest.mock import patch

import frappe
from frappe.api.v1 import update_doc
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days

from churchit.cit_communications.doctype.cit_bulletin import sections
from churchit.cit_communications.doctype.cit_bulletin.cit_bulletin import (
	SECTION_FIELDS,
	download_pdf,
	get_defaults,
	get_last_week_text,
	missionary_of_the_week,
	supported_missionaries,
)
from churchit.cit_foundations.doctype.cit_church.cit_church import get_church
from churchit.cit_study.doctype.cit_sermon_handout.cit_sermon_handout import make_handout
from churchit.tests.helpers import (
	RollbackEachTest,
	ensure,
	ensure_user,
	make_address,
	make_event,
	make_person,
	make_translation,
	make_two_churches,
)

EVENT_DATE = "2031-05-04"
# A 1x1 PNG.
PIXEL = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNkYAAAAAYAAjCB0C8AAAAASUVORK5CYII="


class TestBulletin(FrappeTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.settings = frappe.get_doc("Cit Bulletin Settings")
		cls.event = make_event("_Test Bulletin Service", start_date=EVENT_DATE)

	def make_bulletin(self, **values):
		bulletin = frappe.get_doc({"doctype": "Cit Bulletin", "event": self.event.name, **values})
		return bulletin.insert(ignore_permissions=True)

	def make_missionary(self, title, **values):
		return frappe.get_doc({"doctype": "Cit Missionary", "title": title, **values}).insert(
			ignore_permissions=True
		)

	def make_prayer_request(self, title, **values):
		return frappe.get_doc(
			{
				"doctype": "Cit Prayer Request",
				"title": title,
				"type": ensure("Cit Prayer Request Type", {"type": "_Test Prayer Type"}),
				# A new request is Private by default; the bulletin prints only Whole Church requests.
				"visibility": "Whole Church",
				**values,
			}
		).insert(ignore_permissions=True)

	def test_title_names_the_event_and_date(self):
		bulletin = self.make_bulletin()
		self.assertEqual(bulletin.event_name, "_Test Bulletin Service")
		self.assertEqual(str(bulletin.event_date), EVENT_DATE)
		self.assertEqual(bulletin.title, "_Test Bulletin Service, Sunday, May 4, 2031")

	def test_defaults_come_from_settings_and_the_event(self):
		self.settings.show_ministries = 0
		self.settings.show_birthdays = 1
		self.settings.save(ignore_permissions=True)
		open_request = self.make_prayer_request("_Test Open Request")
		private_request = self.make_prayer_request("_Test Private Request", visibility="Private")
		team_request = self.make_prayer_request("_Test Team Request", visibility="Prayer Team")
		answered_request = self.make_prayer_request("_Test Answered Request", status="Answered")
		expired_request = self.make_prayer_request("_Test Expired Request", end_date="2020-01-01 00:00:00")
		unapproved_request = self.make_prayer_request("_Test Unapproved Request", approved_for_list=0)

		defaults = get_defaults(self.event.name)

		self.assertEqual(defaults["show_ministries"], 0)
		self.assertEqual(defaults["show_birthdays"], 1)
		self.assertEqual(set(defaults) - {"prayer_requests"}, {*SECTION_FIELDS, "missionary"})
		picked = {row["prayer_request"] for row in defaults["prayer_requests"]}
		self.assertIn(open_request.name, picked)
		self.assertNotIn(private_request.name, picked)
		self.assertNotIn(team_request.name, picked)
		self.assertNotIn(answered_request.name, picked)
		self.assertNotIn(expired_request.name, picked)
		self.assertNotIn(unapproved_request.name, picked)
		self.assertEqual(
			next(row for row in defaults["prayer_requests"] if row["prayer_request"] == open_request.name)[
				"title"
			],
			"_Test Open Request",
		)

	def test_missionary_rotation_skips_sensitive_and_ended_support(self):
		supported = self.make_missionary("_Test Supported Missionary")
		sensitive = self.make_missionary("_Test Sensitive Missionary", sensitive=1)
		former = self.make_missionary("_Test Former Missionary", support_end_date="2020-01-01")

		names = supported_missionaries(EVENT_DATE)
		self.assertIn(supported.name, names)
		self.assertNotIn(sensitive.name, names)
		self.assertNotIn(former.name, names)

		with_sensitive = supported_missionaries(EVENT_DATE, include_sensitive=True)
		self.assertIn(sensitive.name, with_sensitive)
		self.assertNotIn(former.name, with_sensitive)

	def test_missionary_rotation_skips_inactive_missionaries(self):
		ensure("Cit Missionary Status", {"status": "Inactive"})
		inactive = self.make_missionary("_Test Inactive Missionary", status="Inactive")

		self.assertNotIn(inactive.name, supported_missionaries(EVENT_DATE))

	def test_missionary_rotation_changes_weekly_and_wraps(self):
		self.make_missionary("_Test Rotation Missionary A")
		self.make_missionary("_Test Rotation Missionary B")
		names = supported_missionaries(EVENT_DATE)
		weeks = len(names)

		picks = [missionary_of_the_week(add_days(EVENT_DATE, 7 * week)) for week in range(weeks)]

		first = names.index(picks[0])
		self.assertEqual(picks, names[first:] + names[:first])
		self.assertEqual(missionary_of_the_week(add_days(EVENT_DATE, 7 * weeks)), picks[0])
		self.assertEqual(missionary_of_the_week(EVENT_DATE), missionary_of_the_week(add_days(EVENT_DATE, 3)))

	def test_sensitive_missionary_is_refused_unless_settings_allow(self):
		sensitive = self.make_missionary("_Test Refused Missionary", sensitive=1)
		self.settings.include_sensitive_missionaries = 0
		self.settings.save(ignore_permissions=True)

		self.assertRaises(frappe.ValidationError, self.make_bulletin, missionary=sensitive.name)

		self.settings.include_sensitive_missionaries = 1
		self.settings.save(ignore_permissions=True)
		self.assertEqual(self.make_bulletin(missionary=sensitive.name).missionary, sensitive.name)

	def test_only_whole_church_prayer_requests_are_printed(self):
		for visibility in ("Private", "Prayer Team"):
			request = self.make_prayer_request(f"_Test {visibility} Bulletin Request", visibility=visibility)
			self.assertRaises(
				frappe.ValidationError,
				self.make_bulletin,
				prayer_requests=[{"prayer_request": request.name}],
			)

	def test_an_unapproved_prayer_request_is_not_printed(self):
		request = self.make_prayer_request("_Test Unapproved Bulletin Request", approved_for_list=0)
		self.assertRaises(
			frappe.ValidationError,
			self.make_bulletin,
			prayer_requests=[{"prayer_request": request.name}],
		)

	def test_church_roles_list_current_holders_in_settings_order(self):
		pastor = ensure("Cit Position Type", {"position": "_Test Pastor"})
		deacon = ensure("Cit Position Type", {"position": "_Test Deacon"})
		make_person("Zed", "_Test Bulletin", positions=[{"position": pastor, "start_date": "2020-01-01"}])
		make_person("Amy", "_Test Bulletin", positions=[{"position": pastor, "start_date": "2020-01-01"}])
		make_person(
			"Old",
			"_Test Bulletin",
			positions=[{"position": deacon, "start_date": "2020-01-01", "end_date": "2021-01-01"}],
		)
		make_person("New", "_Test Bulletin", positions=[{"position": deacon, "start_date": "2040-01-01"}])
		self.settings.set("roles", [{"position_type": deacon}, {"position_type": pastor}])
		self.settings.save(ignore_permissions=True)

		roles = self.make_bulletin().church_roles

		self.assertEqual(
			[(role.role, role.people) for role in roles],
			[(pastor, ["Amy _Test Bulletin", "Zed _Test Bulletin"])],
		)

	def test_upcoming_events_stay_inside_the_window(self):
		self.settings.upcoming_events_days = 7
		self.settings.save(ignore_permissions=True)
		make_event("_Test Midweek Event", start_date=add_days(EVENT_DATE, 3), start_time="19:00:00")
		make_event("_Test Far Event", start_date=add_days(EVENT_DATE, 8))
		make_event("_Test Past Event", start_date=add_days(EVENT_DATE, -1))

		upcoming = self.make_bulletin().upcoming_events

		names = [event.name for event in upcoming]
		self.assertIn("_Test Midweek Event", names)
		self.assertNotIn("_Test Far Event", names)
		self.assertNotIn("_Test Past Event", names)
		self.assertNotIn("_Test Bulletin Service", names)
		midweek = next(event for event in upcoming if event.name == "_Test Midweek Event")
		self.assertEqual(midweek.time, "7:00 PM")
		self.assertEqual(midweek.day, "Wed, May 7")

	def test_order_of_worship_uses_item_titles_and_times(self):
		song = ensure("Cit Song", {"title": "_Test Bulletin Hymn"})
		self.event.set(
			"schedule",
			[
				{"start": f"{EVENT_DATE} 10:00:00", "description": "Call to worship"},
				{
					"start": f"{EVENT_DATE} 10:05:00",
					"item_type": "Cit Song",
					"item": song,
					"description": "Verses 1-3",
				},
			],
		)
		self.event.save(ignore_permissions=True)

		rows = self.make_bulletin().order_of_worship

		self.assertEqual(
			[(row.time, row.title, row.detail) for row in rows],
			[
				("10:00 AM", "Call to worship", None),
				("10:05 AM", "_Test Bulletin Hymn", "Verses 1-3"),
			],
		)

	def test_sermon_handouts_come_from_sermons_on_the_schedule(self):
		preacher = make_person("Paul", "_Test Preacher")
		sermon = frappe.get_doc(
			{
				"doctype": "Cit Sermon",
				"title": "_Test Bulletin Sermon",
				"prepared_by": preacher.name,
				"notes": "<p>[Grace]</p>",
			}
		).insert(ignore_permissions=True)
		handout = make_handout(sermon.name)
		self.event.set("schedule", [{"item_type": "Cit Sermon", "item": sermon.name}])
		self.event.save(ignore_permissions=True)

		handouts = self.make_bulletin().sermon_handouts

		self.assertEqual(len(handouts), 1)
		self.assertEqual(handouts[0].handout.name, handout)
		self.assertEqual(handouts[0].preacher, "Paul _Test Preacher")
		self.assertIn('class="blank"', handouts[0].handout.rendered_content)

	def test_church_verse_comes_from_the_church_record(self):
		translation = self.use_translation([("JHN", 3, 16, "Whoever believes in him shall not perish.")])
		church = frappe.get_doc("Cit Church", get_church().name)
		church.church_verse = "jn 3:16"
		church.save(ignore_permissions=True)
		self.addCleanup(frappe.db.set_value, "Cit Church", church.name, "church_verse", None)
		self.assertEqual(church.church_verse, "John 3:16")
		self.settings.show_church_verse = 1
		self.settings.save(ignore_permissions=True)

		bulletin = self.make_bulletin()

		self.assertEqual(bulletin.show_church_verse, 1)
		self.assertEqual(bulletin.church_verse.reference, f"John 3:16 ({translation})")
		self.assertIn("Whoever believes", frappe.get_print("Cit Bulletin", bulletin.name, "Bulletin"))

		bulletin.show_church_verse = 0
		bulletin.save(ignore_permissions=True)
		self.assertNotIn("Whoever believes", frappe.get_print("Cit Bulletin", bulletin.name, "Bulletin"))

	def test_church_image_comes_from_the_church_record(self):
		church = frappe.get_doc("Cit Church", get_church().name)
		church.image = "/files/_test_church_logo.png"
		church.save(ignore_permissions=True)
		self.addCleanup(frappe.db.set_value, "Cit Church", church.name, "image", None)
		self.settings.show_church_image = 1
		self.settings.save(ignore_permissions=True)

		bulletin = self.make_bulletin()

		self.assertEqual(bulletin.show_church_image, 1)
		self.assertEqual(bulletin.church_image, "/files/_test_church_logo.png")
		self.assertIn('class="church-image"', frappe.get_print("Cit Bulletin", bulletin.name, "Bulletin"))

		bulletin.show_church_image = 0
		bulletin.save(ignore_permissions=True)
		self.assertNotIn('class="church-image"', frappe.get_print("Cit Bulletin", bulletin.name, "Bulletin"))

	def test_contact_information_prefers_the_churchs_own_phone_and_email(self):
		church = frappe.get_doc("Cit Church", get_church().name)
		church.phone = "555-0199"
		church.email = "office@branch.example.com"
		church.save(ignore_permissions=True)

		contact = self.make_bulletin().contact_information

		self.assertEqual((contact.phone, contact.email), ("555-0199", "office@branch.example.com"))

	def test_contact_information_prints_the_churchs_website(self):
		church = frappe.get_doc("Cit Church", get_church().name)
		church.website = "https://test-bulletin.example.org/"
		church.save(ignore_permissions=True)

		self.assertEqual(self.make_bulletin().contact_information.website, "test-bulletin.example.org")

	def test_verse_of_the_week_is_printed_with_its_text_when_there_is_one(self):
		translation = self.use_translation([("JHN", 3, 16, "For God so loved the world.")])
		bulletin = self.make_bulletin(verse="jn 3:16")

		self.assertEqual(bulletin.verse, "John 3:16")
		self.assertEqual(
			bulletin.verse_of_the_week,
			{"reference": f"John 3:16 ({translation})", "text": "For God so loved the world."},
		)
		frappe.db.set_value("Cit Bible Translation", translation, "status", "No Text")
		self.assertEqual(bulletin.verse_of_the_week, {"reference": "John 3:16", "text": None})

	def use_translation(self, rows):
		"""Make the bulletin church read a test translation holding *rows*."""
		translation = make_translation(self, "_TBV", rows)
		church = get_church().name
		original = frappe.db.get_value("Cit Church", church, "default_bible_translation")
		frappe.db.set_value("Cit Church", church, "default_bible_translation", translation)
		self.addCleanup(frappe.db.set_value, "Cit Church", church, "default_bible_translation", original)
		return translation

	def test_print_format_renders_every_section(self):
		self.settings.set(
			"roles", [{"position_type": ensure("Cit Position Type", {"position": "_Test Pastor"})}]
		)
		self.settings.save(ignore_permissions=True)
		bulletin = self.make_bulletin(welcome="<p>Welcome friends</p>", announcements="<p>Potluck Sunday</p>")

		html = frappe.get_print("Cit Bulletin", bulletin.name, "Bulletin")

		self.assertIn("orientation: Landscape", html)
		self.assertIn("_Test Bulletin Service", html)
		self.assertIn("Welcome friends", html)
		self.assertIn("Potluck Sunday", html)
		self.assertIn("Order of Worship", html)

	def test_published_bulletins_are_readable_by_portal_users(self):
		bulletin = self.make_bulletin()
		self.assertFalse(bulletin.has_website_permission("read", "member@example.com"))

		bulletin.publish = 1
		bulletin.save(ignore_permissions=True)
		self.assertTrue(bulletin.has_website_permission("read", "member@example.com"))
		self.assertFalse(bulletin.has_website_permission("read", "Guest"))
		self.assertFalse(bulletin.has_website_permission("write", "member@example.com"))

	def test_a_pasted_image_is_a_public_file(self):
		bulletin = self.make_bulletin(welcome=f'<p><img src="data:image/png;base64,{PIXEL}"></p>')

		file_url = frappe.db.get_value(
			"File", {"attached_to_doctype": "Cit Bulletin", "attached_to_name": bulletin.name}, "file_url"
		)
		self.assertTrue(file_url.startswith("/files/"), file_url)
		self.assertIn(file_url, bulletin.welcome)

	def test_shared_announcements_refuse_a_private_file(self):
		file = frappe.get_doc(
			{"doctype": "File", "file_name": "_test_flyer.txt", "content": "Flyer", "is_private": 1}
		).insert(ignore_permissions=True)
		self.addCleanup(frappe.delete_doc, "File", file.name, force=True, ignore_permissions=True)
		announcements = f'<p><a href="{file.file_url}">Flyer</a></p>'

		self.make_bulletin(announcements=announcements)
		with self.assertRaises(frappe.ValidationError):
			self.make_bulletin(announcements=announcements, share_announcements=1)


class TestBulletinGroups(RollbackEachTest):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.event = make_event("_Test Groups Service", start_date=EVENT_DATE)

	def make_bulletin(self):
		return frappe.get_doc({"doctype": "Cit Bulletin", "event": self.event.name}).insert(
			ignore_permissions=True
		)

	def make_group(self, group_name, **values):
		open_to_visitors = {"public": 1, "show_in_portal": 1, "status": "Active"}
		return frappe.get_doc(
			{"doctype": "Cit Group", "group_name": group_name, **open_to_visitors, **values}
		).insert(ignore_permissions=True)

	def make_schedule(self, group, **values):
		rule = {"repeat_frequency": "Weekly", "repeat_day_of_week": "Tuesday", "start_time": "19:00:00"}
		return make_event("_Test Group Schedule", group=group.name, auto_repeat=1, **{**rule, **values})

	def get_rows(self, bulletin):
		return {row.name: row.when for row in bulletin.groups.rows}

	def test_groups_list_the_groups_open_to_visitors_with_when_they_meet(self):
		study = self.make_group("_Test Bulletin Bible Study")
		self.make_schedule(study, address=make_address("_Test Smith Home").name)
		self.make_group("_Test Bulletin No Schedule")
		self.make_group("_Test Bulletin Private Group", public=0)
		self.make_group("_Test Bulletin Staff Group", show_in_portal=0)
		self.make_group("_Test Bulletin Old Group", status="Inactive")

		rows = self.get_rows(self.make_bulletin())

		self.assertEqual(rows["_Test Bulletin Bible Study"], "Weekly on Tuesday at 7:00 PM")
		self.assertIsNone(rows["_Test Bulletin No Schedule"])
		for name in (
			"_Test Bulletin Private Group",
			"_Test Bulletin Staff Group",
			"_Test Bulletin Old Group",
		):
			self.assertNotIn(name, rows)

	def test_a_schedule_that_ended_before_the_bulletin_is_left_out(self):
		group = self.make_group("_Test Bulletin Ended Group")
		self.make_schedule(group, start_date=add_days(EVENT_DATE, -60), repeat_until=add_days(EVENT_DATE, -1))

		self.assertIsNone(self.get_rows(self.make_bulletin())["_Test Bulletin Ended Group"])

	def test_groups_past_the_most_are_counted_not_named(self):
		with patch.object(sections, "MOST_GROUPS", 2):
			before = self.make_bulletin().groups
			self.make_group("_Test Bulletin Extra One")
			self.make_group("_Test Bulletin Extra Two")
			self.make_group("_Test Bulletin Extra Three")
			groups = self.make_bulletin().groups

		self.assertEqual(len(groups.rows), 2)
		self.assertEqual(groups.more, before.more + len(before.rows) + 3 - 2)

	def test_the_print_shows_when_a_group_meets_and_never_where(self):
		group = self.make_group("_Test Bulletin Printed Group")
		self.make_schedule(group, address=make_address("_Test Jones Home").name)
		bulletin = self.make_bulletin()

		html = frappe.get_print("Cit Bulletin", bulletin.name, "Bulletin")

		self.assertIn("_Test Bulletin Printed Group", html)
		self.assertIn("Weekly on Tuesday at 7:00 PM", html)
		self.assertNotIn("_Test Jones Home", html)

		bulletin.db_set("show_groups", 0)
		self.assertNotIn(
			"_Test Bulletin Printed Group", frappe.get_print("Cit Bulletin", bulletin.name, "Bulletin")
		)


class TestBulletinChurches(RollbackEachTest):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		_root, cls.branch_a, cls.branch_b = make_two_churches()
		cls.manager_a = ensure_user("_test_bulletin_a@example.com", "Editor", roles=("Church Manager",))
		make_person("_Test Bulletin", "Editor", church=cls.branch_a, user=cls.manager_a)
		cls.member_a = ensure_user("_test_bulletin_member_a@example.com", "Reader")
		make_person("_Test Bulletin", "Reader", church=cls.branch_a, user=cls.member_a)
		cls.event_a, cls.event_b = (
			make_event(f"_Test Bulletin {key}", church=church, start_date=EVENT_DATE).name
			for key, church in (("A", cls.branch_a), ("B", cls.branch_b))
		)

	def tearDown(self):
		frappe.local.form_dict = frappe._dict()
		super().tearDown()

	def test_only_the_events_church_makes_its_bulletin_or_moves_one(self):
		"""Frappe checks the church the caller sends, before the bulletin takes the event's church."""
		theirs = frappe.new_doc("Cit Bulletin", event=self.event_b).insert().name
		frappe.set_user(self.manager_a)

		with self.assertRaises(frappe.PermissionError):
			frappe.new_doc("Cit Bulletin", event=self.event_b).insert()
		self.assertEqual(frappe.new_doc("Cit Bulletin", event=self.event_a).insert().church, self.branch_a)

		frappe.local.form_dict = frappe._dict(
			data=json.dumps({"event": self.event_a, "church": self.branch_a})
		)
		with self.assertRaises(frappe.PermissionError):
			update_doc("Cit Bulletin", theirs)
		self.assertEqual(frappe.db.get_value("Cit Bulletin", theirs, "event"), self.event_b)

	def test_a_portal_member_reads_only_their_own_churchs_bulletins(self):
		mine, theirs = (
			frappe.new_doc("Cit Bulletin", event=event, publish=1).insert()
			for event in (self.event_a, self.event_b)
		)

		self.assertTrue(mine.has_website_permission("read", self.member_a))
		self.assertFalse(theirs.has_website_permission("read", self.member_a))

		frappe.set_user(self.member_a)
		with self.assertRaises(frappe.PermissionError):
			download_pdf(theirs.name)

	def test_the_pdf_uses_frappes_chrome_engine_where_wkhtmltopdf_is_missing(self):
		bulletin = frappe.new_doc("Cit Bulletin", event=self.event_a, publish=1).insert()
		module = "churchit.cit_communications.doctype.cit_bulletin.cit_bulletin"
		self.addCleanup(setattr, frappe.local, "response", frappe.local.response)
		frappe.local.response = frappe._dict()

		for version, generator in (("0", "chrome"), ("0.12.6", None)):
			with (
				patch(f"{module}.get_wkhtmltopdf_version", return_value=version),
				patch(f"{module}.download_print_pdf") as download,
			):
				download_pdf(bulletin.name)

			self.assertEqual(download.call_args.kwargs["pdf_generator"], generator)

	def test_copy_from_last_week_gives_the_newest_bulletins_text_of_the_same_church(self):
		older, newer = (
			frappe.new_doc(
				"Cit Bulletin", event=self.event_a, welcome=f"<p>{label}</p>", announcements=label
			).insert()
			for label in ("older", "newer")
		)
		frappe.db.set_value("Cit Bulletin", older.name, "event_date", add_days(EVENT_DATE, -14))
		frappe.db.set_value("Cit Bulletin", newer.name, "event_date", add_days(EVENT_DATE, -7))
		frappe.new_doc("Cit Bulletin", event=self.event_b, welcome="<p>other church</p>").insert()

		text = get_last_week_text(self.event_a)
		self.assertEqual((text.welcome, text.announcements), ("<p>newer</p>", "newer"))

		frappe.set_user(self.manager_a)
		again = get_last_week_text(self.event_a, name=newer.name)
		self.assertEqual(again.announcements, "older", "the bulletin being edited is not its own last week")

	def test_copy_from_last_week_is_empty_when_the_church_has_no_other_bulletin(self):
		text = get_last_week_text(self.event_a)
		self.assertEqual(text, {"welcome": None, "announcements": None})


class TestBulletinChurchOffice(RollbackEachTest):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.event = make_event("_Test Office Service", start_date=EVENT_DATE)
		cls.office = ensure_user(
			"_test_bulletin_office@example.com", "Office", roles=("Church People Editor", "Church Staff")
		)

	def test_the_office_creates_and_edits_a_bulletin(self):
		frappe.set_user(self.office)
		self.assertTrue(frappe.has_permission("Cit Bulletin", "create"))

		bulletin = frappe.get_doc({"doctype": "Cit Bulletin", "event": self.event.name}).insert()
		bulletin.welcome = "<p>Welcome</p>"
		bulletin.save()

		self.assertEqual(frappe.db.get_value("Cit Bulletin", bulletin.name, "welcome"), "<p>Welcome</p>")
		self.assertTrue(get_defaults(self.event.name)["show_contact_information"] is not None)
