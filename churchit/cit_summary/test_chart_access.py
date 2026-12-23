# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

import json
from datetime import date
from unittest.mock import patch

import frappe

from churchit.cit_foundations.church_access import set_user_church
from churchit.cit_summary import chart_access
from churchit.tests.helpers import (
	RollbackEachTest,
	ensure,
	ensure_user,
	make_event,
	make_person,
	make_two_churches,
)

FRAPPES_METHOD = "frappe.desk.doctype.dashboard_chart.dashboard_chart.get"
EVENTS = {"document_type": "Cit Event", "chart_type": "Count", "based_on": "start_date"}
PEOPLE = {"document_type": "Cit Person", "chart_type": "Count", "based_on": "creation"}
OUR_EVENTS = [["Cit Event", "event_name", "like", "_Test Heatmap%"]]
FIRST, SECOND = "2031-05-08", "2031-05-09"


def read(**values):
	"""{day: value} of a heatmap that the browser asks for, which names Frappe's own method."""
	points = frappe.get_attr(frappe.override_whitelisted_method(FRAPPES_METHOD))(**values)["dataPoints"]
	return {str(date.fromtimestamp(start)): value for start, value in points.items()}


def ask(chart, filters=()):
	"""The same for a chart that is not saved. Frappe takes the settings of one only with `no_cache`."""
	chart = {"type": "Heatmap", "heatmap_year": "2031", "filters_json": json.dumps(filters), **chart}
	return read(chart=json.dumps(chart), no_cache=1)


def save(chart, filters=()):
	"""The name of *chart* once it is saved. A request for it can give other filters and another year."""
	chart = {"chart_name": "_Test Heatmap", "type": "Heatmap", "heatmap_year": "2031", **chart}
	return (
		frappe.new_doc("Dashboard Chart", **chart, filters_json=json.dumps(filters))
		.insert(ignore_permissions=True)
		.name
	)


class TestHeatmaps(RollbackEachTest):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.member = ensure_user("_test_heatmap_member@example.com", "Member")
		cls.staff = ensure_user("_test_heatmap_staff@example.com", "Staff", ("Church Staff",))

	def test_a_day_adds_up_its_records(self):
		for headcount, moment in ((10, f"{FIRST} 09:00:00"), (20, f"{FIRST} 18:30:00.5"), (6, SECOND)):
			event = make_event(f"_Test Heatmap {headcount}", start_date=moment[:10], headcount=headcount)
			event.db_set("creation", moment, update_modified=False)

		frappe.set_user(self.staff)
		for based_on in ("start_date", "creation"):
			chart = {**EVENTS, "based_on": based_on}
			headcounts = {**chart, "value_based_on": "headcount"}
			with self.subTest(based_on=based_on):
				self.assertEqual(ask(chart, OUR_EVENTS), {FIRST: 2, SECOND: 1})
				self.assertEqual(ask({**headcounts, "chart_type": "Sum"}, OUR_EVENTS), {FIRST: 30, SECOND: 6})
				self.assertEqual(
					ask({**headcounts, "chart_type": "Average"}, OUR_EVENTS), {FIRST: 15, SECOND: 6}
				)

	def test_a_chart_shows_the_whole_of_its_year(self):
		for day in ("2030-12-31", "2031-01-01", "2031-12-31", "2032-01-01"):
			make_event(f"_Test Heatmap {day}", start_date=day)
		chart = save(EVENTS, OUR_EVENTS)

		frappe.set_user(self.staff)
		self.assertEqual(read(chart_name=chart, refresh=1), {"2031-01-01": 1, "2031-12-31": 1})
		self.assertEqual(read(chart_name=chart, refresh=1, heatmap_year="2032"), {"2032-01-01": 1})

	def test_a_member_reads_no_sum_of_gifts(self):
		gifts = {"document_type": "Cit Donation", "chart_type": "Sum", "value_based_on": "amount"}
		frappe.set_user(self.member)
		for parent in (None, "Cit Collection"):
			with self.subTest(parent=parent), self.assertRaises(frappe.PermissionError):
				ask({**gifts, "based_on": "creation", "parent_document_type": parent})

	def test_a_filter_tells_nothing_about_a_record_that_the_user_cannot_open(self):
		"""A member opens only the care requests that they made."""
		requests = {"document_type": "Cit Care Request", "chart_type": "Count", "based_on": "creation"}
		chart = save(requests)
		category = ensure("Cit Care Request Type", {"type": "_Test Heatmap Care"})
		person = make_person("_Test Heatmap", "Cared")
		for user, need in (("Administrator", "Lost her job"), (self.member, "Lost his house")):
			frappe.set_user(user)
			request = frappe.new_doc(
				"Cit Care Request", person=person.name, category=category, description=need
			).insert(ignore_permissions=True)
			request.db_set("creation", FIRST, update_modified=False)

		for word, days in (("job", {}), ("house", {FIRST: 1})):
			with self.subTest(word=word):
				of_the_word = [["Cit Care Request", "description", "like", f"%{word}%"]]
				self.assertEqual(ask(requests, of_the_word), days)
				self.assertEqual(read(chart_name=chart, refresh=1, filters=json.dumps(of_the_word)), days)

	def test_a_user_of_one_church_counts_only_its_records(self):
		_root, branch, other = make_two_churches()
		self.addCleanup(frappe.clear_cache)
		for church in (branch, other):
			make_event(
				f"_Test Heatmap {church}", church=church, start_date=FIRST, skip_dates=[{"date": SECOND}]
			)
		set_user_church(self.staff, branch)
		rows = {**EVENTS, "document_type": "Cit Event Skip Date", "based_on": "date"}

		self.assertEqual(ask(EVENTS, OUR_EVENTS), {FIRST: 2})
		frappe.set_user(self.staff)
		self.assertEqual(ask(EVENTS, OUR_EVENTS), {FIRST: 1})
		self.assertEqual(ask({**rows, "parent_document_type": "Cit Event"}), {SECOND: 1})

	def test_a_hidden_field_is_neither_added_up_nor_looked_for(self):
		"""Church Staff read every person, but not who gives and who needs care."""
		person = make_person("_Test Heatmap", "Person")
		person.db_set({"creation": FIRST, "last_gift_on": FIRST}, update_modified=False)
		lapsed = [["Cit Person", "is_lapsed_giver", "=", 1]]
		saved = save(PEOPLE)

		frappe.set_user(self.staff)
		self.assertIn(FIRST, ask(PEOPLE))
		for refused in (
			lambda: ask({**PEOPLE, "chart_type": "Sum", "value_based_on": "open_care_requests"}),
			lambda: ask({**PEOPLE, "based_on": "last_gift_on"}),
			lambda: ask(PEOPLE, lapsed),
			lambda: read(chart_name=saved, refresh=1, filters=json.dumps(lapsed)),
		):
			with self.assertRaises(frappe.PermissionError):
				refused()

	def test_a_saved_chart_is_read_as_the_user_too(self):
		chart = save(EVENTS, OUR_EVENTS)
		make_event("_Test Heatmap Event", start_date=FIRST)

		frappe.set_user(self.staff)
		self.assertEqual(read(chart_name=chart, refresh=1), {FIRST: 1})
		frappe.set_user(self.member)
		with self.assertRaises(frappe.PermissionError):
			read(chart_name=chart, refresh=1)

	def test_the_other_charts_stay_as_they_are(self):
		make_event("_Test Heatmap Event")
		bars = {"name": "_Test", "type": "Bar", "timespan": "Last Year", "time_interval": "Yearly"}
		groups = {"type": "Heatmap", "chart_type": "Group By", "group_by_type": "Count"}
		get_chart = frappe.get_attr(frappe.override_whitelisted_method(FRAPPES_METHOD))
		with patch.object(chart_access, "get_heatmap") as get_heatmap:
			frappe.set_user(self.staff)
			for chart in (
				{**EVENTS, "based_on": "creation", **bars},
				{"document_type": "Cit Event", "group_by_based_on": "type", **groups},
			):
				with self.subTest(chart=chart):
					data = get_chart(chart=json.dumps({"filters_json": "[]", **chart}), no_cache=1)
					self.assertGreater(sum(data["datasets"][0]["values"]), 0)
		get_heatmap.assert_not_called()
