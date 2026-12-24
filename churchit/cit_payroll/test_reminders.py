# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

import frappe
from frappe.email.doctype.notification.notification import get_context
from frappe.utils import add_days, today

from churchit.cit_payroll.doctype.cit_payroll_due_item.cit_payroll_due_item import (
	record_as_done,
	set_due_date,
)
from churchit.cit_payroll.due_items import DUE_ITEM
from churchit.cit_payroll.reminders import DUE_SOON, OVERDUE, create_reminders
from churchit.tests.helpers import RollbackEachTest
from churchit.tests.payroll_helpers import INCOME_TAX, WAGES, make_employer, make_worker, pay


class TestPayrollReminders(RollbackEachTest):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		for name in (DUE_SOON, OVERDUE):
			frappe.delete_doc_if_exists("Notification", name)
		create_reminders()
		cls.worker = make_worker(make_employer("_Test Reminded Church"), "_Test Anna", WAGES, INCOME_TAX)

	def make_item(self, days: int):
		item = frappe.get_doc(DUE_ITEM, {"pay_run": pay(self.worker, "2026-01-30").name})
		set_due_date(item.name, add_days(today(), days))
		return item.reload()

	def is_reminded(self, name: str, item) -> bool:
		notification = frappe.get_doc("Notification", name)
		if item.name not in [doc.name for doc in notification.get_documents_for_today()]:
			return False
		return frappe.safe_eval(notification.condition, None, get_context(item))

	def test_each_reminder_comes_on_its_day_until_the_payment_is_recorded(self):
		item = self.make_item(5)
		self.assertTrue(self.is_reminded(DUE_SOON, item))
		self.assertFalse(self.is_reminded(OVERDUE, item))

		set_due_date(item.name, add_days(today(), -1))
		item.reload()
		self.assertFalse(self.is_reminded(DUE_SOON, item))
		self.assertTrue(self.is_reminded(OVERDUE, item))

		record_as_done(item.name, today())
		self.assertFalse(self.is_reminded(OVERDUE, item.reload()))

	def test_no_reminder_says_who_is_paid_or_how_much(self):
		item = self.make_item(-1)
		for name in (DUE_SOON, OVERDUE):
			notification = frappe.get_doc("Notification", name)
			text = " ".join(
				frappe.render_template(source, get_context(item))
				for source in (notification.subject, notification.message)
			)
			with self.subTest(name):
				self.assertIn(frappe.utils.formatdate(item.due_date, "MMMM d, yyyy"), text)
				for secret in ("Tax Office", "Anna", "200"):
					self.assertNotIn(secret, text)

	def test_the_leaders_hear_only_of_what_is_overdue(self):
		roles = {
			name: {row.receiver_by_role for row in frappe.get_doc("Notification", name).recipients}
			for name in (DUE_SOON, OVERDUE)
		}
		self.assertEqual(roles[DUE_SOON], {"Church Payroll Editor"})
		self.assertEqual(roles[OVERDUE], {"Church Payroll Editor", "Church Finance", "Church Manager"})
