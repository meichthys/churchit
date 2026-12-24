# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

import frappe

from churchit.tests.helpers import RollbackEachTest
from churchit.tests.payroll_helpers import (
	WAGES,
	get_slip,
	make_employer,
	make_run,
	make_worker,
	pay,
	type_amounts,
)


class TestPaySlip(RollbackEachTest):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.employer = make_employer("_Test Pay Slip Church")
		cls.worker = make_worker(cls.employer, "_Test Anna")

	def test_nobody_changes_a_slip_without_its_run(self):
		"""Not even Administrator: a slip that changes alone would no longer match the run's money."""
		run = make_run(self.employer, "2026-01-30")
		type_amounts(run, self.worker, WAGES)
		self.assert_refused(run, "save", "submit")
		with self.assertRaisesRegex(frappe.PermissionError, "Open the pay run to change a pay slip"):
			frappe.copy_doc(get_slip(run, self.worker)).insert()

		self.assert_refused(pay(self.worker, "2026-02-27", WAGES), "save", "cancel")

	def assert_refused(self, run, *actions: str) -> None:
		for action in actions:
			with self.assertRaisesRegex(frappe.PermissionError, "Open the pay run to change a pay slip"):
				get_slip(run, self.worker).run_method(action)

	def test_the_sums_follow_the_lines(self):
		"""What is only shown counts in no sum, and nobody can send other sums than the lines have."""
		run = make_run(self.employer, "2026-01-30")
		type_amounts(
			run,
			self.worker,
			("Wages", "Pay", 1000.1),
			("Housing", "Pay", 500.2),
			("Income Tax", "Withheld", 100.05, "Tax Office"),
			("Tax Credit", "Withheld", -20, "Tax Office"),
			("Pension", "Church's Share", 75.03, "Pension Fund"),
			("Value of the House", "Shown Only", 900),
			gross_pay=5,
			take_home_pay=5,
		)

		slip = get_slip(run, self.worker)
		self.assertEqual(
			(slip.gross_pay, slip.withheld, slip.take_home_pay, slip.church_share),
			(1500.3, 80.05, 1420.25, 75.03),
		)

	def test_a_period_that_ends_before_it_starts_is_refused(self):
		run = make_run(self.employer, "2026-01-30")
		with self.assertRaisesRegex(frappe.ValidationError, "Pay Period To cannot be before"):
			type_amounts(run, self.worker, WAGES, period_to="2025-12-31")
