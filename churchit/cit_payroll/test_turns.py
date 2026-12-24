# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Who is due on a payday, for which days, and which payday comes next, in churches that `PaydayChurch` plays."""

from datetime import date
from itertools import pairwise
from unittest import TestCase

from frappe.utils import add_days, getdate

from churchit.cit_payroll.periods import DAYS, EVERY_OTHER_WEEK, MONTHLY, TWICE_A_MONTH, WEEKLY
from churchit.tests.payday_church import SKIP, PaydayChurch, get_days

MONTH_ENDS = ("2025-12-31", "2026-01-30", "2026-02-27", "2026-03-31")
HALVES = ("2025-12-31", "2026-01-15", "2026-01-30", "2026-02-13", "2026-02-27", "2026-03-13", "2026-03-31")


class PaydayTest(TestCase):
	def setUp(self):
		self.church = PaydayChurch()

	def assert_due(self, payday: str, **expected: tuple) -> None:
		"""On *payday* exactly the workers in *expected* are due, for these days."""
		with self.subTest(payday=payday):
			self.assertEqual(
				self.church.get_due(payday), {name: get_days(*days) for name, days in expected.items()}
			)

	def assert_suggested(self, payday: str) -> None:
		self.assertEqual(self.church.suggested_payday, getdate(payday))

	def follow_suggestions(self, until: str) -> dict[date, dict[str, tuple]]:
		"""Run each suggested payday up to *until*, and return {payday: the days of each worker}."""
		runs = {}
		while (payday := self.church.suggested_payday) <= getdate(until):
			runs[payday] = self.church.run(payday)
		return runs


class TestTurns(PaydayTest):
	def test_everybody_is_paid_on_the_paydays_of_their_kind(self):
		for name, frequency in (("Pastor", MONTHLY), ("Custodian", TWICE_A_MONTH)):
			self.church.add_worker(name, frequency)
		self.church.run_all(*HALVES[:3])

		self.assert_suggested("2026-02-13")
		self.assert_due("2026-02-13", Custodian=("2026-02-01", "2026-02-15"))
		self.assert_due(
			"2026-02-27", Pastor=("2026-02-01", "2026-02-28"), Custodian=("2026-02-16", "2026-02-28")
		)

	def test_a_month_is_first_paid_with_its_second_half(self):
		self.church.add_worker("Pastor", MONTHLY)
		self.church.add_worker("Custodian", TWICE_A_MONTH)
		self.assert_due("2026-01-15", Custodian=("2026-01-01", "2026-01-15"))
		self.assert_due(
			"2026-01-30", Pastor=("2026-01-01", "2026-01-31"), Custodian=("2026-01-16", "2026-01-31")
		)

		# A church that pays by the month on the 15th only has to add them once.
		self.church.run("2026-01-15", Pastor=("2026-01-01", "2026-01-31"))
		self.assert_due("2026-01-30", Custodian=("2026-01-16", "2026-01-31"))
		self.church.run("2026-01-30")
		self.assert_due(
			"2026-02-13", Pastor=("2026-02-01", "2026-02-28"), Custodian=("2026-02-01", "2026-02-15")
		)

	def test_a_month_waits_for_the_last_weekly_payday(self):
		"""Four weeks after April 24 is May 22, but May has one more payday."""
		self.church.add_worker("Pastor", MONTHLY)
		self.church.add_worker("Custodian", WEEKLY)
		self.church.run("2026-04-24")
		self.church.add_worker("Youth", MONTHLY, "2026-05-04")
		self.church.run_all("2026-05-01", "2026-05-08", "2026-05-15")

		self.assert_due("2026-05-22", Custodian=("2026-05-16", "2026-05-22"))
		self.church.run("2026-05-22")
		self.assert_due(
			"2026-05-29",
			Pastor=("2026-05-01", "2026-05-31"),
			Custodian=("2026-05-23", "2026-05-29"),
			Youth=("2026-05-04", "2026-05-31"),
		)

	def test_a_new_worker_by_the_week_does_not_take_the_payday_of_the_others_away(self):
		"""The pastor's month was paid twice, on Friday, June 26 and on Tuesday, June 30."""
		for frequency in DAYS:
			with self.subTest(frequency=frequency):
				self.church = PaydayChurch()
				self.church.add_worker("Pastor", MONTHLY)
				self.church.run_all(*MONTH_ENDS, "2026-04-30", "2026-05-29")
				self.church.add_worker("Custodian", frequency, "2026-06-01")
				runs = self.follow_suggestions("2026-12-31")

				months = [days["Pastor"] for days in runs.values() if "Pastor" in days]
				self.assertEqual(months[0], get_days("2026-06-01", "2026-06-30"))
				self.assertEqual(
					[start.month for start, _end in months], [6, 7, 8, 9, 10, 11, 12][: len(months)]
				)
				self.assertGreaterEqual(len(months), 6)

	def test_the_others_go_back_to_their_own_payday_when_nobody_is_paid_by_the_week_any_more(self):
		self.church.add_worker("Custodian", WEEKLY, end_date="2026-03-13")
		self.church.add_worker("Pastor", MONTHLY)
		payday = getdate("2026-01-30")
		while payday <= getdate("2026-03-13"):
			self.church.run(payday)
			payday = add_days(payday, 7)

		self.assert_suggested("2026-03-31")

	def test_a_forgotten_month_stays_due_until_it_is_skipped_or_the_next_one_is_due(self):
		self.church.add_worker("Pastor", MONTHLY)
		self.church.add_worker("Custodian", WEEKLY)
		self.church.run("2026-04-24")

		for payday in ("2026-06-05", "2026-06-19"):
			self.assertEqual(
				self.church.get_due(payday)["Pastor"], get_days("2026-05-01", "2026-05-31"), payday
			)
		self.assertEqual(self.church.get_due("2026-06-26")["Pastor"], get_days("2026-06-01", "2026-06-30"))

		self.church.run("2026-06-05", Pastor=SKIP)
		self.assertNotIn("Pastor", self.church.get_due("2026-06-19"))

	def test_a_month_that_is_paid_long_after_it_does_not_move_the_next_ones(self):
		self.church.add_worker("Custodian", WEEKLY)
		self.church.add_worker("Pastor", MONTHLY)
		payday = getdate("2026-01-02")
		while payday < getdate("2026-05-08"):
			self.church.run(payday, **({"Pastor": SKIP} if payday == getdate("2026-03-27") else {}))
			payday = add_days(payday, 7)
		self.church.run("2026-05-08", Pastor=("2026-03-01", "2026-03-31"))

		runs = self.follow_suggestions("2026-06-05")
		self.assertEqual(
			{payday: days["Pastor"] for payday, days in runs.items() if "Pastor" in days},
			{getdate("2026-05-29"): get_days("2026-05-01", "2026-05-31")},
		)

	def test_a_late_payday_pays_for_the_open_period_and_the_next_one_keeps_its_day(self):
		for frequency, paid, late, late_days, following, following_days in (
			(
				TWICE_A_MONTH,
				("2025-12-15", "2025-12-31", "2026-01-15"),
				"2026-02-06",
				("2026-01-16", "2026-01-31"),
				"2026-02-13",
				("2026-02-01", "2026-02-15"),
			),
			(
				MONTHLY,
				("2025-10-31", "2025-11-28", "2025-12-31"),
				"2026-02-13",
				("2026-01-01", "2026-01-31"),
				"2026-02-27",
				("2026-02-01", "2026-02-28"),
			),
			# Good Friday is paid on the Tuesday after Easter.
			(
				WEEKLY,
				("2026-03-13", "2026-03-20", "2026-03-27"),
				"2026-04-07",
				("2026-03-28", "2026-04-03"),
				"2026-04-10",
				("2026-04-04", "2026-04-10"),
			),
			(
				EVERY_OTHER_WEEK,
				("2026-02-20", "2026-03-06", "2026-03-20"),
				"2026-04-07",
				("2026-03-21", "2026-04-03"),
				"2026-04-17",
				("2026-04-04", "2026-04-17"),
			),
		):
			with self.subTest(frequency=frequency, late=late):
				self.church = PaydayChurch()
				self.church.add_worker("Ann", frequency)
				self.church.run_all(*paid)
				self.assertEqual(self.church.run(late), {"Ann": get_days(*late_days)})
				self.assert_suggested(following)
				self.assert_due(following, Ann=following_days)

	def test_an_early_payday_before_christmas_pays_for_the_whole_period(self):
		for frequency, paid, due, following in (
			(MONTHLY, ("2026-10-30", "2026-11-30"), ("2026-12-01", "2026-12-31"), "2027-01-29"),
			(
				TWICE_A_MONTH,
				("2026-10-15", "2026-10-30", "2026-11-13", "2026-11-30", "2026-12-15"),
				("2026-12-16", "2026-12-31"),
				"2027-01-15",
			),
		):
			with self.subTest(frequency=frequency):
				self.church = PaydayChurch()
				self.church.add_worker("Ann", frequency)
				self.church.run_all(*paid)
				self.assertEqual(self.church.run("2026-12-23"), {"Ann": get_days(*due)})
				self.assert_suggested(following)

	def test_another_name_for_the_pay_changes_nothing(self):
		"""The treasurer corrects "Wagse" on the worker. What is submitted stays settled."""
		pastor = self.church.add_worker("Pastor", MONTHLY)
		pastor.regular_pay[0].item = "Wagse"
		self.church.run_all(*MONTH_ENDS[:3])
		pastor.regular_pay[0].item = "Wages"

		self.assert_due("2026-03-06")
		self.assert_suggested("2026-03-31")

	def test_a_payday_long_after_the_work_stays_there(self):
		"""The church pays each month on the 10th of the next one."""
		self.church.add_worker("Pastor", MONTHLY)
		for payday, days in (
			("2025-12-10", ("2025-11-01", "2025-11-30")),
			("2026-01-09", ("2025-12-01", "2025-12-31")),
			("2026-02-10", ("2026-01-01", "2026-01-31")),
		):
			self.church.run(payday, Pastor=days)
		self.church.add_worker("Secretary", MONTHLY, "2026-03-02")

		self.assert_suggested("2026-03-10")
		self.assert_due("2026-03-10", Pastor=("2026-02-01", "2026-02-28"))
		self.church.run("2026-03-10")
		self.assert_due(
			"2026-04-10", Pastor=("2026-03-01", "2026-03-31"), Secretary=("2026-03-02", "2026-03-31")
		)


class TestComingAndGoing(PaydayTest):
	"""Workers who start, leave, come back or are paid as often as another kind of worker."""

	def test_the_first_payday_of_a_new_worker_leaves_no_day_out(self):
		for frequency, paid, start, payday, days in (
			# December was paid on the 23rd, before they started.
			(
				MONTHLY,
				("2026-10-30", "2026-11-30", "2026-12-23"),
				"2026-12-28",
				"2027-01-29",
				("2026-12-28", "2027-01-31"),
			),
			(TWICE_A_MONTH, HALVES[:4], "2026-02-15", "2026-02-27", ("2026-02-15", "2026-02-28")),
			(MONTHLY, MONTH_ENDS, "2026-04-14", "2026-04-30", ("2026-04-14", "2026-04-30")),
		):
			with self.subTest(start=start):
				self.church = PaydayChurch()
				self.church.add_worker("Ann", frequency)
				self.church.run_all(*paid)
				self.church.add_worker("New", frequency, start)
				self.assert_suggested(payday)
				self.assertEqual(self.church.get_due(payday)["New"], get_days(*days))

	def test_the_only_new_worker_by_the_week_gets_a_payday_of_their_own(self):
		self.church.add_worker("Pastor", MONTHLY)
		self.church.run_all(*MONTH_ENDS[:3])
		self.church.add_worker("Custodian", WEEKLY, "2026-03-16")

		self.assert_suggested("2026-03-20")
		self.assert_due("2026-03-20", Custodian=("2026-03-16", "2026-03-20"))

	def test_somebody_who_left_stays_due_for_their_last_days_only(self):
		pastor = self.church.add_worker("Pastor", MONTHLY)
		self.church.add_worker("Ann", MONTHLY)
		self.church.run_all(*MONTH_ENDS[:3])
		pastor.end_date = "2026-03-12"
		self.assert_due("2026-03-31", Pastor=("2026-03-01", "2026-03-12"), Ann=("2026-03-01", "2026-03-31"))

		self.church.run("2026-03-31")
		self.assert_due("2026-04-30", Ann=("2026-04-01", "2026-04-30"))

	def test_somebody_who_left_a_church_that_pays_later_is_still_paid(self):
		"""The custodian is paid a week after the work, beside a monthly pastor."""
		custodian = self.church.add_worker("Custodian", WEEKLY)
		self.church.add_worker("Pastor", MONTHLY)
		payday = getdate("2026-01-30")
		while payday <= getdate("2026-03-13"):
			self.church.run(payday, Custodian=(str(add_days(payday, -13)), str(add_days(payday, -7))))
			payday = add_days(payday, 7)
		custodian.end_date = "2026-03-10"

		self.assert_suggested("2026-03-20")
		self.assert_due("2026-03-20", Custodian=("2026-03-07", "2026-03-10"))

	def test_somebody_who_comes_back_starts_like_a_new_worker(self):
		pastor = self.church.add_worker("Pastor", MONTHLY)
		self.church.add_worker("Custodian", WEEKLY, "2026-08-29")
		self.church.run_all(*MONTH_ENDS)
		pastor.start_date = "2026-09-08"
		self.church.run_all("2026-09-04")

		self.assertNotIn("Pastor", self.church.get_due("2026-09-11"))
		self.assertEqual(self.church.get_due("2026-09-25")["Pastor"], get_days("2026-09-08", "2026-09-30"))

	def test_a_change_of_how_often_paid_leaves_no_day_out(self):
		for frequency, paid, days in (
			(WEEKLY, ("2026-02-27", "2026-03-06", "2026-03-13"), ("2026-03-14", "2026-03-31")),
			(WEEKLY, ("2026-03-13", "2026-03-20", "2026-03-27"), ("2026-03-28", "2026-03-31")),
			(TWICE_A_MONTH, HALVES[2:6], ("2026-03-16", "2026-03-31")),
		):
			with self.subTest(frequency=frequency, last=paid[-1]):
				self.church = PaydayChurch()
				worker = self.church.add_worker("Ann", frequency)
				self.church.run_all(*paid)
				worker.pay_frequency = MONTHLY
				self.assert_suggested("2026-03-31")
				self.assertEqual(self.church.run("2026-03-31"), {"Ann": get_days(*days)})
				self.assert_due("2026-04-30", Ann=("2026-04-01", "2026-04-30"))


class TestSixteenMonths(PaydayTest):
	"""Whoever follows the suggestions pays for each day once, whatever the workers' kinds are."""

	KINDS = (WEEKLY, EVERY_OTHER_WEEK, TWICE_A_MONTH, MONTHLY)
	FIRST_PAYDAYS = ("2026-01-02", "2026-01-15", "2026-01-20", "2026-01-30")

	def test_one_kind_of_worker(self):
		for kind in self.KINDS:
			for first in self.FIRST_PAYDAYS:
				self.assert_paid_once((kind,), first)

	def test_months_and_halves_beside_workers_who_are_paid_by_the_week(self):
		for weekly in DAYS:
			for others in ((MONTHLY,), (TWICE_A_MONTH,), (MONTHLY, TWICE_A_MONTH)):
				self.assert_paid_once((weekly, *others), "2026-01-30")

	def test_two_halves_that_share_a_payday_are_both_paid(self):
		"""February 15, 2027 is a payday of the other one, and the last before both halves of the month end."""
		self.assert_paid_once((EVERY_OTHER_WEEK, TWICE_A_MONTH), "2026-11-09")

	def test_every_kind_together(self):
		self.assert_paid_once(self.KINDS, "2026-01-30")

	def assert_paid_once(self, kinds: tuple, first: str) -> None:
		self.church = PaydayChurch()
		for kind in kinds:
			self.church.add_worker(kind, kind)
		self.church.run(first)
		runs = self.follow_suggestions("2027-04-30")
		with self.subTest(kinds=kinds, first=first):
			self.assertTrue(all(payday.weekday() < 5 for payday in runs))
			self.assertTrue(all(runs.values()), "somebody is due on each suggested payday")
			for kind in kinds:
				periods = [days[kind] for days in runs.values() if kind in days]
				for (_start, end), (start, _end) in pairwise(periods):
					self.assertEqual(start, add_days(end, 1))
				self.assertGreaterEqual(periods[-1][1], getdate("2027-04-01"))
