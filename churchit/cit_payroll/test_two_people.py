# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from functools import partial
from threading import Barrier, Event

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, getdate, today

from churchit.cit_payroll.doctype.cit_payroll_due_item.cit_payroll_due_item import record_as_done
from churchit.cit_payroll.due_items import update_forms
from churchit.cit_payroll.packs import Form
from churchit.cit_payroll.slip_window import get_pay_slip, save_pay_slip
from churchit.tests.payroll_helpers import (
	INCOME_TAX,
	WAGES,
	as_line,
	get_balance,
	make_employer,
	make_run,
	make_worker,
	submit_run,
)


def do_at_once(*requests: Callable) -> list[Exception | None]:
	"""Run the *requests* at the same moment, each on its own connection. Returns the error of each, or None."""
	site, sites_path = frappe.local.site, frappe.local.sites_path
	everyone_has_read = Barrier(len(requests), timeout=30)

	def run(request: Callable) -> Exception | None:
		frappe.init(site, sites_path=sites_path)
		frappe.connect()
		try:
			# A request keeps the state of its first read, so nobody sees what another one commits after this.
			frappe.db.get_value("Cit Pay Run", {})
			everyone_has_read.wait()
			request()
			frappe.db.commit()
		except Exception as error:
			frappe.db.rollback()
			return error
		finally:
			frappe.destroy()

	with ThreadPoolExecutor(len(requests)) as threads:
		return list(threads.map(run, requests))


class TestTwoPeopleAtOnce(FrappeTestCase):
	"""Two people on one payroll at the same moment. Another connection sees only committed records, so each test
	commits its own and deletes them again."""

	EMPLOYER = "_Test Two People Church"

	def setUp(self):
		super().setUp()
		self.employer = make_employer(self.EMPLOYER)
		self.worker = make_worker(self.employer, "_Test Anna", WAGES, INCOME_TAX)
		self.january, self.february = (make_run(self.employer, day) for day in ("2026-01-30", "2026-02-27"))
		self.addCleanup(self.delete_records)
		frappe.db.commit()

	def delete_records(self):
		"""Delete every committed record, whatever state a failure left it in."""
		frappe.db.rollback()
		employer = self.employer.name
		fund = frappe.db.get_value("Cit Fund", {"fund": f"{self.EMPLOYER} Fund"})
		runs = frappe.get_all("Cit Pay Run", {"employer": employer}, pluck="name")
		slips = frappe.get_all("Cit Pay Slip", {"employer": employer}, pluck="name")
		for doctype, filters in (
			("Cit Pay Slip Line", {"parent": ("in", slips)}),
			("Cit Pay Slip", {"employer": employer}),
			("Cit Payroll Due Item", {"employer": employer}),
			("Cit Expense", {"pay_run": ("in", runs)}),
			("Cit Pay Run", {"employer": employer}),
			("Cit Regular Pay", {"parent": self.worker.name}),
			("Cit Payroll Worker", {"employer": employer}),
			("Cit Payroll Employer", {"name": employer}),
			("Cit Expense Type", {"fund": fund}),
			("Cit Financial Transaction", {"parent": fund}),
			("Cit Fund", {"name": fund}),
		):
			frappe.db.delete(doctype, filters)
		frappe.db.commit()

	def test_two_runs_of_one_employer_are_not_submitted_at_the_same_moment(self):
		"""The first run can change who is due on the other, so the second person has to look again."""
		runs = [self.january, self.february]
		errors = do_at_once(*(partial(submit_run, run) for run in runs))
		frappe.db.rollback()

		[refused] = [run for run, error in zip(runs, errors, strict=True) if error]
		[error] = filter(None, errors)
		self.assertIsInstance(error, frappe.TimestampMismatchError)
		self.assertIn("Reload the page and try again", str(error))
		self.assertEqual(get_balance(self.employer), -1000)

		submit_run(refused)
		self.assertEqual(get_balance(self.employer), -2000)

	def test_a_payment_that_comes_back_while_its_run_is_canceled_is_not_left_on_the_list(self):
		"""The canceled payment makes a new open one, which the other request can't see when it looks for them."""
		run = submit_run(self.january)
		payment = frappe.db.get_value("Cit Payroll Due Item", {"pay_run": run.name})
		record_as_done(payment, "2026-02-01")
		frappe.db.commit()
		is_back = Event()

		def take_the_payment_back():
			frappe.get_doc("Cit Payroll Due Item", payment).cancel()
			frappe.db.commit()
			is_back.set()

		def cancel_the_run():
			is_back.wait(30)
			frappe.get_doc("Cit Pay Run", run.name).cancel()

		self.assertEqual(do_at_once(take_the_payment_back, cancel_the_run), [None, None])
		frappe.db.rollback()
		self.assertFalse(frappe.db.exists("Cit Payroll Due Item", {"pay_run": run.name, "docstatus": 0}))

	def test_a_form_that_somebody_files_at_the_same_moment_does_not_come_back(self):
		employer = self.employer.name
		form = Form(key="_Test Form", title="_Test Form", due_date=getdate(add_days(today(), 30)))
		update_forms(employer, [form])
		frappe.db.commit()
		item = frappe.db.get_value("Cit Payroll Due Item", {"employer": employer, "form_key": form.key})
		is_filed = Event()

		def file_it():
			record_as_done(item, today())
			frappe.db.commit()
			is_filed.set()

		def look_at_the_forms_again():
			is_filed.wait(30)
			update_forms(employer, [form])

		self.assertEqual(do_at_once(file_it, look_at_the_forms_again), [None, None])
		frappe.db.rollback()
		self.assertEqual(frappe.db.count("Cit Payroll Due Item", {"form_key": form.key}), 1)

	def test_two_people_who_type_the_first_slip_of_one_worker_make_one_slip(self):
		run, worker = self.january.name, self.worker.name
		window = {**get_pay_slip(run, worker), "use_every_payday": 0}
		windows = [{**window, "lines": [as_line(("Wages", "Pay", amount))]} for amount in (1100, 1200)]
		errors = do_at_once(*(partial(save_pay_slip, run, worker, typed) for typed in windows))
		frappe.db.rollback()

		[saved] = [typed for typed, error in zip(windows, errors, strict=True) if not error]
		[error] = filter(None, errors)
		self.assertIsInstance(error, frappe.TimestampMismatchError)
		slips = frappe.get_all("Cit Pay Slip", {"pay_run": run}, ["worker", "gross_pay"])
		self.assertEqual(slips, [{"worker": worker, "gross_pay": saved["lines"][0]["amount"]}])
