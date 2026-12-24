# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

from datetime import date

import frappe
from frappe.utils import add_days, getdate, today

from churchit.cit_payroll.doctype.cit_payroll_due_item.cit_payroll_due_item import (
	record_as_done,
	set_due_date,
)
from churchit.cit_payroll.due_items import DUE_ITEM
from churchit.cit_payroll.run_view import get_run_view
from churchit.cit_payroll_us.due_dates import get_business_day, get_deposit_day, get_filing_day, get_quarter
from churchit.cit_payroll_us.test_pack import HOUSING, MINISTRY_PAY, STATE_TAX, PastorTest
from churchit.tests.helpers import RollbackEachTest
from churchit.tests.payroll_helpers import make_run, make_worker, pay, submit_run, type_amounts


class TestDueDates(RollbackEachTest):
	def test_the_deposit_days_of_publication_509(self):
		"""Publication 509 (2027) lists the days for the pay of December 2026 to November 2027."""
		listed = "1-15 2-16 3-15 4-15 5-17 6-15 7-15 8-16 9-15 10-15 11-15 12-15"
		paydays = [date(2026, 12, 31), *(date(2027, month, 28) for month in range(1, 12))]
		self.assertEqual(
			[get_deposit_day(day) for day in paydays],
			[date(2027, *map(int, day.split("-"))) for day in listed.split()],
		)

	def test_a_quarter_is_filed_by_the_end_of_the_next_month(self):
		first, last = get_quarter(date(2027, 2, 10))
		self.assertEqual(
			(first, last, get_filing_day(last)), (date(2027, 1, 1), date(2027, 3, 31), date(2027, 4, 30))
		)
		# July 31, 2027 is a Saturday, October 31, 2027 a Sunday.
		self.assertEqual(get_filing_day(date(2027, 6, 30)), date(2027, 8, 2))
		self.assertEqual(get_filing_day(date(2027, 9, 30)), date(2027, 11, 1))

	def test_a_holiday_of_the_next_year_can_be_in_december(self):
		"""January 1, 2028 is a Saturday, so offices close on Friday, December 31, 2027."""
		self.assertEqual(get_business_day(date(2027, 12, 31)), date(2028, 1, 3))
		self.assertEqual(get_business_day(date(2028, 4, 15)), date(2028, 4, 18), "April 17: Emancipation Day")


class TestPaymentsAndForms(PastorTest):
	"""A pastor who is paid on January 15 and 29, 2027, with federal and state tax each time."""

	def setUp(self):
		super().setUp()
		self.pastor = self.make_pastor(MINISTRY_PAY, HOUSING, STATE_TAX, no_state_tax=0)
		self.pastor.pay_frequency = "Twice a Month"
		self.pastor.save()

	def get_items(self, **filters):
		return frappe.get_all(
			DUE_ITEM,
			filters={"employer": self.employer.name, **filters},
			fields=["name", "title", "due_date", "docstatus"],
			order_by="due_date, name",
		)

	def get_forms(self, title: str, docstatus: int = 0):
		return [
			(item.title, item.due_date)
			for item in self.get_items(title=("like", f"{title}%"), docstatus=docstatus)
		]

	def test_two_runs_for_the_same_due_date_are_one_payment(self):
		pay(self.pastor, "2027-01-15")
		run = make_run(self.employer, "2027-01-29")
		owed = {row["owed_to"]: row for row in get_run_view(run)["owed"]}
		irs, state = owed["IRS"], owed["Arizona"]
		self.assertEqual((irs["due_date"], irs["total_due"]), (date(2027, 2, 16), 2 * irs["amount"]))
		self.assertEqual((state["due_date"], state["total_due"]), (None, 160))
		self.assertEqual(state["paydays"], [date(2027, 1, 15)])

		run = submit_run(run)
		irs, state, form = get_run_view(run)["due_items"]
		self.assertIn("EFTPS", irs.note)
		self.assertEqual(
			(form.title, form.due_date), ("Form 941 for January to March 2027", date(2027, 4, 30))
		)
		record_as_done(irs.name, "2026-12-20", "123", together=[item.name for item in irs.together])
		self.assertEqual(len(self.get_items(title="IRS", docstatus=1)), 2)
		self.assertFalse(self.get_items(title="IRS", docstatus=0))

		set_due_date(state.name, "2027-04-30", together=[item.name for item in state.together])
		self.assertEqual({item.due_date for item in self.get_items(title="Arizona")}, {date(2027, 4, 30)})

	def test_one_payment_for_two_runs_brings_one_reminder(self):
		pay(self.pastor, "2027-01-15")
		pay(self.pastor, "2027-01-29")
		items = [frappe.get_doc(DUE_ITEM, item.name) for item in self.get_items(title="IRS")]
		self.assertEqual(sorted(item.is_first_of_its_payment for item in items), [False, True])

	def test_a_payment_takes_along_only_what_it_covers(self):
		"""The amounts on the page were those of a moment ago, so what is not part of the payment is refused."""
		irs, state, _form = get_run_view(pay(self.pastor, "2027-01-15"))["due_items"]
		with self.assertRaisesRegex(frappe.ValidationError, "changed while this page was open"):
			record_as_done(irs.name, "2026-12-20", together=[state.name])

	def test_a_quarter_has_one_form_941_from_the_first_tax_on(self):
		first = pay(self.pastor, "2027-01-15")
		second = pay(self.pastor, "2027-01-29")
		self.assertEqual(len(self.get_forms("Form 941")), 1)

		second.cancel()
		self.assertEqual(len(self.get_forms("Form 941")), 1, "the first run still needs it")
		frappe.get_doc("Cit Pay Run", first.name).cancel()
		self.assertFalse(self.get_forms("Form 941"))

	def test_a_filed_form_941_does_not_come_back(self):
		pay(self.pastor, "2027-01-15")
		form = self.get_items(title=("like", "Form 941%"))[0]
		record_as_done(form.name, "2026-12-20")
		pay(self.pastor, "2027-01-29")
		self.assertFalse(self.get_forms("Form 941"))

	def test_a_church_that_withholds_nothing_files_no_form_941(self):
		answers = frappe.get_doc("Cit US Tax Answers", {"worker": self.pastor.name})
		answers.withhold_federal_tax = 0
		answers.save()
		run = pay(self.pastor, "2027-01-15")
		self.assertFalse(self.get_forms("Form 941"))
		run.cancel()

		self.employer.reload().update({"us_filed_941": 1}).save()
		pay(self.pastor, "2027-01-15")
		self.assertTrue(self.get_forms("Form 941"), "it filed one before, so it files each quarter")

	def test_a_church_that_pays_another_way_gets_no_dates(self):
		self.employer.reload().update({"us_pays_irs": "Another Way"}).save()
		items = get_run_view(pay(self.pastor, "2027-01-15"))["due_items"]
		self.assertEqual([(item.title, item.due_date) for item in items], [("IRS", None), ("Arizona", None)])

	def test_another_answer_about_the_irs_changes_what_is_still_open(self):
		pay(self.pastor, "2027-01-15")
		self.employer.reload().update({"us_pays_irs": "Another Way"}).save()
		self.assertFalse(self.get_forms("Form 941"))
		self.assertEqual([item.due_date for item in self.get_items(title="IRS")], [None])

		self.employer.update({"us_pays_irs": "Each Month"}).save()
		self.assertTrue(self.get_forms("Form 941"))
		self.assertEqual([item.due_date for item in self.get_items(title="IRS")], [date(2027, 2, 16)])

		self.employer.update({"calculation": "Record Only"}).save()
		self.assertFalse(self.get_forms("Form 941"))
		self.assertEqual([item.due_date for item in self.get_items(title="IRS")], [date(2027, 2, 16)])

	def test_a_due_date_that_somebody_typed_stays(self):
		pay(self.pastor, "2027-01-15")
		[irs] = self.get_items(title="IRS")
		set_due_date(irs.name, "2027-01-20")
		self.employer.reload().update({"us_pays_irs": "Another Way"}).save()
		self.assertEqual([item.due_date for item in self.get_items(title="IRS")], [date(2027, 1, 20)])

	def test_a_correction_is_due_after_the_day_that_it_is_made(self):
		"""The money for the IRS is taken today, however long ago the payday was."""
		pay(self.pastor, "2026-01-15")
		run = make_run(self.employer, "2026-01-15", "Correction")
		type_amounts(run, self.pastor, ("Federal Tax Correction", "Withheld", 25, "IRS"))
		expected = get_deposit_day(getdate())
		[owed] = get_run_view(run)["owed"]
		self.assertEqual(owed["due_date"], expected)
		submit_run(run)
		self.assertEqual([item.due_date for item in self.get_items(pay_run=run.name)], [expected])

	def test_the_state_hears_of_a_new_worker(self):
		"""Somebody who started before the church added its payroll was reported some other way."""
		self.assertFalse(self.get_forms("New Hire Report"))
		phoebe = make_worker(self.employer, "_Test Phoebe", start_date="2027-03-01")
		self.assertEqual(
			self.get_forms("New Hire Report"), [("New Hire Report for _Test Phoebe", date(2027, 3, 21))]
		)
		phoebe.start_date = "2027-03-08"
		phoebe.save()
		self.assertEqual([due for _title, due in self.get_forms("New Hire Report")], [date(2027, 3, 28)])

		phoebe.delete()
		self.assertFalse(self.get_forms("New Hire Report"))

	def test_a_worker_who_comes_back_much_later_is_a_new_hire_again(self):
		phoebe = make_worker(self.employer, "_Test Phoebe", start_date=today())
		record_as_done(self.get_items(title=("like", "New Hire%"))[0].name, today())
		phoebe.start_date = add_days(today(), 30)
		phoebe.save()
		self.assertFalse(self.get_forms("New Hire Report"))

		phoebe.start_date = add_days(today(), 90)
		phoebe.save()
		self.assertEqual(len(self.get_forms("New Hire Report")), 1)
