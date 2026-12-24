# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

from unittest import TestCase

import frappe
from frappe.utils import getdate

from churchit.cit_payroll.periods import (
	EVERY_OTHER_WEEK,
	MONTHLY,
	TWICE_A_MONTH,
	WEEKLY,
	clip_to_employment,
	get_ends,
	get_first_period,
	get_next_period,
)
from churchit.tests.payday_church import get_days


class TestPeriods(TestCase):
	def test_the_first_payday_pays_for_the_days_just_before_it(self):
		"""A payday in the first week of a month pays for the month before."""
		for frequency, payday, start, end in (
			(WEEKLY, "2026-06-05", "2026-05-30", "2026-06-05"),
			(EVERY_OTHER_WEEK, "2026-06-05", "2026-05-23", "2026-06-05"),
			(TWICE_A_MONTH, "2026-06-05", "2026-05-16", "2026-05-31"),
			(TWICE_A_MONTH, "2026-06-15", "2026-06-01", "2026-06-15"),
			(TWICE_A_MONTH, "2026-02-27", "2026-02-16", "2026-02-28"),
			(MONTHLY, "2026-01-05", "2025-12-01", "2025-12-31"),
			(MONTHLY, "2026-02-27", "2026-02-01", "2026-02-28"),
			(MONTHLY, "2028-02-29", "2028-02-01", "2028-02-29"),
		):
			with self.subTest(frequency=frequency, payday=payday):
				self.assertEqual(get_first_period(frequency, getdate(payday)), get_days(start, end))

	def test_the_next_period_is_as_long_as_the_last_one(self):
		for frequency, last_day, start, end in (
			(WEEKLY, "2026-01-30", "2026-01-31", "2026-02-06"),
			(EVERY_OTHER_WEEK, "2026-01-30", "2026-01-31", "2026-02-13"),
			(TWICE_A_MONTH, "2026-01-31", "2026-02-01", "2026-02-15"),
			(TWICE_A_MONTH, "2026-02-15", "2026-02-16", "2026-02-28"),
			(TWICE_A_MONTH, "2026-01-25", "2026-01-26", "2026-02-10"),
			(MONTHLY, "2026-01-31", "2026-02-01", "2026-02-28"),
			(MONTHLY, "2026-01-20", "2026-01-21", "2026-02-20"),
		):
			with self.subTest(frequency=frequency, last_day=last_day):
				self.assertEqual(get_next_period(frequency, getdate(last_day)), get_days(start, end))

	def test_the_last_days_around_a_day_follow_a_known_one(self):
		for frequency, known, day, expected in (
			(WEEKLY, "2026-01-02", "2026-03-04", ["2026-02-27", "2026-03-06"]),
			(EVERY_OTHER_WEEK, "2026-01-02", "2026-03-04", ["2026-02-27", "2026-03-13"]),
			(TWICE_A_MONTH, "2026-06-30", "2026-02-20", ["2026-02-15", "2026-02-28"]),
			(TWICE_A_MONTH, "2026-06-25", "2026-02-20", ["2026-02-10", "2026-02-25"]),
			(MONTHLY, "2026-02-28", "2026-03-04", ["2026-02-28", "2026-03-31"]),
			(MONTHLY, "2026-06-20", "2026-03-04", ["2026-02-20", "2026-03-20"]),
		):
			ends = get_ends(frequency, getdate(known), getdate(day))
			before = [end for end in ends if end < getdate(day)]
			after = [end for end in ends if end >= getdate(day)]
			with self.subTest(frequency=frequency, known=known):
				self.assertEqual([before[-1], after[0]], [getdate(end) for end in expected])
				self.assertGreaterEqual(min(len(before), len(after)), 2)

	def test_days_before_the_start_date_and_after_the_end_date_are_not_paid(self):
		worker = frappe._dict(pay_frequency=MONTHLY, start_date="2026-02-10", end_date="2026-03-12")
		for month, expected in (
			(("2026-01-01", "2026-01-31"), ("2026-02-10", "2026-02-28")),
			(("2026-02-01", "2026-02-28"), ("2026-02-10", "2026-02-28")),
			(("2026-03-01", "2026-03-31"), ("2026-03-01", "2026-03-12")),
		):
			with self.subTest(month=month):
				self.assertEqual(clip_to_employment(worker, *get_days(*month)), get_days(*expected))
