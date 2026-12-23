# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

import frappe
from frappe.utils import getdate

from churchit.cit_payroll.run_view import get_run_view
from churchit.cit_payroll.slip_window import (
	add_worker,
	get_new_run_values,
	get_pay_slip,
	mark_as_checked,
	save_pay_slip,
	set_check_numbers,
)
from churchit.tests.helpers import RollbackEachTest, ensure, ensure_user
from churchit.tests.payroll_helpers import (
	INCOME_TAX,
	PENSION,
	WAGES,
	as_line,
	get_slip,
	make_employer,
	make_run,
	make_worker,
	pay,
	submit_run,
	type_amounts,
)


class TestSlipWindow(RollbackEachTest):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		# The users come first, because Frappe commits a new user.
		cls.editor = ensure_user(
			"_test_payroll_editor@example.com", "Editor", ("Church Payroll", "Church Payroll Editor")
		)
		cls.reader = ensure_user("_test_payroll_reader@example.com", "Reader", ("Church Payroll",))
		cls.employer = make_employer("_Test Slip Window Church")
		cls.worker = make_worker(cls.employer, "_Test Anna", pay_frequency="Twice a Month")
		cls.pay_run = make_run(cls.employer, "2026-01-30")

	def send(self, window: dict, *lines: tuple, **values) -> None:
		"""Save *window* with these *lines* as the browser does."""
		sent = {**window, "lines": [as_line(line) for line in lines], **values}
		save_pay_slip(self.pay_run.name, self.worker.name, frappe.as_json(sent))

	def test_the_window_shows_what_it_saved_the_last_time(self):
		frappe.set_user(self.editor)
		lines = [WAGES, ("Overtime", "Pay", 120.5), INCOME_TAX, ("Bonus Hours", "Shown Only", 3), PENSION]
		self.send(
			get_pay_slip(self.pay_run.name, self.worker.name),
			*lines,
			period_from="2026-01-10",
			period_to="2026-01-24",
		)

		window = get_pay_slip(self.pay_run.name, self.worker.name)
		shown = [(line["item"], line["kind"], line["amount"], line["owed_to"]) for line in window["lines"]]
		self.assertEqual(shown, [(*line, "")[:4] for line in lines])
		self.assertEqual(
			(window["period_from"], window["period_to"]), (getdate("2026-01-10"), getdate("2026-01-24"))
		)
		self.assertEqual((window["take_home_pay"], window["church_share"]), (920.5, 50))
		self.assertFalse(window["use_every_payday"])

		self.send(window, no_regular_pay=1)
		skipped = get_pay_slip(self.pay_run.name, self.worker.name)
		self.assertEqual((skipped["no_regular_pay"], skipped["lines"]), (1, []))

	def test_an_old_window_does_not_save_over_a_newer_one(self):
		first, second = (get_pay_slip(self.pay_run.name, self.worker.name) for _person in range(2))
		self.send(first, WAGES)
		with self.assertRaisesRegex(frappe.TimestampMismatchError, "Close the window and open it again"):
			self.send(second, ("Wages", "Pay", 5))

		again = get_pay_slip(self.pay_run.name, self.worker.name)
		self.send(again, ("Wages", "Pay", 1100))
		with self.assertRaisesRegex(frappe.TimestampMismatchError, "Close the window and open it again"):
			self.send(again, ("Wages", "Pay", 5))
		self.assertEqual(get_slip(self.pay_run, self.worker).gross_pay, 1100)

	def test_an_old_window_does_not_bring_the_days_of_another_payday_back(self):
		employer = make_employer("_Test Old Days Church")
		for is_another_run in (False, True):
			with self.subTest(is_another_run=is_another_run):
				worker = make_worker(employer, f"_Test Old Days {is_another_run}", WAGES)
				run = make_run(employer, "2026-03-31")
				window = get_pay_slip(run.name, worker.name)
				if is_another_run:
					pay(worker, "2026-03-30", WAGES)
				else:
					run.payday = "2026-04-30"
					run.save()
				with self.assertRaisesRegex(
					frappe.TimestampMismatchError, "Close the window and open it again"
				):
					save_pay_slip(run.name, worker.name, window)
				frappe.delete_doc(run.doctype, run.name)

	def test_a_window_from_before_a_raise_does_not_bring_the_old_pay_back(self):
		"""Its Open Worker link opens another page, where the treasurer may type the raise."""
		worker = make_worker(self.employer, "_Test Raise", WAGES)
		for is_stored in (False, True):
			with self.subTest(is_stored=is_stored):
				window = get_pay_slip(self.pay_run.name, worker.name)
				worker.reload()
				worker.regular_pay[0].amount += 200
				worker.save()
				with self.assertRaisesRegex(
					frappe.TimestampMismatchError, "Close the window and open it again"
				):
					save_pay_slip(self.pay_run.name, worker.name, {**window, "lines": [as_line(WAGES)]})
				type_amounts(self.pay_run, worker, WAGES)

	def test_a_line_keeps_its_own_expense_type_under_another_name_and_in_a_correction(self):
		"""The window does not show the type, so nobody could put it right there."""
		fund = ensure("Cit Fund", {"fund": "_Test Youth Fund"}, {"fund": "_Test Youth Fund", "is_shared": 1})
		youth = ensure(
			"Cit Expense Type", {"type": "_Test Youth Pay"}, {"type": "_Test Youth Pay", "fund": fund}
		)
		worker = make_worker(self.employer, "_Test Youth Pastor", WAGES, ("Youth Work", "Pay", 300))
		worker.regular_pay[1].expense_type = youth
		worker.save()
		type_amounts(self.pay_run, self.worker, no_regular_pay=1)

		window = get_pay_slip(self.pay_run.name, worker.name)
		wages, youth_work = window["lines"]
		renamed = {**youth_work, "item": "Youth Ministry"}
		withheld = {**youth_work, "item": "Dues", "kind": "Withheld", "amount": 5}
		save_pay_slip(self.pay_run.name, worker.name, {**window, "lines": [wages, renamed, withheld]})
		worker.reload()
		types = {row.item: row.expense_type for row in worker.regular_pay if row.amount and row.from_date}
		self.assertEqual((types["Youth Ministry"], types["Dues"]), (youth, None))
		submit_run(self.pay_run)

		correction = make_run(self.employer, "2026-01-30", "Correction")
		type_amounts(correction, worker, ("youth ministry", "Pay", -100))
		[line] = get_slip(correction, worker).lines
		self.assertEqual(line.expense_type, youth)

	def test_regular_pay_comes_back_when_somebody_unticks_no_regular_pay(self):
		worker = make_worker(self.employer, "_Test Regular", WAGES, INCOME_TAX)
		type_amounts(self.pay_run, worker, no_regular_pay=1)
		self.assertEqual(get_slip(self.pay_run, worker).lines, [])

		window = get_pay_slip(self.pay_run.name, worker.name)
		self.assertEqual((window["no_regular_pay"], window["use_every_payday"]), (1, True))
		self.assertEqual([line["item"] for line in window["lines"]], ["Wages", "Income Tax"])
		save_pay_slip(self.pay_run.name, worker.name, {**window, "no_regular_pay": 0})
		self.assertEqual(get_pay_slip(self.pay_run.name, worker.name)["take_home_pay"], 800)

	def test_a_line_without_an_item_a_kind_or_an_amount_is_refused(self):
		window = get_pay_slip(self.pay_run.name, self.worker.name)
		for line in ((" ", "Pay", 10), ("Wages", "", 10), ("Wages", "Bonus", 10), ("Wages", "Pay", 0)):
			with self.subTest(line=line), self.assertRaisesRegex(frappe.ValidationError, "Each line needs"):
				self.send(window, line)
		self.assertFalse(frappe.db.exists("Cit Pay Slip", {"pay_run": self.pay_run.name}))

	def test_a_final_run_and_a_worker_of_another_employer_are_refused(self):
		final = pay(self.worker, "2025-12-31", WAGES)
		for change in (
			lambda: type_amounts(final, self.worker, WAGES),
			lambda: add_worker(final.name, self.worker.name),
			lambda: mark_as_checked(final.name, self.worker.name),
		):
			with self.assertRaisesRegex(frappe.ValidationError, "The amounts of this pay run are final"):
				change()

		stranger = make_worker(make_employer("_Test Other Slip Window Church"), "_Test Stranger")
		for change in (get_pay_slip, add_worker, mark_as_checked):
			with self.assertRaisesRegex(
				frappe.ValidationError, "_Test Stranger.* works for another employer"
			):
				change(self.pay_run.name, stranger.name)

	def test_a_reader_opens_the_window_and_saves_nothing(self):
		type_amounts(self.pay_run, self.worker, WAGES)
		slip = get_slip(self.pay_run, self.worker)
		frappe.set_user(self.reader)
		frappe.clear_messages()

		window = get_pay_slip(self.pay_run.name, self.worker.name)
		self.assertEqual((window["gross_pay"], window["can_edit"]), (1000, False))
		self.assertFalse(frappe.get_message_log(), "no message about a right that the reader does not need")
		for change in (
			lambda: self.send(window, ("Wages", "Pay", 9000)),
			lambda: add_worker(self.pay_run.name, self.worker.name),
			lambda: mark_as_checked(self.pay_run.name, self.worker.name),
			lambda: set_check_numbers(self.pay_run.name, {slip.name: "1042"}),
			get_new_run_values,
		):
			with self.assertRaises(frappe.PermissionError):
				change()

	def test_a_worker_who_is_not_due_can_be_added_once(self):
		pastor = make_worker(self.employer, "_Test Pastor", WAGES)
		run = make_run(self.employer, "2026-01-15")
		for worker in (self.worker, pastor):
			type_amounts(run, worker, WAGES)
		submit_run(run)
		self.assertEqual([row["worker"] for row in get_run_view(self.pay_run)["not_listed"]], [pastor.name])

		add_worker(self.pay_run.name, pastor.name)
		add_worker(self.pay_run.name, pastor.name)

		view = get_run_view(self.pay_run)
		self.assertEqual(view["not_listed"], [])
		self.assertEqual([row["gross_pay"] for row in view["workers"]], [0, 1000])
		self.assertEqual(frappe.db.count("Cit Pay Slip", {"pay_run": self.pay_run.name}), 1)

	def test_a_worker_who_left_is_offered_for_sixty_days(self):
		"""For a last payday."""
		for name, end_date in (("_Test Left Lately", "2025-12-01"), ("_Test Left Long Ago", "2025-11-30")):
			make_worker(self.employer, name, end_date=end_date)

		offered = get_run_view(self.pay_run)["not_listed"]

		self.assertEqual([row["worker_name"] for row in offered], ["_Test Left Lately"])

	def test_a_new_run_starts_with_the_payday_after_the_last_one(self):
		make_worker(self.employer, "_Test Pastor")
		self.assertEqual(self.get_suggested_payday(), getdate("2026-02-13"))

		# Somebody who leaves later is still paid, and somebody who starts later is not paid yet.
		make_worker(self.employer, "_Test Custodian", pay_frequency="Weekly", end_date="2026-06-30")
		self.assertEqual(self.get_suggested_payday(), getdate("2026-02-06"))
		custodian = frappe.get_doc("Cit Payroll Worker", {"legal_name": "_Test Custodian"})
		custodian.update({"end_date": None, "start_date": "2026-02-07"})
		custodian.save()
		self.assertEqual(self.get_suggested_payday(), getdate("2026-02-13"))

	def get_suggested_payday(self):
		return get_new_run_values(self.employer.name)["payday"]
