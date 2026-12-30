# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

from decimal import Decimal

import frappe
from frappe.utils import add_days, getdate, today

from churchit.cit_payroll_us.doctype.cit_us_tax_answers.cit_us_tax_answers import get_answers, get_first_day
from churchit.cit_payroll_us.test_withholding import read_rates
from churchit.cit_payroll_us.withholding import MARRIED, W4, convert_old_form
from churchit.tests.helpers import RollbackEachTest
from churchit.tests.payroll_helpers import WAGES, make_answers, make_employer, make_worker, pay


class TestUSTaxAnswers(RollbackEachTest):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.employer = make_employer("_Test Answers Church")

	def test_the_newest_answers_by_the_payday_count(self):
		worker = make_worker(self.employer)
		self.assertIsNone(get_answers(worker.name, getdate("2024-12-31")))
		for day, extra in (("2025-01-01", 850), ("2025-07-01", 0)):
			make_answers(worker, from_date=day, extra_withholding=extra)
		for payday, extra in (("2025-06-30", 850), ("2025-07-01", 0), ("2026-01-31", 0)):
			self.assertEqual(get_answers(worker.name, getdate(payday)).extra_withholding, extra, payday)

	def test_a_final_pay_slip_keeps_its_answers(self):
		"""No change, no delete and no earlier record can give a past payday other answers."""
		worker = make_worker(self.employer, "_Test Worker", WAGES)
		answers = make_answers(worker, from_date="2025-01-01")
		pay(worker, "2025-01-31")

		answers.extra_withholding = 0
		self.assertRaisesRegex(frappe.ValidationError, "final pay slip", answers.save)
		self.assertRaisesRegex(frappe.ValidationError, "final pay slip", answers.delete)
		with self.assertRaisesRegex(frappe.ValidationError, "final pay slip"):
			make_answers(worker, from_date="2025-01-15")
		self.assertEqual(get_first_day(worker.name), getdate("2025-02-01"))
		make_answers(worker, from_date=get_first_day(worker.name))

		answers.reload()
		answers.state_tax_note = "2.0% of pay"
		answers.save()

	def test_what_is_missing_or_wrong_is_refused(self):
		worker = make_worker(self.employer)
		make_answers(worker, from_date="2025-01-01")
		self.assertRaisesRegex(frappe.ValidationError, "already has", make_answers, worker, "2025-01-01")
		self.assertRaises(frappe.MandatoryError, make_answers, worker, "2025-02-01", kind=None)
		with self.assertRaisesRegex(frappe.ValidationError, "day to come"):
			make_answers(worker, "2025-02-01", w4_signed_on=add_days(today(), 1))

	def test_both_forms_give_the_answers_for_the_tables(self):
		rates = read_rates(2027)["rates"]
		worker = make_worker(self.employer)
		new = make_answers(worker, "2025-01-01", credits=1200, has_two_jobs=1)
		self.assertEqual(
			new.get_w4(rates, getdate(worker.start_date)),
			W4(status=MARRIED, has_two_jobs=True, credits=Decimal(1200), extra=Decimal(850)),
		)
		old = make_answers(
			worker,
			"2025-02-01",
			w4_signed_on="2018-05-01",
			filing_status=None,
			old_marital_status="Married",
			old_allowances=3,
		)
		self.assertEqual(
			old.get_w4(rates, getdate(worker.start_date)), convert_old_form(rates, True, 3, Decimal(850))
		)
