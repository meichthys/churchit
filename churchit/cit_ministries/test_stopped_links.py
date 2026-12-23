# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""A Pickup Restriction on a child stops the serving links that the child had before it."""

from unittest import mock

import frappe
from frappe.utils import add_days, getdate, now_datetime

from churchit.cit_ministries.doctype.cit_ministry_team_assignment.cit_ministry_team_assignment import (
	send_team_emails,
)
from churchit.cit_ministries.member_ministry_team import (
	get_assignment_by_key,
	get_team_calendar,
	make_own_calendar_key,
)
from churchit.cit_people.merge import merge_people
from churchit.cit_people.test_household import make_household, set_adult_age
from churchit.patches.v2_0 import stop_links_of_restricted_children
from churchit.tests.helpers import (
	RollbackEachTest,
	ensure_user,
	make_event,
	make_person,
	make_restriction,
	make_team_assignment,
	make_team_position,
)

ASSIGNMENT = "Cit Ministry Team Assignment"
MODULE = "churchit.cit_ministries.doctype.cit_ministry_team_assignment.cit_ministry_team_assignment"


class TestStoppedLinks(RollbackEachTest):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		set_adult_age(18)
		_family, cls.father, cls.mother, cls.son, _grandmother = make_household("_Test Links", "_Test Links")
		mother = frappe.get_doc("Cit Person", cls.mother)
		mother.append("emails", {"email_address": "_test_links_mother@example.com", "is_primary": 1})
		mother.save(ignore_permissions=True)
		cls.position = make_team_position("_Test Links Greeter", [cls.son, cls.mother]).name
		cls.pending = cls.assign("_Test Links Sunday", cls.son, 5)
		cls.accepted = cls.assign("_Test Links Picnic", cls.son, 9, status="Accepted")
		cls.hers = cls.assign("_Test Links Dinner", cls.mother, 5)
		cls.give_calendar_link(cls.son, "_test_links_son")
		cls.give_calendar_link(cls.mother, "_test_links_mother")

	@classmethod
	def assign(cls, event_name, person, days, **values):
		event = make_event(event_name, start_date=add_days(getdate(), days))
		sent = {"requested_on": now_datetime(), "reminded_on": now_datetime()}
		return make_team_assignment(event.name, cls.position, person, **sent, **values)

	@staticmethod
	def give_calendar_link(person, key):
		frappe.db.set_value("Cit Person", person, "team_calendar_key", key)

	def assert_stopped(self, *assignments, calendar="_test_links_son"):
		for assignment in assignments:
			with self.assertRaises(frappe.PermissionError):
				get_assignment_by_key(assignment.response_key)
		with self.assertRaises(frappe.PermissionError):
			get_team_calendar(calendar)

	def assert_working(self, *assignments):
		for assignment in assignments:
			self.assertEqual(get_assignment_by_key(assignment.response_key).name, assignment.name)

	def test_a_new_restriction_stops_the_childs_links_and_no_one_elses(self):
		make_restriction(self.son, self.father)

		self.assert_stopped(self.pending, self.accepted)
		self.assert_working(self.hers)
		self.assertEqual(
			frappe.db.get_value("Cit Person", self.mother, "team_calendar_key"), "_test_links_mother"
		)

	def test_the_unrestricted_adult_is_asked_again_with_a_link_that_works(self):
		make_restriction(self.son, self.father)

		with (
			mock.patch(f"{MODULE}.can_send_email", return_value=True),
			mock.patch("frappe.sendmail") as sendmail,
		):
			send_team_emails()

		requests = [
			call.kwargs
			for call in sendmail.call_args_list
			if call.kwargs["reference_name"] == self.pending.name
		]
		self.assertEqual([sent["recipients"] for sent in requests], [["_test_links_mother@example.com"]])
		self.assertNotIn(self.pending.response_key, requests[0]["message"])
		new_key = frappe.db.get_value(ASSIGNMENT, self.pending.name, "response_key")
		self.assertIn(f"/ministry-team-response?key={new_key}", requests[0]["message"])

		values = frappe.db.get_value(ASSIGNMENT, self.accepted.name, ["requested_on", "reminded_on"])
		self.assertIsNotNone(values[0], "an accepted request is not asked again")
		self.assertIsNone(values[1], "its reminder goes out again")

	def test_only_a_restriction_that_starts_or_names_someone_else_stops_links(self):
		restriction = make_restriction(self.son, None, restricted_name="_Test Stranger")
		self.pending.reload()

		restriction.description = "_Test Call the pastor"
		restriction.save(ignore_permissions=True)
		self.assert_working(self.pending)

		restriction.restricted_person = self.father
		restriction.save(ignore_permissions=True)
		self.assert_stopped(self.pending)

		self.pending.reload()
		frappe.db.set_value("Cit Person", self.father, "full_name", "_Test Links Corrected")
		restriction.description = "_Test Call the office"
		restriction.save(ignore_permissions=True)
		self.assertEqual(restriction.restricted_name, "_Test Links Corrected")
		self.assert_working(self.pending)

		restriction.valid_until = add_days(getdate(), -1)
		restriction.save(ignore_permissions=True)
		self.assert_working(self.pending)

		restriction.valid_until = getdate()
		restriction.save(ignore_permissions=True)
		self.assert_stopped(self.pending)

	def test_a_restriction_that_has_ended_leaves_the_links(self):
		make_restriction(self.son, self.father, valid_until=add_days(getdate(), -1))
		self.assert_working(self.pending, self.accepted)

	def test_a_wrong_age_on_file_does_not_keep_the_links(self):
		frappe.db.set_value("Cit Person", self.son, "age", 18)
		make_restriction(self.son, self.father)
		self.assert_stopped(self.pending, self.accepted)

	def test_the_link_to_a_past_event_stops_too_but_no_one_is_asked_about_it(self):
		event = make_event(
			"_Test Links Morning", start_date=getdate(), start_time="00:01:00", end_time="00:02:00"
		)
		sent = {"requested_on": now_datetime(), "reminded_on": now_datetime()}
		past = make_team_assignment(event.name, self.position, self.son, **sent)
		make_restriction(self.son, self.father)

		self.assert_stopped(past)
		self.assertTrue(all(frappe.db.get_value(ASSIGNMENT, past.name, ["requested_on", "reminded_on"])))

	def test_the_childs_login_makes_no_calendar_link_while_the_restriction_is_active(self):
		user = ensure_user("_test_links_son@example.com", "LinksSon")
		frappe.db.set_value("Cit Person", self.son, "user", user)
		restriction = make_restriction(self.son, self.father)
		frappe.set_user(user)
		with self.assertRaises(frappe.PermissionError):
			make_own_calendar_key()

		self.give_calendar_link(self.son, "_test_links_later")
		self.assert_stopped(calendar="_test_links_later")

		restriction.db_set("valid_until", add_days(getdate(), -1))
		make_own_calendar_key()
		self.assertNotEqual(
			frappe.db.get_value("Cit Person", self.son, "team_calendar_key"), "_test_links_later"
		)

	def test_the_web_links_of_emailed_prints_stop(self):
		event = make_event("_Test Links Retreat", start_date=add_days(getdate(), 9), allow_sign_ups=1)
		sign_up = frappe.get_doc({"doctype": "Cit Event Sign-Up", "event": event.name, "person": self.son})
		sign_up.insert(ignore_permissions=True)
		son, mother = (frappe.get_doc("Cit Person", person) for person in (self.son, self.mother))
		keys = [doc.get_document_share_key() for doc in (son, self.pending, sign_up)]
		hers = mother.get_document_share_key()

		make_restriction(self.son, self.father)

		self.assertFalse(frappe.db.exists("Document Share Key", {"key": ("in", keys)}))
		self.assertTrue(frappe.db.exists("Document Share Key", {"key": hers}))

	def test_a_print_does_not_show_the_answer_key(self):
		self.assertNotIn(self.pending.response_key, frappe.get_print(ASSIGNMENT, self.pending.name))

	def test_a_form_that_was_open_before_cannot_save_an_old_key_back(self):
		opened = [frappe.get_doc(ASSIGNMENT, self.pending.name), frappe.get_doc("Cit Person", self.son)]
		make_restriction(self.son, self.father)

		for doc in opened:
			with self.assertRaises(frappe.TimestampMismatchError):
				doc.save(ignore_permissions=True)

	def test_a_merge_gives_a_restricted_child_no_working_link(self):
		repeated = make_person("_Test Links", "Repeated").name
		position = make_team_position("_Test Links Usher", [repeated]).name
		event = make_event("_Test Links Concert", start_date=add_days(getdate(), 6))
		theirs = make_team_assignment(event.name, position, repeated)
		make_restriction(self.son, self.father)
		self.give_calendar_link(repeated, "_test_links_repeated")

		merge_people(self.son, repeated)

		self.assertEqual(frappe.db.get_value(ASSIGNMENT, theirs.name, "person"), self.son)
		self.assert_stopped(theirs, calendar="_test_links_repeated")

	def test_merging_the_restricted_persons_two_records_stops_the_links(self):
		repeated = make_person("_Test Links", "Father").name
		make_restriction(self.son, repeated)
		self.pending.reload()

		merge_people(self.father, repeated)

		self.assert_stopped(self.pending)

	def test_the_patch_stops_the_links_of_children_who_were_restricted_before(self):
		restriction = make_restriction(self.son, self.father)
		self.pending.reload()
		self.give_calendar_link(self.son, "_test_links_son")

		restriction.db_set("valid_until", add_days(getdate(), -1))
		stop_links_of_restricted_children.execute()
		self.assert_working(self.pending)

		restriction.db_set("valid_until", None)
		stop_links_of_restricted_children.execute()
		self.assert_stopped(self.pending)
		self.assert_working(self.hers)
