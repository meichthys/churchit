# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

import frappe
from frappe.desk.form.save import discard
from frappe.utils import add_days, getdate, today

from churchit.cit_payroll.doctype.cit_payroll_due_item.cit_payroll_due_item import (
	record_as_done,
	set_due_date,
)
from churchit.cit_payroll.due_items import DUE_ITEM, get_money_owed
from churchit.cit_payroll.run_view import get_run_view
from churchit.tests.helpers import RollbackEachTest
from churchit.tests.payroll_helpers import (
	INCOME_TAX,
	WAGES,
	get_balance,
	make_employer,
	make_run,
	make_worker,
	pay,
	submit_run,
	type_amounts,
)


class TestPayrollDueItem(RollbackEachTest):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.employer = make_employer("_Test Due Item Church")
		cls.worker = make_worker(cls.employer, "_Test Anna", WAGES, INCOME_TAX)

	def get_item(self, run, docstatus: int = 0):
		return frappe.get_doc(DUE_ITEM, {"pay_run": run.name, "docstatus": docstatus})

	def test_two_spellings_of_one_payee_are_one_payment(self):
		"""Money without an Owed To is not listed: the run names it as already paid."""
		ben = make_worker(self.employer, "_Test Ben")
		run = make_run(self.employer, "2026-01-30")
		type_amounts(
			run,
			ben,
			WAGES,
			("Income Tax", "Withheld", 90, "tax  office "),
			("Employer Tax", "Church's Share", 30, "TAX OFFICE"),
			("State Tax", "Withheld", 40),
			("Insurance", "Church's Share", 12.5),
			("Holiday Hours", "Shown Only", 8),
		)
		view = get_run_view(run)
		run = submit_run(run)

		self.assertEqual([(row["owed_to"], row["amount"]) for row in view["owed"]], [("Tax Office", 320)])
		self.assertEqual(view["already_paid"], 52.5)
		item = self.get_item(run)
		self.assertEqual((item.item_type, item.title, item.amount), ("Payment", "Tax Office", 320))

	def test_recording_a_payment_keeps_its_day_and_number_and_moves_no_fund(self):
		"""The run already took the money. A payment recorded by mistake goes back on the list."""
		run = pay(self.worker, "2026-01-30")
		item = self.get_item(run)
		balance = get_balance(self.employer)
		set_due_date(item.name, "2026-02-15")
		record_as_done(item.name, "2026-02-10", " ABC 123 ")

		item.reload()
		self.assertEqual((item.docstatus, item.done_on), (1, getdate("2026-02-10")))
		self.assertEqual(item.confirmation_number, "ABC 123")
		self.assertEqual(get_balance(self.employer), balance)

		item.cancel()
		again = self.get_item(run)
		self.assertEqual((again.title, again.amount), ("Tax Office", 200))
		self.assertEqual((again.due_date, again.done_on), (getdate("2026-02-15"), None))
		self.assertFalse(again.confirmation_number)
		self.assertEqual(get_balance(self.employer), balance)
		self.assertTrue(get_run_view(run)["can_cancel"])

	def test_a_payment_is_recorded_on_its_day_and_not_before(self):
		item = self.get_item(pay(self.worker, "2026-01-30"))

		with self.assertRaisesRegex(frappe.ValidationError, "not before"):
			record_as_done(item.name, add_days(today(), 1))
		with self.assertRaisesRegex(frappe.ValidationError, "Type the day"):
			frappe.get_doc(DUE_ITEM, item.name).submit()

	def test_nobody_discards_what_is_still_to_pay(self):
		"""Frappe offers Discard on every draft, and an open payment is one."""
		item = self.get_item(pay(self.worker, "2026-01-30"))

		with self.assertRaisesRegex(frappe.ValidationError, "stays on the list"):
			discard(DUE_ITEM, item.name)

	def test_the_number_card_adds_up_only_what_is_still_to_pay(self):
		before = get_money_owed()["value"]
		january = pay(self.worker, "2026-01-30")
		pay(self.worker, "2026-02-27", WAGES, ("Income Tax", "Withheld", 210, "Tax Office"))
		self.assertEqual(get_money_owed()["value"], before + 410)

		record_as_done(self.get_item(january).name, "2026-02-10")
		self.assertEqual(get_money_owed()["value"], before + 210)
