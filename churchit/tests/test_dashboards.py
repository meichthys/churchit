# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Number cards and dashboard chart sources."""

from datetime import date

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, add_years, getdate, now

from churchit.cit_finances.dashboard_chart_source.finance_summary import finance_summary
from churchit.cit_finances.dashboard_chart_source.fund_goal_progress import fund_goal_progress
from churchit.cit_finances.dashboard_chart_source.giving_by_fund import giving_by_fund
from churchit.cit_people.dashboard_chart_source.life_events import life_events
from churchit.cit_people.dashboard_chart_source.people_added import people_added
from churchit.cit_people.number_card.anniversaries_this_week import anniversaries_this_week
from churchit.cit_people.number_card.birthdays_this_week import birthdays_this_week
from churchit.dashboard import (
	bucket_label,
	count_in_readers_churches,
	count_weekly_attendance,
	time_buckets,
	total_of_saved_list,
)
from churchit.tests.helpers import ensure, ensure_user, make_event, make_person, make_primary_contact


class TestWeeklyAttendanceCard(FrappeTestCase):
	def test_counts_attendance_rows_on_recent_events(self):
		before = count_weekly_attendance()["value"]

		recent = make_event("_Test Recent Service", start_date=getdate())
		for first_name in ("_Test Attendee One", "_Test Attendee Two"):
			recent.append(
				"attendance", {"person": make_person(first_name).name, "attendance_type": "Confirmed"}
			)
		recent.save(ignore_permissions=True)

		stale = make_event("_Test Old Service", start_date=add_days(getdate(), -30))
		stale.append(
			"attendance", {"person": make_person("_Test Attendee Old").name, "attendance_type": "Confirmed"}
		)
		stale.save(ignore_permissions=True)

		result = count_weekly_attendance()
		self.assertEqual(result["value"], before + 2)
		self.assertEqual(result["route"], ["List", "Cit Event"])


class TestCountLeavesNobodyOutOfANotEqualFilter(FrappeTestCase):
	"""A card counts a person with an empty field in "!=" and "not in" like the list does."""

	def test_people_with_no_membership_are_not_equal_to_a_membership(self):
		ensure("Cit Membership Type", {"type": "Member"})
		make_person("_Test Count Empty")
		make_person("_Test Count Member", membership="Member")
		for operator, value in (("!=", "Member"), ("not in", ["Member"])):
			with self.subTest(operator=operator):
				filters = [["Cit Person", "membership", operator, value]]
				listed = len(frappe.get_list("Cit Person", filters=filters, pluck="name"))
				self.assertEqual(count_in_readers_churches("Cit Person", filters)["value"], listed)
		self.assertGreaterEqual(listed, 1)


class TestPeopleNumberCards(FrappeTestCase):
	def setUp(self):
		ensure("Cit Life Event Type", {"type": "Birth"})

	def test_birthdays_this_week_counts_birth_events_in_the_current_week(self):
		before = birthdays_this_week.get_count()
		person = frappe.get_doc({"doctype": "Cit Person", "first_name": "_Test Birthday Person"})
		person.append("life_events", {"event_type": "Birth", "date": add_years(getdate(), -20)})
		person.insert(ignore_permissions=True)
		self.assertEqual(birthdays_this_week.get_count(), before + 1)

	def test_anniversaries_this_week_counts_primary_contacts_only(self):
		before = anniversaries_this_week.get_count()
		anniversary = add_years(getdate(), -5)
		family = frappe.get_doc({"doctype": "Cit Family", "family_name": "_Test Anniversary Family"}).insert(
			ignore_permissions=True
		)
		make_primary_contact(
			make_person("_Test Anniversary Head", anniversary=anniversary, family=family.name)
		)
		make_person("_Test Anniversary Spouse", anniversary=anniversary, family=family.name)
		self.assertEqual(anniversaries_this_week.get_count(), before + 1)


class TestFinanceChartSources(FrappeTestCase):
	def _fund(self, name, **values):
		return frappe.get_doc({"doctype": "Cit Fund", "fund": name, **values}).insert(ignore_permissions=True)

	def test_fund_goal_progress_lists_goal_bearing_funds_with_balance_and_goal(self):
		goal_fund = self._fund("_Test Goal Chart Fund", goal_amount=400)
		goal_fund.append("transactions", {"amount": 100, "source_type": "Cit Donation", "source": "TEST"})
		goal_fund.flags.ignore_links = True
		goal_fund.save(ignore_permissions=True)
		self._fund("_Test No Goal Fund")

		chart = fund_goal_progress.get()
		self.assertIn("_Test Goal Chart Fund", chart["labels"])
		self.assertNotIn("_Test No Goal Fund", chart["labels"])
		index = chart["labels"].index("_Test Goal Chart Fund")
		self.assertEqual(chart["datasets"][0]["values"][index], 100.0)
		self.assertEqual(chart["datasets"][1]["values"][index], 400.0)

	def test_giving_by_fund_sums_submitted_collections_only(self):
		fund = self._fund("_Test Giving Chart Fund")
		payment_type = ensure("Cit Payment Type", {"type": "Cash"})
		for amount, submit in ((30, True), (20, True), (500, False)):
			collection = frappe.get_doc(
				{"doctype": "Cit Collection", "date": now(), "expected_total": amount}
			)
			collection.append(
				"donations", {"payment_type": payment_type, "fund": fund.name, "amount": amount}
			)
			collection.insert(ignore_permissions=True)
			if submit:
				collection.submit()

		chart = giving_by_fund.get()
		totals = dict(zip(chart["labels"], chart["datasets"][0]["values"], strict=True))
		self.assertEqual(totals.get("_Test Giving Chart Fund"), 50.0)

	def test_finance_summary_buckets_and_labels(self):
		buckets = time_buckets("Select Date Range", "Monthly", "2030-01-15", "2030-03-10")
		self.assertEqual(
			buckets,
			[
				(date(2030, 1, 1), date(2030, 1, 31)),
				(date(2030, 2, 1), date(2030, 2, 28)),
				(date(2030, 3, 1), date(2030, 3, 31)),
			],
		)

		years = [start.year for start, _end in time_buckets("Last 5 Years", "Yearly", None, None)]
		self.assertEqual(years, list(range(getdate().year - 5, getdate().year + 1)))

		self.assertEqual(bucket_label(date(2030, 4, 1), "Quarterly"), "Q2 2030")
		self.assertEqual(bucket_label(date(2030, 4, 1), "Yearly"), "2030")
		self.assertEqual(bucket_label(date(2030, 4, 1), "Monthly"), "Apr 2030")

	def test_finance_summary_returns_aligned_series(self):
		chart = finance_summary.get(timespan="Last Quarter", time_interval="Monthly")
		self.assertEqual([d["name"] for d in chart["datasets"]], ["Collections", "Expenses"])
		for dataset in chart["datasets"]:
			self.assertEqual(len(dataset["values"]), len(chart["labels"]))


class TestPeopleAddedChart(FrappeTestCase):
	def test_a_person_added_on_the_first_of_a_month_is_counted_once(self):
		person = make_person("_Test Added On The First")
		frappe.db.set_value(
			"Cit Person", person.name, "creation", "2011-02-01 09:00:00", update_modified=False
		)

		chart = people_added.get(
			timespan="Select Date Range",
			time_interval="Monthly",
			from_date="2011-01-01",
			to_date="2011-02-28",
		)

		self.assertEqual(chart["datasets"][0]["values"], [0, 1])


class TestPeopleChartPeriods(FrappeTestCase):
	"""The desk sends a chart's name, and a timespan and interval only when the user picks them."""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.baptisms = make_quarterly_chart("_Test Baptisms by Quarter", "Life Events", "Baptism")
		cls.people = make_quarterly_chart("_Test People by Quarter", "People Added")

	def test_a_chart_shows_its_own_timespan_and_interval(self):
		buckets = time_buckets("Last Quarter", "Quarterly", None, None)
		quarters = [bucket_label(start, "Quarterly") for start, _end in buckets]

		baptisms = life_events.get(chart_name=self.baptisms.name, filters=self.baptisms.filters_json)
		self.assertEqual(baptisms["labels"], quarters)
		self.assertEqual(people_added.get(chart_name=self.people.name)["labels"], quarters)

	def test_the_period_the_user_picks_comes_first(self):
		picked = {"timespan": "Last Month", "time_interval": "Monthly"}

		baptisms = life_events.get(
			chart_name=self.baptisms.name, filters=self.baptisms.filters_json, **picked
		)
		self.assertEqual(len(baptisms["labels"]), 2)
		self.assertEqual(len(people_added.get(chart_name=self.people.name, **picked)["labels"]), 2)


class TestLifeEventBuckets(FrappeTestCase):
	def test_the_grouped_query_gives_the_per_bucket_counts(self):
		person = make_person("_Test Bucket", "Baptized")
		for day in (add_days(getdate(), -3), add_days(getdate(), -3), add_days(getdate(), -40)):
			person.append("life_events", {"event_type": "Baptism", "date": day})
		person.save()
		buckets = time_buckets("Last Quarter", "Weekly", None, None)

		per_day = life_events.count_events_per_day("Baptism", buckets[0][0], buckets[-1][1])

		for start, end in buckets:
			expected = frappe.db.count(
				"Cit Life Event",
				{"event_type": "Baptism", "parenttype": "Cit Person", "date": ("between", [start, end])},
			)
			self.assertEqual(life_events.sum_days(per_day, start, end), expected)
		self.assertGreaterEqual(sum(life_events.sum_days(per_day, s, e) for s, e in buckets), 3)


def make_quarterly_chart(chart_name, source, event_type=None):
	filters = [["Cit Life Event", "event_type", "=", event_type, False]] if event_type else []
	return frappe.get_doc(
		{
			"doctype": "Dashboard Chart",
			"chart_name": chart_name,
			"chart_type": "Custom",
			"source": source,
			"type": "Bar",
			"timeseries": 1,
			"timespan": "Last Quarter",
			"time_interval": "Quarterly",
			"filters_json": frappe.as_json(filters),
		}
	).insert()


class TestSavedListCards(FrappeTestCase):
	"""Summary's At a Glance cards total a saved list and open it, so a click puts no filter on the plain list."""

	CARDS = (
		"Active Prayer Requests",
		"Answered Prayers This Month",
		"Total Collection This Month",
		"Total Expenses This Month",
	)

	def test_each_card_opens_its_saved_list(self):
		for name in self.CARDS:
			with self.subTest(card=name):
				card = frappe.get_doc("Number Card", name)
				total = frappe.get_attr(card.method)()
				doctype, report = total["route"][1], total["route"][3]

				self.assertEqual(total["route"], ["List", card.document_type, "Report", report])
				self.assertEqual(frappe.db.get_value("Report", report, "ref_doctype"), doctype)

	def test_the_giving_card_sums_this_months_submitted_collections(self):
		payment_type = ensure("Cit Payment Type", {"type": "Cash"})
		fund = ensure("Cit Fund", {"fund": "_Test Saved List Fund"})
		before = total_of_saved_list("Collections This Month", "Sum", "total_amount")["value"]
		for amount, submit in ((30, True), (500, False)):
			collection = frappe.get_doc(
				{"doctype": "Cit Collection", "date": now(), "expected_total": amount}
			)
			collection.append("donations", {"payment_type": payment_type, "fund": fund, "amount": amount})
			collection.insert(ignore_permissions=True)
			if submit:
				collection.submit()

		total = total_of_saved_list("Collections This Month", "Sum", "total_amount")

		self.assertEqual((total["value"] - before, total["fieldtype"]), (30, "Currency"))

	def test_a_reader_who_may_not_open_the_list_gets_the_number_without_the_link(self):
		staff = ensure_user("_test-saved-list-card@example.com", "Saved List Card", roles=("Church Staff",))
		self.addCleanup(frappe.set_user, "Administrator")
		frappe.set_user(staff)

		total = total_of_saved_list("Active Prayer Requests")

		self.assertEqual(total["fieldtype"], "Int")
		self.assertNotIn("route", total)
