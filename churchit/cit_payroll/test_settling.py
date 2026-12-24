# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

import frappe
from frappe.utils import getdate

from churchit.cit_payroll.periods import MONTHLY, TWICE_A_MONTH, WEEKLY
from churchit.cit_payroll.test_turns import HALVES, MONTH_ENDS, PaydayTest
from churchit.cit_payroll.turns import get_turns
from churchit.tests.helpers import RollbackEachTest
from churchit.tests.payday_church import SKIP, PaydayChurch, get_days
from churchit.tests.payroll_helpers import get_slip, make_employer, make_worker, pay

GIFT = "Christmas Gift"


class TestSettling(PaydayTest):
	"""What a payday without the regular pay means for the days after it."""

	def test_a_gift_on_another_day_leaves_the_payday_as_it_is(self):
		for frequency, paid, gift_day, payday, days in (
			(MONTHLY, ("2026-10-30", "2026-11-30"), "2026-12-11", "2026-12-31", ("2026-12-01", "2026-12-31")),
			(
				TWICE_A_MONTH,
				("2026-10-30", "2026-11-13", "2026-11-30"),
				"2026-12-04",
				"2026-12-15",
				("2026-12-01", "2026-12-15"),
			),
			(
				WEEKLY,
				("2026-11-20", "2026-11-27", "2026-12-04"),
				"2026-12-07",
				"2026-12-11",
				("2026-12-05", "2026-12-11"),
			),
			# Before the first regular pay.
			(MONTHLY, (), "2026-01-15", "2026-01-30", ("2026-01-01", "2026-01-31")),
		):
			with self.subTest(frequency=frequency, gift_day=gift_day):
				self.church = PaydayChurch()
				self.church.add_worker("Ann", frequency)
				self.church.run_all(*paid)
				self.church.run(gift_day, Ann=GIFT)
				self.assert_due(payday, Ann=days)
				if paid:
					self.assert_suggested(payday)

	def test_a_gift_as_often_as_the_regular_pay_settles_nothing(self):
		self.church.add_worker("Pastor", MONTHLY)
		for gift_day, payday in zip(HALVES[1::2], HALVES[2::2], strict=False):
			self.church.run(gift_day, Pastor=GIFT)
			self.assertEqual(list(self.church.run(payday)), ["Pastor"])

	def test_an_extra_run_shortly_before_the_payday_skips_nobody(self):
		"""Neither somebody who gets a gift on it, nor somebody whom the treasurer took off it."""
		for name in ("Ann", "Ben"):
			self.church.add_worker(name, TWICE_A_MONTH)
		self.church.add_worker("Leaver", TWICE_A_MONTH, end_date="2026-04-10")
		self.church.run_all(*HALVES)
		self.church.run("2026-04-13", Ann=SKIP, Ben=GIFT)

		half = ("2026-04-01", "2026-04-15")
		self.assert_suggested("2026-04-15")
		self.assert_due("2026-04-15", Ann=half, Ben=half)

	def test_a_skipped_period_does_not_come_back(self):
		for frequency, paid, skipped, extra_day in (
			(TWICE_A_MONTH, HALVES[:3], "2026-02-13", "2026-02-18"),
			(MONTHLY, MONTH_ENDS, "2026-04-30", "2026-05-04"),
		):
			with self.subTest(frequency=frequency):
				self.church = PaydayChurch()
				for name in ("Ann", "Ben"):
					self.church.add_worker(name, frequency)
				self.church.run_all(*paid)
				self.church.run(skipped, Ben=SKIP)
				self.assert_due(extra_day)

	def test_a_skip_on_an_early_payday_counts_when_the_others_are_paid(self):
		"""Christmas Eve in place of December 31. With as many skipped as paid nobody can tell, so Ben stays due."""
		for others, expected in ((["Ann", "Cara"], []), (["Ann"], ["Ben"])):
			with self.subTest(others=others):
				self.church = PaydayChurch()
				for name in (*others, "Ben"):
					self.church.add_worker(name, MONTHLY)
				self.church.run_all("2026-09-30", "2026-10-30", "2026-11-30")
				self.church.run("2026-12-23", Ben=SKIP)
				self.assertEqual(list(self.church.get_due("2026-12-31")), expected)

	def test_sick_pay_in_place_of_the_wages_settles_the_month(self):
		self.church.add_worker("Pastor", MONTHLY)
		self.church.run_all(*MONTH_ENDS[:2])
		self.church.run("2026-02-27", Pastor="Sick Pay")

		self.assert_due("2026-03-06")
		self.assert_due("2026-03-31", Pastor=("2026-03-01", "2026-03-31"))


class TestSettlingTypedPay(RollbackEachTest):
	"""A worker without Regular Pay, whose hours the treasurer types each time."""

	def test_the_words_of_the_last_slips_tell_the_pay_from_a_gift(self):
		employer = make_employer("_Test Settling Church")
		worker = make_worker(employer, "_Test Hourly", pay_frequency=TWICE_A_MONTH)
		for payday, hours in (("2026-10-30", 20), ("2026-11-13", 22), ("2026-11-30", 24)):
			run = pay(worker, payday, (f"Wages, {hours} hours", "Pay", hours * 15))
			self.assertEqual(get_slip(run, worker).settles_period, 1)

		gift = pay(worker, "2026-12-04", (GIFT, "Pay", 100))
		self.assertEqual(get_slip(gift, worker).settles_period, 0)
		worker = frappe.get_doc("Cit Payroll Worker", worker.name)
		turn = get_turns(employer.name, getdate("2026-12-15")).get_turn(worker)
		self.assertEqual((turn.days, turn.is_due), (get_days("2026-12-01", "2026-12-15"), True))
