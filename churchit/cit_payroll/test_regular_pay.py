# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

import frappe
from frappe.utils import getdate

from churchit.cit_payroll.regular_pay import get_lines_of_hours, get_regular_lines
from churchit.cit_payroll.run_view import get_run_view
from churchit.cit_payroll.slip_window import get_pay_slip, mark_as_checked, save_pay_slip
from churchit.tests.helpers import RollbackEachTest
from churchit.tests.payroll_helpers import (
	INCOME_TAX,
	PENSION,
	WAGES,
	get_slip,
	make_employer,
	make_run,
	make_worker,
	pay,
	submit_run,
	type_amounts,
)


class TestRegularPay(RollbackEachTest):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.employer = make_employer("_Test Regular Pay Church")

	def get_amounts(self, worker, payday: str) -> list[tuple]:
		"""(item, amount) of the lines that *worker*'s regular pay gives on *payday*."""
		worker = frappe.get_doc("Cit Payroll Worker", worker.name)
		return [(line["item"], line["amount"]) for line in get_regular_lines(worker, getdate(payday))]

	def test_a_raise_that_is_typed_ahead_counts_from_its_day_on(self):
		worker = make_worker(self.employer, "_Test Raise", WAGES, INCOME_TAX)
		worker.append(
			"regular_pay", {"item": "wages", "kind": "Pay", "amount": 1100, "from_date": "2026-03-01"}
		)
		worker.save()

		before = get_slip(pay(worker, "2026-02-27"), worker)
		after = get_slip(pay(worker, "2026-03-31"), worker)

		self.assertEqual((before.gross_pay, before.withheld), (1000, 200))
		self.assertEqual((after.gross_pay, after.withheld), (1100, 200))

	def test_a_raise_waits_for_its_period_where_the_payday_comes_later(self):
		"""The church pays June on July 3, after the raise of July 1."""
		worker = make_worker(self.employer, "_Test Later", WAGES)
		worker.append(
			"regular_pay", {"item": "Wages", "kind": "Pay", "amount": 1100, "from_date": "2026-07-01"}
		)
		worker.save()
		june = get_slip(pay(worker, "2026-07-03"), worker)
		july = get_slip(pay(worker, "2026-08-05"), worker)

		self.assertEqual((june.period_to, june.gross_pay), (getdate("2026-06-30"), 1000))
		self.assertEqual((july.period_to, july.gross_pay), (getdate("2026-07-31"), 1100))

	def test_lines_kept_where_the_payday_comes_later_or_before_a_raise_count_on_that_slip(self):
		worker = make_worker(self.employer, "_Test Kept Later", WAGES)
		june = make_run(self.employer, "2026-07-03")
		type_amounts(june, worker, ("Wages", "Pay", 1200), use_every_payday=1)
		self.assertEqual(get_run_view(june)["totals"]["gross_pay"], 1200)
		self.assertEqual(self.get_amounts(worker, "2026-05-31"), [("Wages", 1000)])

		worker = make_worker(self.employer, "_Test Raise Ahead", WAGES)
		worker.append(
			"regular_pay", {"item": "Wages", "kind": "Pay", "amount": 1100, "from_date": "2026-09-30"}
		)
		worker.save()
		september = make_run(self.employer, "2026-09-25")
		type_amounts(september, worker, ("Wages", "Pay", 1300), use_every_payday=1)
		self.assertEqual(get_pay_slip(september.name, worker.name)["gross_pay"], 1300)
		self.assertEqual(self.get_amounts(worker, "2026-10-31"), [("Wages", 1300)])

	def test_lines_kept_for_every_payday_come_back_on_the_next_run(self):
		"""A line that was taken out ends that day, another worker keeps theirs, and earlier paydays stay."""
		worker = make_worker(self.employer, "_Test Kept", WAGES, INCOME_TAX, PENSION)
		other = make_worker(self.employer, "_Test Other", WAGES, INCOME_TAX)
		new_lines = [("Wages", "Pay", 1100), PENSION, ("Union Dues", "Withheld", 15, "Union")]
		run = make_run(self.employer, "2026-02-27")
		type_amounts(run, worker, *new_lines, use_every_payday=1)
		submit_run(run)

		following = make_run(self.employer, "2026-03-31")
		window = get_pay_slip(following.name, worker.name)
		self.assertTrue(window["use_every_payday"])
		self.assertCountEqual(
			[(line["item"], line["kind"], line["amount"], line["owed_to"]) for line in window["lines"]],
			[("Wages", "Pay", 1100, ""), PENSION, ("Union Dues", "Withheld", 15, "Union")],
		)
		self.assertEqual(self.get_amounts(other, "2026-03-31"), [("Wages", 1000), ("Income Tax", 200)])
		self.assertEqual(
			self.get_amounts(worker, "2026-01-30"), [("Wages", 1000), ("Income Tax", 200), ("Pension", 50)]
		)

	def test_a_line_that_changed_and_ends_on_the_same_payday_stays_away(self):
		"""The older amount does not come back when the newer one is taken out again."""
		worker = make_worker(self.employer, "_Test Changed", WAGES, INCOME_TAX)
		run = make_run(self.employer, "2026-02-27")
		type_amounts(run, worker, WAGES, ("Income Tax", "Withheld", 250, "Tax Office"), use_every_payday=1)
		type_amounts(run, worker, WAGES, use_every_payday=1)

		self.assertEqual(self.get_amounts(worker, "2026-02-27"), [("Wages", 1000)])
		self.assertEqual(self.get_amounts(worker, "2026-01-30"), [("Wages", 1000), ("Income Tax", 200)])

	def test_a_payday_that_moves_earlier_takes_the_typed_regular_pay_along(self):
		"""What is typed after that wins, on this run and on the ones after it."""
		worker = make_worker(self.employer, "_Test Moved", WAGES, INCOME_TAX)
		run = make_run(self.employer, "2026-02-27")
		type_amounts(run, worker, ("Wages", "Pay", 1200), INCOME_TAX, use_every_payday=1)
		run.reload()
		run.payday = "2026-02-26"
		run.save()
		self.assertEqual(self.get_amounts(worker, "2026-02-26"), [("Wages", 1200), ("Income Tax", 200)])

		type_amounts(run, worker, ("Wages", "Pay", 1250), INCOME_TAX, use_every_payday=1)
		self.assertEqual(self.get_amounts(worker, "2026-03-31"), [("Wages", 1250), ("Income Tax", 200)])

		# And back again.
		run.reload()
		run.payday = "2026-02-27"
		run.save()
		self.assertEqual(get_run_view(run)["totals"]["gross_pay"], 1250)
		self.assertEqual(self.get_amounts(worker, "2026-02-26"), [("Wages", 1000), ("Income Tax", 200)])

	def test_a_raise_that_is_typed_on_the_worker_does_not_move_with_a_run(self):
		"""Only what somebody typed on the run itself belongs to its payday."""
		worker = make_worker(self.employer, "_Test Own Raise", WAGES, INCOME_TAX)
		run = make_run(self.employer, "2026-02-27")
		higher_tax = ("Income Tax", "Withheld", 250, "Tax Office")
		type_amounts(run, worker, WAGES, higher_tax, use_every_payday=1)
		worker.reload()
		worker.append(
			"regular_pay", {"item": "Wages", "kind": "Pay", "amount": 1100, "from_date": "2026-02-27"}
		)
		worker.save()
		run.reload()
		run.payday = "2026-01-30"
		run.save()

		self.assertEqual(self.get_amounts(worker, "2026-01-31"), [("Wages", 1000), ("Income Tax", 250)])
		self.assertEqual(self.get_amounts(worker, "2026-02-28"), [("Wages", 1100), ("Income Tax", 250)])

		# Whoever changes a row on the worker takes it from the run.
		worker.reload()
		worker.regular_pay[-1].amount = 1150
		tax = next(row for row in worker.regular_pay if row.amount == 250)
		tax.amount = 260
		worker.save()
		run.reload()
		run.payday = "2026-01-02"
		run.save()
		self.assertEqual(self.get_amounts(worker, "2026-01-02"), [("Wages", 1000), ("Income Tax", 200)])

	def test_other_days_alone_leave_the_regular_pay_as_it_is(self):
		"""The window still holds the amounts of the days that it opened with."""
		worker = make_worker(self.employer, "_Test Other Days", WAGES)
		worker.append(
			"regular_pay", {"item": "Wages", "kind": "Pay", "amount": 4000, "from_date": "2026-07-01"}
		)
		worker.save()
		for payday, period, amount in (
			("2026-06-30", ("2026-07-01", "2026-07-31"), 4000),
			("2026-07-31", ("2026-06-01", "2026-06-30"), 1000),
		):
			with self.subTest(payday=payday):
				run = make_run(self.employer, payday)
				window = get_pay_slip(run.name, worker.name)
				self.assertTrue(window["use_every_payday"])
				start, end = period
				save_pay_slip(run.name, worker.name, {**window, "period_from": start, "period_to": end})

				self.assertEqual(get_pay_slip(run.name, worker.name)["gross_pay"], amount)
				worker.reload()
				rows = [(str(row.from_date), row.amount) for row in worker.regular_pay]
				self.assertEqual(rows, [("2025-01-01", 1000), ("2026-07-01", 4000)])
				run.reload()
				run.delete()

	def test_a_raise_and_another_spelling_keep_the_place_of_the_line(self):
		worker = make_worker(self.employer, "_Test Spelling", WAGES, INCOME_TAX, PENSION)
		run = make_run(self.employer, "2026-02-27")
		type_amounts(
			run,
			worker,
			("WAGES", "Pay", 1000),
			("Income Tax", "Withheld", 250, "tax office"),
			PENSION,
			use_every_payday=1,
		)

		lines = get_pay_slip(run.name, worker.name)["lines"]
		self.assertEqual(
			[(line["item"], line["amount"], line["owed_to"]) for line in lines],
			[("WAGES", 1000, ""), ("Income Tax", 250, "tax office"), ("Pension", 50, "Pension Fund")],
		)

	def test_a_row_that_gets_another_owed_to_or_name_takes_its_whole_line_along(self):
		"""Else the older row counts again beside it, and the tax is withheld twice."""
		rows = ((100, "2025-01-01"), (120, "2026-07-31"), (130, "2026-10-01"))
		june, august, october = "2026-06-30", "2026-08-31", "2026-10-30"
		new = {"owed_to": "IRS"}
		for changed, expected in (
			({}, {june: [100], august: [120], october: [130]}),
			({1: new}, {june: [100], august: [120], october: [130]}),
			({1: {"item": "Federal Tax"}}, {june: [100], august: [120], october: [130]}),
			({0: new}, {june: [100], august: [120], october: [130]}),
			({0: new, 1: new, 2: new}, {june: [100], august: [120], october: [130]}),
			# A date that the treasurer moves in the same save is what they want.
			({1: {**new, "from_date": "2026-08-01"}}, {"2026-07-31": [100], august: [120], october: [130]}),
		):
			worker = make_worker(self.employer, "_Test Renamed")
			for amount, from_date in rows:
				worker.append(
					"regular_pay",
					{
						"item": "Income Tax",
						"kind": "Withheld",
						"amount": amount,
						"owed_to": "Tax Office",
						"from_date": from_date,
					},
				)
			worker.save()
			for index, values in changed.items():
				worker.regular_pay[index].update(values)
			worker.save()

			with self.subTest(changed=changed):
				amounts = {
					payday: [amount for _item, amount in self.get_amounts(worker, payday)]
					for payday in expected
				}
				self.assertEqual(amounts, expected)

	def test_two_rows_that_swap_their_names_stay_two_lines(self):
		worker = make_worker(self.employer, "_Test Swapped", WAGES, ("Housing", "Pay", 500))
		first, second = worker.regular_pay
		first.item, second.item = second.item, first.item
		worker.save()

		self.assertEqual(self.get_amounts(worker, "2026-01-30"), [("Housing", 1000), ("Wages", 500)])

	def test_one_item_cannot_be_kept_twice(self):
		worker = make_worker(self.employer, "_Test Twice")
		run = make_run(self.employer, "2026-02-27")
		lines = (("Wages", "Pay", 600), ("wages ", "Pay", 400))

		with self.assertRaisesRegex(frappe.ValidationError, "is there twice"):
			type_amounts(run, worker, *lines, use_every_payday=1)
		self.assertEqual(self.get_amounts(worker, "2026-02-27"), [])

		# For one payday two lines of one name are fine, such as two rates.
		type_amounts(run, worker, *lines)
		self.assertEqual(get_slip(run, worker).gross_pay, 1000)

	def test_old_tax_amounts_bring_a_reminder_in_the_new_tax_year_until_somebody_checks_them(self):
		worker = make_worker(self.employer, "_Test Reminder", WAGES, INCOME_TAX)
		only_pay = make_worker(self.employer, "_Test Only Pay", WAGES)
		for row in (*worker.regular_pay, *only_pay.regular_pay):
			row.db_set("checked_on", "2025-03-01")
		self.assertEqual(self.get_reminders(make_run(self.employer, "2025-12-31")), [])

		january = make_run(self.employer, "2026-01-30")
		[reminder] = self.get_reminders(january)
		self.assertEqual(reminder["worker"], worker.name)
		self.assertEqual(
			reminder["message"], "these lines were last checked in 2025. Tax tables can change in January."
		)
		self.assertTrue(reminder["can_mark_as_checked"])
		self.assertTrue(get_run_view(january)["can_submit"])

		mark_as_checked(january.name, worker.name)
		self.assertEqual(self.get_reminders(january), [])

	def test_regular_pay_for_a_part_of_the_month_brings_a_reminder(self):
		"""The amounts are the treasurer's choice, so it stops nothing and goes when they type them."""
		worker = make_worker(self.employer, "_Test Leaving", WAGES, end_date="2026-03-05")
		make_worker(self.employer, "_Test Staying", WAGES)
		run = make_run(self.employer, "2026-03-31")

		[reminder] = self.get_reminders(run)
		self.assertEqual(reminder["worker"], worker.name)
		self.assertEqual(reminder["message"], "the pay period is shorter than usual. Check the amounts.")
		self.assertFalse(reminder["can_mark_as_checked"])
		self.assertTrue(get_run_view(run)["can_submit"])

		type_amounts(run, worker, ("Wages", "Pay", 160))
		self.assertEqual(self.get_reminders(run), [])

	def test_regular_pay_for_more_than_a_month_brings_a_reminder(self):
		"""Somebody who started after the last payday is first paid for those days too."""
		make_worker(self.employer, "_Test Pastor", WAGES)
		submit_run(make_run(self.employer, "2026-01-23"))
		worker = make_worker(self.employer, "_Test Early Starter", WAGES, start_date="2026-01-24")

		[reminder] = self.get_reminders(make_run(self.employer, "2026-02-27"))
		self.assertEqual(reminder["worker"], worker.name)
		self.assertEqual(reminder["message"], "the pay period is longer than usual. Check the amounts.")

	def get_reminders(self, run) -> list[dict]:
		return [problem for problem in get_run_view(run)["problems"] if not problem["is_stop"]]

	def test_pay_by_the_hour_has_a_rate_instead_of_an_amount(self):
		"""Its hours are typed on each payday, so it gives no line by itself."""
		worker = make_worker(self.employer, "_Test Hours", PENSION)
		worker.append(
			"regular_pay", {"item": "Wages", "kind": "Pay", "rate": 20.05, "from_date": "2025-01-01"}
		)
		worker.save()
		self.assertEqual(self.get_amounts(worker, "2026-01-31"), [("Pension", 50)])

		typed = [
			{"item": "Wages", "hours": 7.5},
			{"item": "Overtime", "hours": 2},
			{"item": "Gift", "amount": 5},
		]
		lines = get_lines_of_hours(typed, worker, getdate("2026-01-31"))
		self.assertEqual([(line["item"], line["amount"]) for line in lines], [("Wages", 150.38), ("Gift", 5)])

		for row in ({"amount": 100}, {"kind": "Withheld"}):
			with (
				self.subTest(row),
				self.assertRaisesRegex(frappe.ValidationError, "an amount or an Hourly Rate"),
			):
				changed = frappe.get_doc("Cit Payroll Worker", worker.name)
				changed.regular_pay[1].update(row)
				changed.save()
