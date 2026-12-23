# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

from frappe.utils import add_months, get_last_day, getdate

from churchit.cit_payroll.doctype.cit_pay_run.cit_pay_run import CitPayRun
from churchit.cit_payroll.paydays import PaydayPattern, get_payday_in_month
from churchit.cit_payroll.periods import EVERY_OTHER_WEEK, MONTHLY, TWICE_A_MONTH, WEEKLY
from churchit.cit_payroll.slip_window import get_new_run_values
from churchit.tests.helpers import RollbackEachTest
from churchit.tests.payroll_helpers import (
	WAGES,
	get_slip,
	make_employer,
	make_run,
	make_worker,
	pay,
	submit_run,
	type_amounts,
)

GIFT = ("Christmas Gift", "Pay", 250)


def get_pattern(frequency: str, *paid: tuple[str, str]) -> PaydayPattern:
	"""What *paid*, the (payday, last day of the period) of earlier slips with the newest first, shows."""
	pairs = [(getdate(payday), getdate(end)) for payday, end in paid]
	return PaydayPattern(frequency, pairs, [end for _payday, end in pairs])


class TestPaydayPattern(RollbackEachTest):
	def assert_next(self, pattern: PaydayPattern, end: str, payday: str) -> None:
		"""After its last period, *pattern* has one up to *end*, which *payday* pays for."""
		following = pattern.get_end_after(pattern.paid[0][1])
		with self.subTest(frequency=pattern.frequency, paid=pattern.paid):
			self.assertEqual((following, pattern.get_payday(following)), (getdate(end), getdate(payday)))

	def test_the_next_payday_follows_the_last_one_and_stays_off_the_weekend(self):
		for frequency, paid, end, payday in (
			(WEEKLY, ("2026-06-05", "2026-06-05"), "2026-06-12", "2026-06-12"),
			(WEEKLY, ("2026-06-05", "2026-05-29"), "2026-06-05", "2026-06-12"),
			(EVERY_OTHER_WEEK, ("2026-06-05", "2026-06-05"), "2026-06-19", "2026-06-19"),
			(TWICE_A_MONTH, ("2026-06-15", "2026-06-15"), "2026-06-30", "2026-06-30"),
			(TWICE_A_MONTH, ("2026-07-31", "2026-07-31"), "2026-08-15", "2026-08-14"),
			(MONTHLY, ("2026-01-30", "2026-01-31"), "2026-02-28", "2026-02-27"),
			(MONTHLY, ("2026-06-15", "2026-06-30"), "2026-07-31", "2026-07-15"),
			(MONTHLY, ("2026-06-10", "2026-05-31"), "2026-06-30", "2026-07-10"),
		):
			self.assert_next(get_pattern(frequency, paid), end, payday)

	def test_a_payday_that_moved_for_a_holiday_does_not_move_the_ones_after_it(self):
		"""Christmas Day 2026 is a Friday, and Memorial Day a Monday."""
		for frequency, paid, end, payday in (
			(
				WEEKLY,
				(("2026-12-24", "2026-12-25"), ("2026-12-18", "2026-12-18"), ("2026-12-11", "2026-12-11")),
				"2027-01-01",
				"2027-01-01",
			),
			(
				EVERY_OTHER_WEEK,
				(("2026-05-26", "2026-05-25"), ("2026-05-11", "2026-05-11"), ("2026-04-27", "2026-04-27")),
				"2026-06-08",
				"2026-06-08",
			),
			(
				MONTHLY,
				(("2026-12-23", "2026-12-31"), ("2026-11-30", "2026-11-30"), ("2026-10-30", "2026-10-31")),
				"2027-01-31",
				"2027-01-29",
			),
		):
			self.assert_next(get_pattern(frequency, *paid), end, payday)

	def test_a_payday_before_a_weekend_does_not_move_the_ones_after_it(self):
		"""Over two years, the paydays stay on the church's own day of the month once six of them show it."""
		ends = [get_last_day(add_months(getdate("2026-01-01"), number)) for number in range(24)]
		for own_day in (1, 5, 10, 15, 25, 28, 30, 31):
			paydays = [get_payday_in_month(own_day, end) for end in ends]
			for number in range(6, len(ends)):
				paid = list(zip(paydays[:number], ends[:number], strict=True))[::-1]
				pattern = PaydayPattern(MONTHLY, paid, ends[:number][::-1])
				with self.subTest(own_day=own_day, month=ends[number]):
					self.assertEqual(pattern.get_payday(ends[number]), paydays[number])


class TestSuggestedPayday(RollbackEachTest):
	"""The payday that a new run starts with, from the runs in the database."""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.employer = make_employer("_Test Paydays Church")

	def make_worker(self, frequency: str, name: str = "_Test Worker", **values):
		return make_worker(self.employer, name, WAGES, pay_frequency=frequency, **values)

	def submit_runs(self, *paydays: str) -> CitPayRun:
		for payday in paydays:
			run = submit_run(make_run(self.employer, payday))
		return run

	def assert_suggested(self, payday: str | None) -> None:
		suggested = get_new_run_values(self.employer.name)["payday"]
		self.assertEqual(suggested, payday and getdate(payday))

	def test_a_run_for_one_worker_does_not_move_the_payday_of_the_church(self):
		"""Neither a gift, nor the last pay of somebody who left."""
		pastor = self.make_worker(MONTHLY, "_Test Pastor")
		custodian = self.make_worker(TWICE_A_MONTH, "_Test Custodian", end_date="2026-02-03")
		self.submit_runs("2025-12-31", "2026-01-15", "2026-01-30")
		self.assert_suggested("2026-02-13")

		run = make_run(self.employer, "2026-02-04")
		type_amounts(run, custodian, WAGES)
		type_amounts(run, pastor, GIFT)
		submit_run(run)
		self.assertEqual([get_slip(run, worker).settles_period for worker in (custodian, pastor)], [1, 0])
		self.assert_suggested("2026-02-27")

	def test_a_change_of_how_often_paid_changes_the_next_payday(self):
		worker = self.make_worker(WEEKLY)
		self.submit_runs("2026-03-20", "2026-03-27")
		worker.reload()
		worker.pay_frequency = MONTHLY
		worker.save()
		self.submit_runs("2026-04-30")

		self.assert_suggested("2026-05-29")

	def test_a_draft_counts_as_if_it_was_submitted(self):
		self.make_worker(MONTHLY)
		self.submit_runs("2026-01-30")
		make_run(self.employer, "2026-02-27")

		self.assert_suggested("2026-03-31")

	def test_an_opening_run_does_not_move_the_first_period(self):
		"""It only counts in the totals, and its payday is any day of the month that it stands for."""
		worker = self.make_worker(WEEKLY)
		pay(worker, "2026-05-15", ("Wages", "Pay", 1500), run_type="Opening")
		run = self.submit_runs("2026-05-22")

		self.assertEqual(get_slip(run, worker).period_from, getdate("2026-05-16"))

	def test_a_canceled_run_settles_nothing(self):
		self.make_worker(MONTHLY)
		self.submit_runs("2026-01-30")
		run = self.submit_runs("2026-02-27")
		self.assert_suggested("2026-03-31")

		run.cancel()
		self.assert_suggested("2026-02-27")

	def test_an_employer_without_a_run_or_a_worker_gets_no_suggestion(self):
		self.assert_suggested(None)
		worker = self.make_worker(MONTHLY)
		self.submit_runs("2026-01-30")
		worker.reload()
		worker.end_date = "2026-01-29"
		worker.save()
		self.assert_suggested(None)
