# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

import frappe

from churchit.tests.helpers import RollbackEachTest, force_single_church
from churchit.tests.payroll_helpers import (
	INCOME_TAX,
	WAGES,
	make_employer,
	make_run,
	make_worker,
	submit_run,
	type_amounts,
)


class TestYearTotals(RollbackEachTest):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		force_single_church()
		cls.employer = make_employer()
		cls.worker = make_worker(cls.employer)

	def pay(self, payday, *lines, run_type="Regular", worker=None):
		"""The final pay slip of the worker on *payday*, with *lines*."""
		worker = worker or self.worker
		run = make_run(frappe.get_doc("Cit Payroll Employer", worker.employer), payday, run_type)
		type_amounts(run, worker, *lines)
		submit_run(run)
		return frappe.get_doc("Cit Pay Slip", {"pay_run": run.name, "worker": worker.name})

	def assert_year(self, slip, **expected):
		"""*expected* is {item: (amount of this payday, amount of the year)}, which names every item."""
		rows = {row.item: (row.amount, row.year_amount) for row in slip.get_year_lines()}
		self.assertEqual(rows, expected)

	def test_the_year_counts_up_to_its_own_payday_and_starts_in_january(self):
		self.pay("2025-12-31", WAGES)
		january = self.pay("2026-01-30", WAGES, INCOME_TAX)
		february = self.pay("2026-02-27", WAGES)
		self.pay("2026-03-31", WAGES)

		self.assert_year(january, **{"Wages": (1000, 1000), "Income Tax": (200, 200)})
		self.assert_year(february, **{"Wages": (1000, 2000), "Income Tax": (None, 200)})

	def test_the_year_follows_the_tax_year_of_the_employer(self):
		employer = make_employer("_Test July Church", tax_year_starts_on="2020-07-01")
		worker = make_worker(employer, "_Test July Worker")
		for payday in ("2026-01-30", "2026-06-30"):
			last_year = self.pay(payday, WAGES, worker=worker)

		self.assert_year(last_year, Wages=(1000, 2000))
		self.assert_year(self.pay("2026-07-01", WAGES, worker=worker), Wages=(1000, 1000))

	def test_two_spellings_of_one_item_are_one_line(self):
		"""Capitals and spaces make no other item, and neither does another payee. Another kind does."""
		share = ("Pension", "Church's Share", 7)
		self.pay("2026-01-30", WAGES, ("Pension", "Withheld", 10, "Old Fund"), share)
		slip = self.pay("2026-02-27", WAGES, (" PENSION", "Withheld", 5, "New Fund"))

		rows = [(row.item, row.kind, row.amount, row.year_amount) for row in slip.get_year_lines()]
		self.assertEqual(rows[1:], [("PENSION", "Withheld", 5, 15), ("Pension", "Church's Share", None, 7)])

	def test_a_canceled_slip_and_another_worker_do_not_count(self):
		canceled = self.pay("2026-01-30", WAGES)
		frappe.get_doc("Cit Pay Run", canceled.pay_run).cancel()
		make_worker(self.employer, "_Test Colleague", WAGES)

		self.assert_year(self.pay("2026-02-27", WAGES), Wages=(1000, 1000))

	def test_an_opening_run_counts_whenever_it_is_typed(self):
		slip = self.pay("2026-03-31", WAGES)
		self.pay("2026-02-28", ("Wages", "Pay", 2000), run_type="Opening")

		self.assert_year(slip, Wages=(1000, 3000))

	def test_a_correction_counts_in_the_year_of_the_payday_that_it_puts_right(self):
		self.pay("2025-12-31", WAGES)
		correction = self.pay("2025-12-31", ("Wages", "Pay", 50), run_type="Correction")

		self.assert_year(correction, Wages=(50, 1050))
		self.assert_year(self.pay("2026-01-30", WAGES), Wages=(1000, 1000))

	def test_a_slip_prints_the_same_totals_after_a_correction_of_its_payday(self):
		"""The worker already has that slip on paper. The Correction and every later payday count it."""
		slip = self.pay("2026-01-30", WAGES)
		correction = self.pay("2026-01-30", ("Wages", "Pay", 50), run_type="Correction")

		self.assert_year(slip, Wages=(1000, 1000))
		self.assert_year(correction, Wages=(50, 1050))
		self.assert_year(self.pay("2026-02-27", WAGES), Wages=(1000, 2050))
