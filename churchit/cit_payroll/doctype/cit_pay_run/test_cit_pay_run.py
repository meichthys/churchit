# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

import re
from pathlib import Path

import frappe
from frappe.desk.form.linked_with import get_submitted_linked_docs
from frappe.desk.form.save import discard
from frappe.utils import add_days, get_datetime, getdate, today

from churchit.cit_payroll.doctype.cit_payroll_due_item.cit_payroll_due_item import record_as_done
from churchit.cit_payroll.report.payroll_register.payroll_register import execute as get_register
from churchit.cit_payroll.run_view import get_run_view
from churchit.cit_payroll.slip_window import add_worker, get_new_run_values, get_pay_slip, set_check_numbers
from churchit.setup.sample_data import _delete_submittable_docs
from churchit.tests.helpers import RollbackEachTest, ensure, ensure_user
from churchit.tests.payroll_helpers import (
	INCOME_TAX,
	PENSION,
	WAGES,
	get_balance,
	get_slip,
	make_employer,
	make_run,
	make_worker,
	pay,
	submit_run,
	type_amounts,
)

RUN = "Cit Pay Run"
SLIP = "Cit Pay Slip"
EXPENSE = "Cit Expense"
DUE_ITEM = "Cit Payroll Due Item"
MADE_BY_A_RUN = (SLIP, EXPENSE, DUE_ITEM)


def get_states(run) -> dict[str, list[int]]:
	"""{doctype: the docstatus of each record} of what *run* made."""
	return {
		doctype: frappe.get_all(doctype, {"pay_run": run.name}, pluck="docstatus")
		for doctype in MADE_BY_A_RUN
	}


def get_expenses(run) -> list[tuple]:
	"""(expense type, amount) of the submitted Expenses of *run*, by type."""
	filters = {"pay_run": run.name, "docstatus": 1}
	return list(frappe.get_all(EXPENSE, filters, ["type", "amount"], order_by="type", as_list=True))


def get_owed(run) -> list[tuple]:
	"""(name, amount) of the open due items of *run*, in the order they were made."""
	filters = {"pay_run": run.name, "docstatus": 0}
	return list(
		frappe.get_all(DUE_ITEM, filters, ["title", "amount"], order_by="creation, name", as_list=True)
	)


def amend(run, **values):
	"""The new draft that Amend makes of the canceled *run*, with *values* that somebody changed in the copy."""
	amended = frappe.copy_doc(run)
	amended.update({"amended_from": run.name, "docstatus": 0, **values})
	return amended.insert()


class PayRunTest(RollbackEachTest):
	"""A treasurer, and one employer whose fund starts at zero."""

	EMPLOYER = "_Test Pay Run Church"

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		# The user comes first, because Frappe commits a new user.
		cls.treasurer = ensure_user(
			"_test_payroll_editor@example.com", "Editor", ("Church Payroll", "Church Payroll Editor")
		)
		cls.employer = make_employer(cls.EMPLOYER)
		cls.wages = f"{cls.EMPLOYER} Wages"
		cls.taxes = f"{cls.EMPLOYER} Payroll Taxes"

	def setUp(self):
		super().setUp()
		frappe.set_user(self.treasurer)


class TestPayRun(PayRunTest):
	def test_one_submit_does_all_of_a_payday_and_one_cancel_undoes_it(self):
		"""The slips become final, the cost leaves the fund with no name on it, and the owed money is listed."""
		anna = make_worker(
			self.employer,
			"_Test Anna Payee",
			("Wages", "Pay", 1000.1),
			("Income Tax", "Withheld", 200.33, "Tax Office"),
			("Pension", "Church's Share", 50.07, "Pension Fund"),
		)
		ben = make_worker(self.employer, "_Test Ben Payee")
		run = make_run(self.employer, "2026-01-30")
		type_amounts(run, ben, ("Wages", "Pay", 700.2), ("Income Tax", "Withheld", 70.05, "Tax Office"))
		shown_on_the_draft = get_run_view(run)["expenses"]
		run = submit_run(run)

		self.assertEqual(run.total_cost, 1750.37)
		self.assertEqual(get_run_view(run)["expenses"], shown_on_the_draft)
		slips = [get_slip(run, worker) for worker in (anna, ben)]
		self.assertEqual([slip.docstatus for slip in slips], [1, 1])
		self.assertEqual([slip.take_home_pay for slip in slips], [799.77, 630.15])
		self.assertEqual(get_expenses(run), [(self.taxes, 50.07), (self.wages, 1700.3)])
		self.assertEqual(get_balance(self.employer), -1750.37)
		self.assertEqual(get_owed(run), [("Tax Office", 270.38), ("Pension Fund", 50.07)])
		for name in frappe.get_all(EXPENSE, {"pay_run": run.name}, pluck="name"):
			expense = frappe.get_doc(EXPENSE, name)
			ledger = frappe.get_all("Cit Financial Transaction", {"source": name}, ["*"])
			self.assertEqual(get_datetime(expense.date), get_datetime("2026-01-30 12:00:00"))
			self.assertNotRegex(frappe.as_json([expense, ledger]), "Anna|Ben |Payee")

		run.cancel()
		self.assertEqual(get_balance(self.employer), 0)
		self.assertEqual(get_states(run), {SLIP: [2, 2], EXPENSE: [2, 2], DUE_ITEM: []})

	def test_cancel_lists_none_of_the_records_that_the_run_cancels_itself(self):
		run = pay(make_worker(self.employer, "_Test Listed Payee"), "2026-01-30", WAGES, INCOME_TAX)
		form = Path(
			frappe.get_app_path("churchit", "cit_payroll", "doctype", "cit_pay_run", "cit_pay_run.js")
		)
		skipped = re.search(r"ignore_doctypes_on_cancel_all = \[(.*?)\]", form.read_text(), re.DOTALL)[1]

		self.assertTrue(get_submitted_linked_docs(RUN, run.name)["docs"])
		listed = get_submitted_linked_docs(RUN, run.name, re.findall(r'"(.+?)"', skipped))
		self.assertEqual(listed["docs"], [])

	def test_an_unfinished_run_is_refused_and_leaves_nothing_behind(self):
		anna = make_worker(self.employer, "_Test Anna", WAGES, INCOME_TAX)
		ben = make_worker(self.employer, "_Test Ben")
		run = make_run(self.employer, "2026-01-30")
		type_amounts(run, anna, ("Wages", "Pay", 100), INCOME_TAX)
		with self.assertRaises(frappe.ValidationError) as refusal:
			submit_run(run)

		self.assertIn("_Test Anna</strong>: more is taken out than is paid.", str(refusal.exception))
		self.assertIn("_Test Ben</strong>: type the amounts.", str(refusal.exception))
		self.assertFalse(get_run_view(run)["can_submit"])
		self.assertEqual(get_states(run), {SLIP: [0], EXPENSE: [], DUE_ITEM: []}, "only the typed slip")
		self.assertEqual(frappe.db.get_value(RUN, run.name, "docstatus"), 0)
		self.assertEqual(get_balance(self.employer), 0)

		for worker in (anna, ben):
			type_amounts(run, worker, no_regular_pay=1)
		with self.assertRaisesRegex(frappe.ValidationError, "Nobody is paid on this run"):
			submit_run(run)

	def test_a_draft_is_deleted_with_its_slips_and_never_discarded(self):
		"""A discarded run would keep its typed slips as drafts that no run submits."""
		ben = make_worker(self.employer, "_Test Ben")
		run = make_run(self.employer, "2026-01-30")
		type_amounts(run, ben, WAGES)

		with self.assertRaisesRegex(frappe.ValidationError, "Delete this pay run instead"):
			discard(RUN, run.name)
		frappe.delete_doc(RUN, run.name)
		self.assertEqual(get_states(run), {SLIP: [], EXPENSE: [], DUE_ITEM: []})

	def test_a_run_is_refused_when_the_page_showed_other_amounts(self):
		"""Another tax or another fund changes no cost, but nobody saw it."""
		anna = make_worker(self.employer, "_Test Anna", WAGES, INCOME_TAX)
		run = make_run(self.employer, "2026-01-30")
		other_fund = ensure("Cit Fund", {"fund": "_Test Other"}, {"fund": "_Test Other", "is_shared": 1})

		def change_the_amount(line, amount):
			anna.regular_pay[line].amount = amount
			anna.save()

		for what, change in (
			("the pay", lambda: change_the_amount(0, 1200)),
			("the tax", lambda: change_the_amount(1, 350)),
			("the fund", lambda: frappe.db.set_value("Cit Expense Type", self.wages, "fund", other_fund)),
		):
			run = frappe.get_doc(RUN, run.name)
			run.fingerprint = get_run_view(run)["fingerprint"]
			change()
			with (
				self.subTest(what=what),
				self.assertRaisesRegex(frappe.ValidationError, "changed while this page was open"),
			):
				run.submit()
		self.assertEqual(submit_run(run).total_cost, 1200)

	def test_a_draft_follows_the_workers_until_it_is_submitted(self):
		"""A worker added or changed after the draft was made is paid the newest amounts. A final run stays."""
		anna = make_worker(self.employer, "_Test Anna", WAGES)
		run = make_run(self.employer, "2026-01-30")
		self.assertEqual(get_run_view(run)["cost"], 1000)

		anna.regular_pay[0].amount = 1100
		anna.legal_name = "_Test Anna Married"
		anna.save()
		make_worker(self.employer, "_Test Ben", ("Wages", "Pay", 500))
		run = submit_run(run)
		anna.regular_pay[0].amount = 9000
		anna.save()

		rows = [(row["worker_name"], row["gross_pay"]) for row in get_run_view(run)["workers"]]
		self.assertEqual(rows, [("_Test Anna Married", 1100), ("_Test Ben", 500)])
		self.assertEqual(run.total_cost, 1600)

	def test_a_slip_that_nobody_typed_on_leaves_the_run_with_its_worker(self):
		"""Somebody opened and saved the window, and then the payday moved to one that is not the pastor's."""
		pastor = make_worker(self.employer, "_Test Pastor", WAGES)
		custodian = make_worker(self.employer, "_Test Custodian", WAGES, pay_frequency="Twice a Month")
		submit_run(make_run(self.employer, "2026-01-30"))
		run = make_run(self.employer, "2026-02-27")
		type_amounts(run, pastor, WAGES, use_every_payday=1)
		run.reload()
		run.payday = "2026-02-13"
		run.save()

		run = submit_run(run)
		self.assertEqual(frappe.get_all(SLIP, {"pay_run": run.name}, pluck="worker"), [custodian.name])

	def test_the_days_of_a_draft_follow_the_worker_until_somebody_types_them(self):
		anna = make_worker(self.employer, "_Test Anna")
		run = make_run(self.employer, "2026-01-30")
		type_amounts(run, anna, WAGES)
		anna.reload()
		anna.start_date = "2026-01-12"
		anna.save()

		[row] = get_run_view(run)["workers"]
		self.assertEqual((row["period_from"], row["gross_pay"]), (getdate("2026-01-12"), 1000))

	def test_an_amended_run_keeps_what_somebody_typed(self):
		"""The amounts, days and skipped workers that somebody typed stay. Regular pay is read again."""
		anna = make_worker(self.employer, "_Test Anna", WAGES)
		ben = make_worker(self.employer, "_Test Ben")
		cara = make_worker(self.employer, "_Test Cara", WAGES)
		run = make_run(self.employer, "2026-01-30")
		type_amounts(run, ben, ("Wages", "Pay", 640), INCOME_TAX, period_from="2026-01-05")
		type_amounts(run, cara, no_regular_pay=1)
		run = submit_run(run)
		run.cancel()
		anna.regular_pay[0].amount = 1100
		anna.save()

		amended = amend(run)
		rows = {row["worker"]: row for row in get_run_view(amended)["workers"]}
		self.assertEqual(len(rows), 3)
		self.assertEqual(rows[anna.name]["gross_pay"], 1100)
		self.assertEqual((rows[ben.name]["gross_pay"], rows[ben.name]["withheld"]), (640, 200))
		self.assertEqual(rows[ben.name]["period_from"], getdate("2026-01-05"))
		self.assertEqual(rows[cara.name]["lines_from"], "skipped")

		submit_run(amended)
		self.assertEqual(get_balance(self.employer), -1740)

	def test_an_amended_run_for_another_payday_gets_its_days(self):
		"""The usual way to put a wrong payday right. Pay that was typed for every payday starts with the new one."""
		anna = make_worker(self.employer, "_Test Anna", WAGES)
		ben = make_worker(self.employer, "_Test Ben")
		run = make_run(self.employer, "2026-02-27")
		type_amounts(run, anna, ("Wages", "Pay", 1100), use_every_payday=1)
		type_amounts(run, ben, WAGES, period_from="2026-02-05")
		run = submit_run(run)
		run.cancel()

		amended = amend(run, payday="2026-01-30")
		rows = {row["worker"]: row for row in get_run_view(amended)["workers"]}
		self.assertEqual(
			(rows[anna.name]["period_from"], rows[anna.name]["period_to"]),
			(getdate("2026-01-01"), getdate("2026-01-31")),
		)
		self.assertEqual(rows[anna.name]["gross_pay"], 1100)
		self.assertEqual(rows[ben.name]["period_from"], getdate("2026-02-05"), "somebody typed this day")

	def test_an_amended_run_of_another_type_keeps_every_line(self):
		"""Only a Regular run reads the workers' regular pay."""
		anna = make_worker(self.employer, "_Test Anna", WAGES, INCOME_TAX)
		run = pay(anna, "2026-01-30")
		run.cancel()

		opening = submit_run(amend(run, run_type="Opening"))
		self.assertEqual(get_slip(opening, anna).take_home_pay, 800)
		self.assertEqual(get_balance(self.employer), 0)

	def test_a_canceled_run_is_not_amended_for_another_employer(self):
		"""Its slips are for the workers of the first one."""
		run = pay(make_worker(self.employer, "_Test Anna"), "2026-01-30", WAGES)
		run.cancel()
		with self.assertRaisesRegex(frappe.ValidationError, "the copy of another employer's run"):
			amend(run, employer=make_employer("_Test Other Pay Run Church").name)

	def test_an_amended_run_posts_to_the_expense_type_that_the_employer_has_now(self):
		"""The wrong type may be why the run was canceled. The canceled run still shows what it posted."""
		right_type = ensure(
			"Cit Expense Type",
			{"type": "_Test Right Type"},
			{
				"type": "_Test Right Type",
				"fund": frappe.db.get_value("Cit Expense Type", self.employer.pay_expense_type, "fund"),
			},
		)
		run = pay(make_worker(self.employer, "_Test Anna"), "2026-01-30", WAGES)
		run.cancel()
		employer = frappe.get_doc("Cit Payroll Employer", self.employer.name)
		employer.pay_expense_type = right_type
		employer.save()

		self.assertEqual(get_expenses(submit_run(amend(run))), [("_Test Right Type", 1000)])
		self.assertEqual([row["expense_type"] for row in get_run_view(run)["expenses"]], [self.wages])

	def test_a_new_payday_moves_the_days_that_nobody_typed(self):
		anna = make_worker(self.employer, "_Test Anna")
		ben = make_worker(self.employer, "_Test Ben")
		run = make_run(self.employer, "2026-01-30")
		type_amounts(run, anna, WAGES)
		type_amounts(run, ben, WAGES, period_from="2026-01-05")
		run.reload()
		run.payday = "2026-02-27"
		run.save()

		slips = [get_slip(run, worker) for worker in (anna, ben)]
		self.assertEqual([slip.period_from for slip in slips], [getdate("2026-02-01"), getdate("2026-01-05")])
		self.assertEqual([slip.payday for slip in slips], [getdate("2026-02-27")] * 2)

	def test_only_the_check_number_can_be_typed_after_the_submit(self):
		anna = make_worker(self.employer, "_Test Anna", WAGES)
		run = pay(anna, "2026-01-30")
		slip = get_slip(run, anna)
		set_check_numbers(run.name, {slip.name: " 1042 "})

		slip.reload()
		self.assertEqual(slip.check_number, "1042")
		slip.flags.from_pay_run = slip.flags.ignore_permissions = True
		slip.period_to = "2026-01-15"
		with self.assertRaises(frappe.UpdateAfterSubmitError):
			slip.save()
		with self.assertRaisesRegex(frappe.ValidationError, "The amounts of this pay run are final"):
			type_amounts(run, anna, WAGES)

	def test_deleting_a_canceled_run_leaves_nothing_of_it(self):
		run = pay(make_worker(self.employer, "_Test Anna", WAGES, INCOME_TAX, PENSION), "2026-01-30")
		item = frappe.db.get_value(DUE_ITEM, {"pay_run": run.name, "title": "Tax Office"})
		record_as_done(item, "2026-02-01")
		frappe.get_doc(DUE_ITEM, item).cancel()
		run.reload()
		run.cancel()
		frappe.delete_doc(RUN, run.name)

		self.assertEqual(get_states(run), {SLIP: [], EXPENSE: [], DUE_ITEM: []})
		self.assertEqual(get_balance(self.employer), 0)

	def test_a_second_run_for_the_same_payday_or_opening_month_is_refused(self):
		first = make_run(self.employer, "2026-01-30")
		make_run(self.employer, "2026-01-15", "Opening")

		with self.assertRaisesRegex(
			frappe.ValidationError, f"already a pay run for this payday: .*{first.name}"
		):
			make_run(self.employer, "2026-01-30")
		with self.assertRaisesRegex(frappe.ValidationError, "already an Opening run for this month"):
			make_run(self.employer, "2026-01-31", "Opening")
		make_run(self.employer, "2026-02-28", "Opening")
		make_run(self.employer, "2026-01-30", "Correction")

	def test_a_payday_with_a_wrong_year_brings_a_warning(self):
		"""The money would miss its year in the statements and on the tax papers."""
		run = make_run(self.employer, "2026-01-30")
		run.flags.ignore_permissions = False
		for payday, expected in ((add_days(today(), 31), ["Check the Date"]), (today(), [])):
			frappe.clear_messages()
			run.payday = payday
			run.save()
			with self.subTest(payday=payday):
				self.assertEqual([message["title"] for message in frappe.get_message_log()], expected)

	def test_the_payday_that_churchit_suggests_brings_no_warning(self):
		make_worker(self.employer, "_Test Anna", WAGES)
		make_run(self.employer, add_days(today(), 10))
		payday = get_new_run_values(self.employer.name)["payday"]
		self.assertGreater(payday, getdate(add_days(today(), 30)))

		frappe.clear_messages()
		frappe.get_doc({"doctype": RUN, "employer": self.employer.name, "payday": payday}).insert()
		self.assertFalse(frappe.get_message_log())

	def test_a_run_stays_once_a_payment_is_recorded_or_a_worker_was_paid_again(self):
		"""The message says what to do instead, and the form knows that it has to hide Cancel."""
		anna = make_worker(self.employer, "_Test Anna", WAGES, INCOME_TAX)
		january = pay(anna, "2026-01-30")
		february = pay(anna, "2026-02-27")
		self.assertFalse(get_run_view(january)["can_cancel"])
		with self.assertRaises(frappe.ValidationError) as refusal:
			january.cancel()
		self.assertIn("_Test Anna", str(refusal.exception))
		self.assertIn("of Friday, February 27, 2026, so you can't cancel this run", str(refusal.exception))
		self.assertIn("If something is wrong, correct it in the next run.", str(refusal.exception))

		self.assertTrue(get_run_view(february)["can_cancel"])
		record_as_done(frappe.db.get_value(DUE_ITEM, {"pay_run": february.name}), "2026-03-02")
		self.assertFalse(get_run_view(february)["can_cancel"])
		with self.assertRaisesRegex(
			frappe.ValidationError, "A payment of this run is recorded, so you can't cancel it. If something"
		):
			february.cancel()
		self.assertEqual(get_balance(self.employer), -2000)


class TestPayRunMoney(PayRunTest):
	def test_a_run_below_zero_gives_the_money_back_to_the_fund(self):
		anna = make_worker(self.employer, "_Test Anna", WAGES, INCOME_TAX)
		pay(anna, "2026-01-30")
		run = pay(
			anna,
			"2026-01-30",
			("Wages", "Pay", -300.5),
			("Income Tax", "Withheld", -60.1, "Tax Office"),
			run_type="Correction",
		)

		self.assertEqual(run.total_cost, -300.5)
		self.assertEqual(get_expenses(run), [(self.wages, -300.5)])
		self.assertEqual(get_balance(self.employer), -699.5)
		self.assertEqual(get_owed(run), [("Tax Office", -60.1)])

	def test_parts_of_a_cent_never_make_the_run_and_the_fund_differ(self):
		anna, ben = (
			make_worker(self.employer, name, ("Wages", "Pay", 100.004))
			for name in ("_Test Anna", "_Test Ben")
		)
		run = submit_run(make_run(self.employer, "2026-01-30"))

		self.assertEqual(run.total_cost, 200)
		self.assertEqual([get_slip(run, worker).lines[0].amount for worker in (anna, ben)], [100, 100])
		self.assertEqual(get_balance(self.employer), -200)

	def test_an_expense_type_that_comes_to_zero_posts_nothing(self):
		run = pay(
			make_worker(self.employer, "_Test Anna"),
			"2026-01-30",
			WAGES,
			PENSION,
			("Pension of Last Month", "Church's Share", -50, "Pension Fund"),
		)

		self.assertEqual(get_expenses(run), [(self.wages, 1000)])
		self.assertEqual(get_owed(run), [])

	def test_a_fund_below_zero_is_named_once_with_what_the_whole_run_leaves(self):
		anna = make_worker(self.employer, "_Test Anna", WAGES, PENSION)
		frappe.clear_messages()
		pay(anna, "2026-01-30")

		log = frappe.get_message_log()
		[warning] = [message["message"] for message in log if message.get("title") == "Negative Fund Balance"]
		self.assertIn("1,050.00", warning)

	def test_a_lines_own_expense_type_wins_over_the_employers(self):
		fund = ensure("Cit Fund", {"fund": "_Test Youth Fund"}, {"fund": "_Test Youth Fund", "is_shared": 1})
		youth = ensure(
			"Cit Expense Type", {"type": "_Test Youth Pay"}, {"type": "_Test Youth Pay", "fund": fund}
		)
		before = frappe.db.get_value("Cit Fund", fund, "balance")
		anna = make_worker(self.employer, "_Test Anna", WAGES, ("Youth Work", "Pay", 300), PENSION)
		anna.regular_pay[1].expense_type = youth
		anna.save()

		# A line that the treasurer types again for one payday keeps the type, which its window does not show.
		run = pay(anna, "2026-01-30", WAGES, ("Youth Work", "Pay", 350), PENSION)

		self.assertEqual(get_expenses(run), [(self.taxes, 50), (self.wages, 1000), (youth, 350)])
		self.assertEqual(get_balance(self.employer), -1050)
		self.assertEqual(frappe.db.get_value("Cit Fund", fund, "balance"), before - 350)

		funds = frappe.get_all(
			EXPENSE, {"pay_run": run.name}, pluck="associated_fund", order_by="creation, name"
		)
		self.assertEqual(funds, sorted(funds), "two runs that share funds must take them in one order")


class TestOpeningRun(PayRunTest):
	def test_a_start_in_mid_year_counts_each_month_and_moves_no_money(self):
		"""The months may be typed in any order, before or after the first real payday."""
		anna = make_worker(self.employer, "_Test Anna", start_date="2025-06-01")
		pay(anna, "2026-04-30", WAGES, INCOME_TAX)
		balance = get_balance(self.employer)
		opening = [
			pay(anna, payday, ("Wages", "Pay", amount), INCOME_TAX, run_type="Opening")
			for payday, amount in (("2026-03-31", 1030), ("2026-01-31", 1010), ("2026-02-28", 1020))
		]

		self.assertEqual(
			self.get_periods("Month"),
			{"January 2026": 1010, "February 2026": 1020, "March 2026": 1030, "April 2026": 1000},
		)
		self.assertEqual(
			self.get_periods("Quarter"), {"Jan 2026 to Mar 2026": 3060, "Apr 2026 to Jun 2026": 1000}
		)
		self.assertEqual(get_balance(self.employer), balance)
		for run in opening:
			self.assertEqual(get_states(run), {SLIP: [1], EXPENSE: [], DUE_ITEM: []})
			self.assertEqual(run.total_cost, 0)
		self.assertEqual(opening[0].title, "Opening, March 2026")

		# A month that was typed wrong can still be canceled after the paydays that followed it.
		opening[1].cancel()
		self.assertNotIn("January 2026", self.get_periods("Month"))

	def get_periods(self, show: str) -> dict[str, float]:
		"""{period: pay} of the Payroll Register."""
		_columns, rows = get_register({"employer": self.employer.name, "show": show})
		return {row["period"]: row["gross_pay"] for row in rows}

	def test_an_opening_run_lists_everyone_who_worked_that_month(self):
		anna = make_worker(self.employer, "_Test Anna", WAGES, end_date="2026-01-20")
		ben = make_worker(self.employer, "_Test Ben", start_date="2026-01-12", pay_frequency="Weekly")
		make_worker(self.employer, "_Test Cara", start_date="2026-02-01")
		run = make_run(self.employer, "2026-01-31", "Opening")

		rows = {row["worker"]: row for row in get_run_view(run)["workers"]}
		self.assertEqual(list(rows), [anna.name, ben.name])
		self.assertEqual(rows[anna.name]["period_to"], getdate("2026-01-20"))
		self.assertEqual(rows[ben.name]["period_from"], getdate("2026-01-12"))
		self.assertEqual(
			rows[anna.name]["lines_from"], "not_typed", "regular pay is for one payday, not a month"
		)

	def test_an_opening_or_correction_run_for_a_payday_to_come_is_refused(self):
		for run_type in ("Opening", "Correction"):
			with self.assertRaisesRegex(frappe.ValidationError, "is for a payday that has passed"):
				make_run(self.employer, add_days(today(), 1), run_type)


class TestCorrectionRun(PayRunTest):
	def test_a_correction_counts_on_the_earlier_payday_and_its_money_moves_today(self):
		anna = make_worker(self.employer, "_Test Anna")
		pay(anna, "2026-01-30", WAGES, INCOME_TAX, period_from="2026-01-05")
		pay(anna, "2026-02-27", WAGES)

		run = make_run(self.employer, "2026-01-30", "Correction")
		self.assertEqual(get_run_view(run)["workers"], [], "the treasurer picks who is put right")
		add_worker(run.name, anna.name)
		window = get_pay_slip(run.name, anna.name)
		self.assertEqual(
			(window["period_from"], window["period_to"]), (getdate("2026-01-05"), getdate("2026-01-31"))
		)
		type_amounts(run, anna, ("Wages", "Pay", 80))
		run = submit_run(run)

		self.assertEqual(run.title, "Correction, Friday, January 30, 2026")
		self.assertEqual(getdate(get_slip(run, anna).payday), getdate("2026-01-30"))
		[expense] = frappe.get_all(EXPENSE, {"pay_run": run.name}, ["title", "date", "amount"])
		self.assertEqual(expense.title, "Payroll Correction, Friday, January 30, 2026")
		self.assertEqual((getdate(expense.date), expense.amount), (getdate(), 80))

		# A typing mistake in it can be undone, although the worker was paid in February.
		self.assertTrue(get_run_view(run)["can_cancel"])

		# It does not make the worker late or early for the next payday.
		march = make_run(self.employer, "2026-03-31")
		self.assertEqual(get_pay_slip(march.name, anna.name)["period_from"], getdate("2026-03-01"))

	def test_a_correction_is_canceled_before_the_run_that_it_puts_right(self):
		"""Else its difference counts on top of the right amounts of the amended run."""
		anna = make_worker(self.employer, "_Test Anna")
		january = pay(anna, "2026-01-30", WAGES)
		correction = pay(anna, "2026-01-30", ("Wages", "Pay", 100), run_type="Correction")
		self.assertFalse(get_run_view(january)["can_cancel"])
		with self.assertRaisesRegex(
			frappe.ValidationError, "Correction for this payday. Cancel that one first"
		):
			january.cancel()

		pay(anna, "2026-02-27", WAGES)
		with self.assertRaisesRegex(
			frappe.ValidationError, "has a later pay slip, of Friday, February 27, 2026"
		):
			correction.cancel()
		frappe.get_doc(RUN, {"employer": self.employer.name, "payday": "2026-02-27"}).cancel()
		correction.reload()
		correction.cancel()
		january.reload()
		january.cancel()
		self.assertEqual(get_balance(self.employer), 0)

	def test_a_correction_from_before_its_run_can_still_be_canceled_first(self):
		anna = make_worker(self.employer, "_Test Anna")
		correction = pay(anna, "2026-01-30", ("Wages", "Pay", 100), run_type="Correction")
		january = pay(anna, "2026-01-30", WAGES)
		self.assertFalse(get_run_view(january)["can_cancel"])

		correction.cancel()
		january.cancel()
		self.assertEqual(get_balance(self.employer), 0)

	def test_delete_sample_data_takes_a_correction_before_the_run_that_it_puts_right(self):
		anna = make_worker(self.employer, "_Test Anna")
		for payday, run_types in (
			("2026-01-30", ("Regular", "Correction")),
			("2026-02-27", ("Correction", "Regular")),
		):
			for run_type in run_types:
				pay(anna, payday, WAGES, run_type=run_type)

		_delete_submittable_docs(RUN, {"employer": self.employer.name})

		self.assertFalse(frappe.db.exists(RUN, {"employer": self.employer.name}))
		self.assertEqual(get_balance(self.employer), 0)
