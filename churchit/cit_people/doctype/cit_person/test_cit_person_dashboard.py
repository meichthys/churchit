# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

import frappe
from frappe.utils import add_days, get_timestamp, today

from churchit.cit_people.doctype.cit_person.cit_person import get_timeline_data
from churchit.cit_people.number_card.new_members_30_days.new_members_30_days import (
	get_count as get_new_members_count,
)
from churchit.tests.helpers import (
	RollbackEachTest,
	ensure,
	ensure_user,
	make_event,
	make_person,
	make_two_churches,
)


class TestPersonDashboard(RollbackEachTest):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		for attendance_type in ("Checked-In", "Absent"):
			ensure("Cit Event Attendance Type", {"type": attendance_type})

	def setUp(self):
		super().setUp()
		self.person = make_person("_Test Heatmap", "Person").name

	def attend(self, event_name, days_ago, attendance_type="Checked-In", **values):
		event = make_event(event_name, start_date=add_days(today(), -days_ago), **values)
		event.append("attendance", {"person": self.person, "attendance_type": attendance_type})
		event.save(ignore_permissions=True)
		return event

	def test_the_heatmap_counts_the_events_attended_each_day_of_the_last_year(self):
		self.attend("_Test Heatmap Morning", 3)
		self.attend("_Test Heatmap Evening", 3)
		self.attend("_Test Heatmap Lately", 10)
		self.attend("_Test Heatmap Absent", 20, "Absent")
		self.attend("_Test Heatmap Long Ago", 400)

		self.assertEqual(
			get_timeline_data("Cit Person", self.person),
			{get_timestamp(add_days(today(), -3)): 2, get_timestamp(add_days(today(), -10)): 1},
		)

	def test_a_reader_who_cannot_read_events_gets_an_empty_heatmap(self):
		self.attend("_Test Heatmap Seen", 5)
		reader = ensure_user("_test_heatmap_reader@example.com", "_Test Reader", roles=("Church Finance",))

		frappe.set_user(reader)
		self.assertEqual(get_timeline_data("Cit Person", self.person), {})

	def test_the_form_dashboard_keeps_the_connections_and_has_no_heatmap(self):
		frappe.clear_cache(doctype="Cit Person")
		data = frappe.get_meta("Cit Person").get_dashboard_data()

		self.assertFalse(data.heatmap)
		items = {item for group in data.transactions for item in group["items"]}
		self.assertTrue({"Cit Event", "Cit Prayer Request", "Cit Collection", "Cit Follow-up Card"} <= items)

	def test_the_new_members_card_opens_the_report_for_the_same_days(self):
		card = get_new_members_count()

		self.assertEqual(card["route"], ["query-report", "New Members Last 90 Days"])
		self.assertEqual(card["route_options"], {"days": 30})
		self.assertIsInstance(card["value"], int)


class TestPersonHeatmapScope(RollbackEachTest):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		_root, cls.branch_a, cls.branch_b = make_two_churches()
		cls.addClassCleanup(frappe.clear_cache)
		ensure("Cit Event Attendance Type", {"type": "Checked-In"})
		cls.manager = ensure_user(
			"_test_heatmap_manager_a@example.com", "ManagerA", roles=("Church Manager",)
		)
		make_person("ManagerA", "Heatmap", church=cls.branch_a, user=cls.manager)

	def test_the_heatmap_shows_only_the_events_of_the_readers_churches(self):
		person = make_person("_Test Heatmap", "Visitor", church=self.branch_a).name
		for church, days_ago in ((self.branch_a, 2), (self.branch_b, 4)):
			event = make_event(
				f"_Test Heatmap {church}", church=church, start_date=add_days(today(), -days_ago)
			)
			event.append("attendance", {"person": person, "attendance_type": "Checked-In"})
			event.save(ignore_permissions=True)

		frappe.set_user(self.manager)
		self.assertEqual(get_timeline_data("Cit Person", person), {get_timestamp(add_days(today(), -2)): 1})
