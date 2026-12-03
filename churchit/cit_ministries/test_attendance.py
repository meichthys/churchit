# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, today

from churchit.cit_ministries.attendance import (
	record,
	record_many,
	refresh_started_totals,
	remove,
	set_headcount,
)
from churchit.cit_ministries.doctype.cit_event.cit_event import CitEvent
from churchit.cit_ministries.doctype.cit_event_check_in.cit_event_check_in import check_in_persons
from churchit.cit_ministries.report.church_attendance import church_attendance
from churchit.cit_ministries.report.event_attendance_by_person import (
	event_attendance_by_person,
)
from churchit.cit_ministries.report.event_attendance_by_type import (
	event_attendance_by_type,
)
from churchit.cit_people.report.inactive_members import inactive_members
from churchit.cit_people.report.visitor_log import visitor_log
from churchit.cit_people.summaries.test_serving import queued_people
from churchit.dashboard import count_weekly_attendance
from churchit.tests.helpers import (
	ensure_root_church,
	ensure_user,
	make_branch,
	make_event,
	make_person,
	set_multi_church,
)


def make_attended_event(event_name, start_date, people, attendance_type):
	event = make_event(event_name, start_date=start_date)
	for person in people:
		event.append("attendance", {"person": person, "attendance_type": attendance_type})
	return event.save(ignore_permissions=True)


class TestAttendance(FrappeTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.people = [
			make_person(f"_Test Roster {number}", membership="Member", membership_status="Active").name
			for number in (1, 2, 3)
		]

	def test_a_future_roster_counts_nowhere(self):
		before = count_weekly_attendance()["value"]
		event = make_attended_event("_Test Roster Ahead", add_days(today(), 1), self.people, "Assumed")

		self.assertEqual(event.attendance_total, 0)
		self.assertEqual(count_weekly_attendance()["value"], before)
		self.assertNotIn(event.name, {row.name for row in church_attendance.get_data({})})
		self.assertNotIn(event.name, {row.event for row in event_attendance_by_type.get_data({})})
		self.assertEqual(event_attendance_by_person.get_data({"person": self.people[0]}), [])
		inactive = {row.name: row for row in inactive_members.get_data({})}
		self.assertIsNone(inactive[self.people[0]].last_attended)

	def test_the_daily_job_counts_an_event_once_it_starts(self):
		event = make_attended_event("_Test Roster Started", add_days(today(), 1), self.people, "Assumed")
		frappe.db.set_value("Cit Event", event.name, "start_date", add_days(today(), -1))

		with patch.object(frappe.db, "commit"):
			refresh_started_totals()

		self.assertEqual(frappe.db.get_value("Cit Event", event.name, "attendance_total"), 3)

	def test_signed_up_and_absent_rows_never_count(self):
		visitors = [make_person(f"_Test Visitor {number}", membership="Visitor").name for number in (1, 2)]
		yesterday = add_days(today(), -1)
		signed_up = make_attended_event("_Test Signed Up", yesterday, visitors[:1], "Signed-Up")
		absent = make_attended_event("_Test Absent", yesterday, visitors[1:], "Absent")

		self.assertEqual((signed_up.attendance_total, absent.attendance_total), (0, 0))
		rows = {row.name: row for row in visitor_log.get_data({})}
		for visitor in visitors:
			self.assertEqual(rows[visitor].visit_count, 0)
			self.assertIsNone(rows[visitor].first_visit)


class TestAttendanceWriters(FrappeTestCase):
	"""`record` and `remove` are the only writers of a person's attendance row."""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.first, cls.second = (make_person("_Test Writer", name).name for name in ("First", "Second"))

	def setUp(self):
		self.event = make_event("_Test Writers", start_date=add_days(today(), -1), allow_sign_ups=1).name

	def _types(self):
		rows = frappe.get_doc("Cit Event", self.event).attendance
		return {row.person: row.attendance_type for row in rows}

	def _sign_up(self, person):
		return frappe.new_doc("Cit Event Sign-Up", event=self.event, person=person).insert(
			ignore_permissions=True
		)

	def test_record_and_remove_lock_the_event_row(self):
		with patch.object(frappe, "get_doc", wraps=frappe.get_doc) as get_doc:
			self.assertTrue(record(self.first, self.event, "Confirmed"))
			get_doc.assert_any_call("Cit Event", self.event, for_update=True)
			get_doc.reset_mock()
			self.assertTrue(remove(self.first, self.event, "Confirmed"))
			get_doc.assert_any_call("Cit Event", self.event, for_update=True)

	def test_a_type_is_raised_by_rank_and_never_lowered(self):
		record(self.first, self.event, "Signed-Up")
		self.assertTrue(record(self.first, self.event, "Confirmed"))
		self.assertTrue(record(self.first, self.event, "Absent"))
		self.assertFalse(record(self.first, self.event, "Assumed"))
		self.assertFalse(record(self.first, self.event, "Absent"))
		self.assertEqual(self._types(), {self.first: "Absent"})

	def test_a_sign_up_leaves_a_check_in_and_an_absence(self):
		record(self.first, self.event, "Checked-In")
		record(self.second, self.event, "Absent")

		self._sign_up(self.first)
		self._sign_up(self.second)

		self.assertEqual(self._types(), {self.first: "Checked-In", self.second: "Absent"})

	def test_deleting_a_sign_up_removes_only_a_signed_up_row(self):
		signed_up = self._sign_up(self.first)
		checked_in = self._sign_up(self.second)
		record(self.second, self.event, "Checked-In")

		signed_up.delete(ignore_permissions=True)
		checked_in.delete(ignore_permissions=True)

		self.assertEqual(self._types(), {self.second: "Checked-In"})
		self.assertFalse(remove(self.second, self.event, "Signed-Up"))

	def test_a_stale_desk_save_after_record_is_refused(self):
		desk_copy = frappe.get_doc("Cit Event", self.event)
		record(self.first, self.event, "Checked-In")

		desk_copy.description = "Edited in an open form"
		with self.assertRaises(frappe.TimestampMismatchError):
			desk_copy.save(ignore_permissions=True)

	def test_checking_in_two_people_counts_both_on_a_past_event(self):
		check_in_persons(self.event, [self.first, self.second])

		self.assertEqual(frappe.db.get_value("Cit Event", self.event, "attendance_total"), 2)

	def test_a_check_in_or_sign_up_leaves_no_history_entry(self):
		versions = {"ref_doctype": "Cit Event", "docname": self.event}
		before = frappe.db.count("Version", versions)

		record(self.first, self.event, "Checked-In")
		self._sign_up(self.second).delete(ignore_permissions=True)

		self.assertEqual(frappe.db.count("Version", versions), before)

	def test_a_check_in_or_sign_up_keeps_who_last_edited_the_event(self):
		frappe.db.set_value("Cit Event", self.event, "modified_by", "Administrator", update_modified=False)
		before = frappe.db.get_value("Cit Event", self.event, "modified")
		user = ensure_user("_test_writer_kiosk@example.com", "_Test Kiosk")

		frappe.set_user(user)
		try:
			record(self.first, self.event, "Checked-In")
			remove(self.first, self.event, "Checked-In")
		finally:
			frappe.set_user("Administrator")

		modified_by, modified = frappe.db.get_value("Cit Event", self.event, ["modified_by", "modified"])
		self.assertEqual(modified_by, "Administrator")
		self.assertGreater(modified, before)

	def test_a_change_refreshes_the_persons_summaries(self):
		queued = queued_people(lambda: record(self.first, self.event, "Confirmed"))

		self.assertEqual(queued, [[self.first]])

	def test_a_change_refreshes_only_the_people_whose_row_changed(self):
		record(self.second, self.event, "Confirmed")

		queued = queued_people(lambda: record(self.first, self.event, "Checked-In"))

		self.assertEqual(queued, [[self.first]])

	def test_record_many_gives_several_people_their_rows_in_one_save(self):
		record(self.first, self.event, "Checked-In")
		third = make_person("_Test Writer", "Third").name

		with patch.object(CitEvent, "save", autospec=True, side_effect=CitEvent.save) as save:
			changed = record_many(
				self.event, {self.first: "Confirmed", self.second: "Confirmed", third: "Absent"}
			)

		self.assertEqual(save.call_count, 1)
		self.assertEqual(changed, [self.second, third])
		self.assertEqual(self._types(), {self.first: "Checked-In", self.second: "Confirmed", third: "Absent"})
		self.assertEqual(record_many(self.event, {self.second: "Confirmed"}), [])
		with patch.object(CitEvent, "save", autospec=True) as save:
			self.assertEqual(record_many(self.event, {}), [])
		save.assert_not_called()

	def test_a_missing_person_or_type_is_refused(self):
		with self.assertRaises(frappe.LinkValidationError):
			record("_Test No Such Person", self.event, "Confirmed")
		with self.assertRaises(frappe.LinkValidationError):
			record(self.first, self.event, "_Test No Such Type")

		self.assertEqual(self._types(), {})

	def test_a_row_that_names_a_deleted_person_does_not_stop_a_check_in(self):
		gone = make_person("_Test Writer", "Gone").name
		record(gone, self.event, "Confirmed")
		frappe.db.delete("Cit Person", gone)

		self.assertTrue(record(self.first, self.event, "Checked-In"))

	def test_checking_in_a_household_saves_the_event_once(self):
		with patch.object(CitEvent, "save", autospec=True, side_effect=CitEvent.save) as save:
			check_in_persons(self.event, [self.first, self.second])

		self.assertEqual(save.call_count, 1)
		self.assertEqual(self._types(), {self.first: "Checked-In", self.second: "Checked-In"})

	def test_record_saves_an_event_that_holds_a_value_a_later_check_refuses(self):
		"""A later CitEvent.validate check acts only when its own field changes, as the R1 contract says."""

		def refuse_a_cancelled_description(event):
			if event.has_value_changed("description") and event.description == "Cancelled":
				frappe.throw("Refused")

		frappe.db.set_value("Cit Event", self.event, "description", "Cancelled")
		with patch.object(CitEvent, "validate", refuse_a_cancelled_description, create=True):
			with self.assertRaises(frappe.ValidationError):
				make_event("_Test Writers Refused", description="Cancelled")
			self.assertTrue(record(self.first, self.event, "Checked-In"))

		self.assertEqual(self._types(), {self.first: "Checked-In"})


class TestHeadcount(FrappeTestCase):
	"""The attendance total is the larger of the station headcount and the named count."""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.people = [make_person("_Test Headcount", str(number)).name for number in range(13)]

	def setUp(self):
		self.event = make_attended_event(
			"_Test Headcount", add_days(today(), -1), self.people[:12], "Checked-In"
		).name

	def tearDown(self):
		frappe.set_user("Administrator")

	def _total(self):
		return frappe.db.get_value("Cit Event", self.event, "attendance_total")

	def test_the_larger_of_headcount_and_named_count_is_the_total(self):
		self.assertEqual(set_headcount(self.event, 40), 40)
		self.assertEqual(
			frappe.db.get_value("Cit Event", self.event, ["headcount", "attendance_total"]), (40, 40)
		)

		self.assertEqual(set_headcount(self.event, 5), 12)
		self.assertEqual(self._total(), 12)

	def test_a_negative_or_future_headcount_is_refused(self):
		with self.assertRaises(frappe.ValidationError):
			set_headcount(self.event, -1)

		future = make_event("_Test Headcount Ahead", start_date=add_days(today(), 1)).name
		with self.assertRaises(frappe.ValidationError):
			set_headcount(future, 10)
		self.assertEqual(frappe.db.get_value("Cit Event", future, "headcount"), 0)

	def test_a_later_record_keeps_the_headcount_rule(self):
		set_headcount(self.event, 40)
		record(self.people[12], self.event, "Checked-In")
		self.assertEqual(self._total(), 40)

		set_headcount(self.event, 5)
		remove(self.people[12], self.event, "Checked-In")
		self.assertEqual(self._total(), 12)

	def test_the_daily_job_keeps_the_headcount(self):
		frappe.db.set_value("Cit Event", self.event, {"headcount": 40, "attendance_total": 0})

		with patch.object(frappe.db, "commit") as commit:
			refresh_started_totals()

		self.assertTrue(commit.called)

		self.assertEqual(self._total(), 40)

	def test_a_desk_save_counts_the_headcount_only_once_the_event_starts(self):
		event = frappe.get_doc("Cit Event", self.event)
		event.headcount = 40
		event.save(ignore_permissions=True)
		self.assertEqual(event.attendance_total, 40)

		ahead = make_event("_Test Headcount Ahead", start_date=add_days(today(), 1), headcount=40)
		self.assertEqual(ahead.attendance_total, 0)

	def test_only_a_check_in_user_of_the_events_church_sets_it(self):
		ensure_root_church()
		set_multi_church(True)
		self.addCleanup(frappe.clear_cache)
		branch_a = make_branch("_Test Headcount A", "THCA")
		branch_b = make_branch("_Test Headcount B", "THCB")
		service = make_event("_Test Headcount A", church=branch_a, start_date=today()).name
		volunteer_a = self._bind("_test_headcount_a@example.com", ("Church Check-In",), branch_a)
		volunteer_b = self._bind("_test_headcount_b@example.com", ("Church Check-In",), branch_b)
		member_a = self._bind("_test_headcount_member@example.com", ("Church User",), branch_a)

		for user in (volunteer_b, member_a):
			frappe.set_user(user)
			with self.assertRaises(frappe.PermissionError):
				set_headcount(service, 30)

		frappe.set_user(volunteer_a)
		self.assertEqual(set_headcount(service, 30), 30)

	def _bind(self, email, roles, church):
		user = ensure_user(email, email.split("@")[0], roles=roles)
		if not frappe.db.exists("Cit Person", {"user": user}):
			make_person(email.split("@")[0], "_Test Headcount User", church=church, user=user)
		return user
