# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

import frappe
from frappe.utils import getdate

from churchit.cit_payroll.doctype.cit_payroll_worker.cit_payroll_worker import get_pay_items
from churchit.cit_payroll.report.payroll_register.payroll_register import execute
from churchit.cit_payroll.run_view import get_run_view
from churchit.cit_payroll.slip_window import get_pay_slip, preview_pay_slip, save_pay_slip
from churchit.cit_payroll_us.social_security import EarlierPay, get_tax_lines, get_taxed
from churchit.cit_payroll_us.test_pack import PastorTest
from churchit.tests.payroll_helpers import (
	get_slip,
	make_answers,
	make_run,
	make_worker,
	pay,
	submit_run,
	type_amounts,
)

SINGLE = "Single or Married Filing Separately"
WAGES = ("Ordinary Wages", "Pay", 1500)
BASES = ("Social Security Wages", "Medicare Wages")


class StaffTest(PastorTest):
	"""Staff of a church in Arizona who are not ministers, single and paid twice a month."""

	def make_staff(
		self, legal_name, *lines, rates=(), frequency="Twice a Month", start="2025-01-01", **answers
	):
		"""A worker with these *lines*, and with *rates* of (item, hourly rate)."""
		worker = make_worker(self.employer, legal_name, *lines, pay_frequency=frequency, start_date=start)
		for item, rate in rates:
			worker.append("regular_pay", {"item": item, "kind": "Pay", "rate": rate, "from_date": start})
		worker.save()
		values = {"kind": "Other Staff", "filing_status": SINGLE, "extra_withholding": 0, **answers}
		make_answers(worker, **values)
		return worker

	def type_in_window(self, run, worker, **values) -> dict:
		"""Save *values* in the window of a calculated slip, as the browser does. What the window shows then."""
		window = get_pay_slip(run.name, worker.name)
		sent = {field: window[field] for field in ("period_from", "period_to", "no_regular_pay", "version")}
		sent |= values
		preview = preview_pay_slip(run.name, worker.name, sent)
		save_pay_slip(run.name, worker.name, sent)
		saved = get_pay_slip(run.name, worker.name)
		self.assertEqual(preview["lines"], saved["lines"], "the preview shows what is saved")
		return saved

	def pay_staff(self, worker, payday, **values):
		"""The lines of *worker*'s final slip for *payday*: {(item, kind): (amount, what it was taken from)}."""
		run = make_run(self.employer, payday)
		if values:
			self.type_in_window(run, worker, **values)
		slip = get_slip(submit_run(run), worker)
		return {(line.item, line.kind): (line.amount, line.taxable_base) for line in slip.lines}


class TestSocialSecurity(StaffTest):
	def test_january_of_the_example_church(self):
		"""A pastor, a secretary on a salary and a custodian by the hour owe the IRS $1,871.45 together."""
		self.make_pastor()
		self.make_staff("_Test Priscilla", WAGES)
		custodian = self.make_staff("_Test Didymus", rates=[("Ordinary Wages", 20)])

		owed = 0
		for payday in ("2027-01-15", "2027-01-29"):
			run = make_run(self.employer, payday)
			self.type_in_window(run, custodian, hours={"Ordinary Wages": 40})
			owed += dict(self.get_payments(submit_run(run)))["IRS"]
		self.assertAlmostEqual(owed, 1871.45)

	def test_the_church_pays_the_same_on_top(self):
		clerk = self.make_staff("_Test Priscilla", WAGES)
		self.assertEqual(
			self.pay_staff(clerk, "2027-01-15"),
			{
				("Ordinary Wages", "Pay"): (1500, 1500),
				("Federal Income Tax", "Withheld"): (86.33, 1500),
				("Social Security", "Withheld"): (93, 1500),
				("Medicare", "Withheld"): (21.75, 1500),
				("Social Security", "Church's Share"): (93, 1500),
				("Medicare", "Church's Share"): (21.75, 1500),
			},
		)

	def test_a_year_below_100_dollars_has_none(self):
		"""At $100.00 both taxes count from the first dollar."""
		helper = self.make_staff("_Test Rhoda", ("Ordinary Wages", "Pay", 50), frequency="Monthly")
		self.assertEqual(list(self.pay_staff(helper, "2027-01-29")), [("Ordinary Wages", "Pay")])

		for amount, base in ((49.99, None), (50, 100)):
			run = make_run(self.employer, "2027-02-26")
			correction = {"item": "Ordinary Wages", "amount": amount}
			self.type_in_window(run, helper, no_regular_pay=1, one_time=[correction])
			lines = get_pay_slip(run.name, helper.name)["lines"]
			taxes = {(line["item"], line["kind"]): line["amount"] for line in lines}
			self.assertEqual(taxes.get(("Social Security", "Withheld")), base and 6.2)
			self.assertEqual(taxes.get(("Medicare", "Church's Share")), base and 1.45)
			run.delete()

	def test_social_security_stops_at_the_wage_base(self):
		clerk = self.make_staff("_Test Priscilla", ("Ordinary Wages", "Pay", 95_000), frequency="Monthly")
		for payday in ("2027-01-29", "2027-02-26"):
			self.pay_staff(clerk, payday)
		clerk.reload().append(
			"regular_pay",
			{"item": "Ordinary Wages", "kind": "Pay", "amount": 5000, "from_date": "2027-03-01"},
		)
		clerk.save()
		reasons = get_pay_slip(make_run(self.employer, "2027-03-31").name, clerk.name)["reasons"]
		self.assertIn("it stops once the year's pay reaches", " ".join(reasons))
		frappe.db.delete("Cit Pay Run", {"docstatus": 0, "employer": self.employer.name})

		lines = self.pay_staff(clerk, "2027-03-31")
		self.assertEqual(lines["Social Security", "Withheld"], (142.6, 2300))
		self.assertEqual(lines["Medicare", "Withheld"], (72.5, 5000))
		self.assertNotIn(("Social Security", "Withheld"), self.pay_staff(clerk, "2027-04-30"))

		clerk.reload().append(
			"regular_pay",
			{"item": "Ordinary Wages", "kind": "Pay", "amount": 1, "from_date": "2027-05-01"},
		)
		clerk.save()
		self.assertIn("Additional Medicare Tax", self.get_messages(self.get_view("2027-05-31"), is_stop=True))

	def test_the_health_premium_before_tax_lowers_both_and_the_retirement_plan_does_not(self):
		clerk = self.make_staff(
			"_Test Priscilla",
			WAGES,
			("Health Premium Before Tax", "Withheld", 100, "Health plan"),
			("403(b) Before Tax", "Withheld", 200, "Retirement plan"),
		)
		lines = self.pay_staff(clerk, "2027-01-15")
		self.assertEqual(lines["Federal Income Tax", "Withheld"][1], 1200)
		self.assertEqual(lines["Medicare", "Withheld"], (20.3, 1400))

	def test_the_next_payday_makes_up_for_pay_that_was_typed_without_the_taxes(self):
		"""The Correction brings the year to $120, and nobody typed the taxes."""
		helper = self.make_staff("_Test Rhoda", ("Ordinary Wages", "Pay", 60), frequency="Monthly")
		self.pay_staff(helper, "2026-10-30")
		run = make_run(self.employer, "2026-10-30", "Correction")
		type_amounts(run, helper, ("Ordinary Wages", "Pay", 60))
		view = self.get_messages(get_run_view(run), is_stop=False)
		self.assertIn("the next payday takes them from this pay too", view)
		submit_run(run)

		run = make_run(self.employer, "2026-11-30")
		self.assertIn("make up for", " ".join(get_pay_slip(run.name, helper.name)["reasons"]))
		run.delete()
		self.assertEqual(self.pay_staff(helper, "2026-11-30")["Social Security", "Withheld"], (11.16, 180))
		self.assertEqual(self.pay_staff(helper, "2026-12-31")["Medicare", "Withheld"], (0.87, 60))

	def test_taxes_that_are_typed_alone_say_what_they_were_taken_from(self):
		helper = self.make_staff("_Test Rhoda", ("Ordinary Wages", "Pay", 60), frequency="Monthly")
		self.pay_staff(helper, "2026-10-30")
		taxes = [("Social Security", "Withheld", 7.44), ("Medicare", "Withheld", 1.74)]
		pay(helper, "2026-10-30", ("Ordinary Wages", "Pay", 60), run_type="Correction")
		pay(helper, "2026-10-30", *taxes, run_type="Correction")
		self.assertEqual(self.pay_staff(helper, "2026-11-30")["Social Security", "Withheld"], (3.72, 60))

	def test_cents_add_up_to_100_dollars(self):
		"""3 x 1.15 + 96.55 is a little less than 100 as a float."""
		earlier = EarlierPay()
		for amount in (1.15, 1.15, 1.15):
			earlier.add(amount, {})
		self.assertEqual(get_tax_lines(earlier, 96.55, 184_500)[0]["amount"], 6.2)

	def test_pay_from_before_churchit_worked_out_the_tax_counts(self):
		"""Little pay had no tax, and pay whose taxes nobody can see is taken as taxed, with a note."""
		workers = {
			make_worker(self.employer, "_Test Rhoda"): 15,
			make_worker(self.employer, "_Test Naomi"): 90,
		}
		self.employer.db_set("calculation", "Record Only")
		for month in range(1, 7):
			run = make_run(self.employer, f"2026-{month:02}-28", "Opening")
			for worker, amount in workers.items():
				type_amounts(run, worker, ("Salary", "Pay", amount))
			submit_run(run)
		self.employer.db_set("calculation", "Calculate")

		for worker, amount in workers.items():
			row = {"item": "Ordinary Wages", "kind": "Pay", "amount": amount, "from_date": "2026-07-01"}
			worker.append("regular_pay", row)
			worker.save()
			make_answers(worker, "2026-07-01", kind="Other Staff", filing_status=SINGLE, extra_withholding=0)
		run = make_run(self.employer, "2026-07-31")
		notes = [
			row["message"] for row in get_run_view(run)["problems"] if "shows no Social" in row["message"]
		]
		self.assertEqual(len(notes), 1)
		self.assertIn("January 28, 2026", notes[0])
		taxes = [self.get_social_security(run, worker) for worker in workers]
		self.assertEqual(taxes, [6.51, 5.58])

	def get_social_security(self, run, worker) -> float:
		lines = get_pay_slip(run.name, worker.name)["lines"]
		return next(line["amount"] for line in lines if line["item"] == "Social Security")

	def test_a_tax_shows_how_much_pay_with_another_name_was_taxed(self):
		"""Record Only takes any name for the pay, so only the typed tax says what it was taken from."""
		lines = [
			frappe._dict(item="Salary", kind="Pay", amount=3000),
			frappe._dict(item="Mileage", kind="Pay", amount=50),
			frappe._dict(item="Social Security", kind="Withheld", amount=186),
			frappe._dict(item="Medicare", kind="Withheld", amount=43.5),
		]
		self.assertEqual(get_taxed(lines), {"Social Security": 3000, "Medicare": 3000})

	def test_the_pay_of_a_minister_does_not_count(self):
		"""A minister with a little office work becomes other staff in the middle of the year."""
		worker = self.make_staff(
			"_Test Aquila",
			("Ordinary Wages", "Pay", 60),
			frequency="Monthly",
			kind="Pastor or Other Minister",
			withhold_federal_tax=0,
			other_work="Less Than Half of the Time",
		)
		lines = self.pay_staff(worker, "2027-01-29")
		self.assertEqual(list(lines), [("Ordinary Wages", "Pay")])
		make_answers(worker, "2027-02-01", kind="Other Staff", filing_status=SINGLE, extra_withholding=0)
		self.assertNotIn(("Social Security", "Withheld"), self.pay_staff(worker, "2027-02-26"))

	def test_the_register_shows_the_pay_of_each_tax(self):
		"""Form 941 asks for both, and they are not the taxable pay. Medicare is made up for on the next payday."""
		clerk = self.make_staff("_Test Priscilla", WAGES, ("403(b) Before Tax", "Withheld", 200, "Plan"))
		self.pay_staff(clerk, "2026-10-15")
		pay(
			clerk,
			"2026-10-15",
			("Ordinary Wages", "Pay", 100),
			("Social Security", "Withheld", 6.2),
			run_type="Correction",
		)
		self.pay_staff(clerk, "2026-10-30")
		self.pay_staff(clerk, "2026-11-16")

		columns, rows = execute({"employer": self.employer.name, "show": "Quarter"})[:2]
		fields = {column["label"]: column["fieldname"] for column in columns}
		row = next(row for row in rows if row["worker_name"] == "_Test Priscilla")
		self.assertEqual([row[fields[label]] for label in ("Taxable Pay", *BASES)], [4000, 4600, 4600])


class TestForm8274(StaffTest):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.employer.update({"us_form_8274_on": "2020-03-01"}).save()

	def test_a_church_that_opted_out_has_neither_tax(self):
		clerk = self.make_staff("_Test Priscilla", WAGES)
		self.assertNotIn("Medicare", get_pay_items(self.employer.name))
		run = make_run(self.employer, "2027-01-15")
		self.assertIn("opted out", " ".join(get_pay_slip(run.name, clerk.name)["reasons"]))
		slip = get_slip(submit_run(run), clerk)
		self.assertEqual([line.item for line in slip.lines], ["Ordinary Wages", "Federal Income Tax"])

	def test_nobody_can_type_one(self):
		"""Paying one of them once can end the choice for the whole church, so each kind of run stops."""
		rare = self.make_staff("_Test Rhoda", is_rare_case=1)
		for run_type in ("Regular", "Opening"):
			with self.subTest(run_type):
				run = make_run(self.employer, "2026-10-30", run_type)
				type_amounts(run, rare, WAGES, ("Medicare", "Withheld", 21.75))
				self.assertIn(
					"take off the line Medicare", self.get_messages(get_run_view(run), is_stop=True)
				)
				with self.assertRaisesRegex(frappe.ValidationError, "opted out with Form 8274"):
					submit_run(run)


class TestHours(StaffTest):
	def setUp(self):
		super().setUp()
		self.worker = self.make_staff(
			"_Test Didymus", rates=[("Ordinary Wages", 20), ("Overtime", 30)], no_state_tax=0
		)
		self.pay_run = make_run(self.employer, "2027-01-15")

	def test_a_run_waits_for_the_hours(self):
		view = get_run_view(self.pay_run)
		self.assertEqual((view["can_submit"], view["workers"][0]["lines_from"]), (False, "not_typed"))
		self.assertIn("type the hours", self.get_messages(view, is_stop=True))

		self.type_in_window(self.pay_run, self.worker, hours={"Ordinary Wages": 0, "Overtime": None})
		self.assertIn("type the hours", self.get_messages(get_run_view(self.pay_run), is_stop=True))

		self.type_in_window(self.pay_run, self.worker, no_regular_pay=1, hours={"Ordinary Wages": 40})
		self.assertEqual(get_run_view(self.pay_run)["workers"][0]["lines_from"], "skipped")

	def test_the_hours_and_the_rate_are_on_the_slip(self):
		hours = {"Ordinary Wages": 40, "Overtime": 2.5}
		window = self.type_in_window(
			self.pay_run, self.worker, hours=hours, asked={"State Tax": {"amount": 17.5}}
		)
		self.assertEqual({row["item"]: row["hours"] for row in window["hours"]}, hours)
		self.assertFalse(window["one_time"])
		lines = {(line["item"], line["kind"]): line for line in window["lines"]}
		self.assertEqual(lines["Overtime", "Pay"]["amount"], 75)
		self.assertEqual(lines["State Tax", "Withheld"]["amount"], 17.5)

		slip = get_slip(submit_run(self.pay_run), self.worker)
		self.assertEqual(slip.gross_pay, 875)
		text = frappe.get_print("Cit Pay Slip", slip.name, "Pay Slip")
		self.assertRegex(text, r"40 hours at \D*20.00")
		self.assertRegex(text, r"2.50 hours at \D*30.00")
		self.assertLess(text.index("Medicare"), text.index("State Tax"))

	def test_the_state_tax_is_typed_for_each_payday(self):
		"""An amount in the regular pay fits no other number of hours."""
		self.worker.reload().append(
			"regular_pay",
			{"item": "State Tax", "kind": "Withheld", "amount": 16, "from_date": "2025-01-01"},
		)
		self.worker.save()
		window = self.type_in_window(self.pay_run, self.worker, hours={"Ordinary Wages": 40})
		self.assertTrue(window["asked"][0]["is_needed"])
		message = self.get_messages(get_run_view(self.pay_run), is_stop=True)
		self.assertIn("type the state tax, or tick", message)

	def test_a_new_rate_counts_for_hours_that_are_typed_already(self):
		self.type_in_window(self.pay_run, self.worker, hours={"Ordinary Wages": 40})
		self.worker.reload().regular_pay[0].rate = 21
		self.worker.save()
		window = get_pay_slip(self.pay_run.name, self.worker.name)
		self.assertEqual((window["lines"][0]["amount"], window["hours"][0]["rate"]), (840, 21))

		self.worker.reload().regular_pay[0].rate = 0
		self.worker.save()
		self.assertFalse(get_pay_slip(self.pay_run.name, self.worker.name)["lines"])

	def test_the_next_payday_starts_blank_and_an_amended_run_keeps_the_hours(self):
		typed = {"hours": {"Ordinary Wages": 40}, "asked": {"State Tax": {"is_none": 1}}}
		self.type_in_window(self.pay_run, self.worker, **typed)
		run = submit_run(self.pay_run)
		following = make_run(self.employer, "2027-01-29")
		window = get_pay_slip(following.name, self.worker.name)
		self.assertEqual([row["hours"] for row in window["hours"]], [None, None])
		self.assertEqual(window["period_from"], getdate("2027-01-16"))
		following.delete()

		run.reload().cancel()
		amended = frappe.copy_doc(run)
		amended.update({"amended_from": run.name, "docstatus": 0})
		amended.insert()
		self.assertEqual(get_pay_slip(amended.name, self.worker.name)["hours"][0]["hours"], 40)

	def test_blank_overtime_beside_a_salary_is_only_a_note(self):
		self.make_staff("_Test Priscilla", WAGES, rates=[("Overtime", 30)])
		self.type_in_window(self.pay_run, self.worker, no_regular_pay=1)
		view = get_run_view(self.pay_run)
		self.assertTrue(view["can_submit"])
		self.assertIn("no hours are typed for Overtime", self.get_messages(view, is_stop=False))

	def test_overtime_alone_brings_a_note_on_the_other_hours(self):
		for hours, is_noted in (({"Overtime": 5}, True), ({"Ordinary Wages": 40}, False)):
			self.type_in_window(self.pay_run, self.worker, hours=hours, asked={"State Tax": {"is_none": 1}})
			view = get_run_view(self.pay_run)
			self.assertTrue(view["can_submit"])
			notes = self.get_messages(view, is_stop=False)
			self.assertEqual("no hours are typed for Ordinary Wages" in notes, is_noted)

	def test_the_print_tells_the_hours_from_other_pay_with_the_same_name(self):
		self.type_in_window(
			self.pay_run,
			self.worker,
			hours={"Ordinary Wages": 40},
			one_time=[{"item": "Ordinary Wages", "amount": 50}],
			asked={"State Tax": {"is_none": 1}},
		)
		slip = get_slip(submit_run(self.pay_run), self.worker)
		text = frappe.get_print("Cit Pay Slip", slip.name, "Pay Slip")
		self.assertRegex(text, r"40 hours at \D*20.00<br>\D*50.00 more")

	def test_a_draft_starts_again_when_the_tax_is_typed_or_worked_out_from_now_on(self):
		self.type_in_window(self.pay_run, self.worker, hours={"Ordinary Wages": 40})
		answers = frappe.get_doc("Cit US Tax Answers", {"worker": self.worker.name})
		answers.update({"is_rare_case": 1}).save()
		view = get_run_view(self.pay_run)
		self.assertFalse(view["can_submit"])
		self.assertIn("type the amounts", self.get_messages(view, is_stop=True))

		type_amounts(self.pay_run, self.worker, ("Ordinary Wages", "Pay", 800))
		self.assertTrue(get_run_view(self.pay_run)["can_submit"])
		answers.update({"is_rare_case": 0}).save()
		self.assertIn("type the hours", self.get_messages(get_run_view(self.pay_run), is_stop=True))

	def test_hours_below_zero_are_refused(self):
		with self.assertRaisesRegex(frappe.ValidationError, "less than 0"):
			self.type_in_window(self.pay_run, self.worker, hours={"Ordinary Wages": -4})


class TestStaffAnswers(StaffTest):
	def get_tax(self, worker, payday="2027-01-15") -> float:
		return self.pay_staff(worker, payday).get(("Federal Income Tax", "Withheld"), (0,))[0]

	def test_without_a_form_the_worker_counts_as_single(self):
		"""Somebody from before 2020 counts as single without allowances on the old form."""
		new = self.make_staff("_Test Priscilla", WAGES, has_w4=0, w4_signed_on=None, filing_status=None)
		self.assertEqual(self.get_tax(new), 86.33)
		old = self.make_staff(
			"_Test Naomi", WAGES, has_w4=0, w4_signed_on=None, filing_status=None, start="2019-05-01"
		)
		self.assertEqual(self.get_tax(old, "2027-01-29"), 129.33)

	def test_an_exemption_ends_in_february_of_the_next_year(self):
		clerk = self.make_staff(
			"_Test Priscilla", WAGES, is_exempt=1, w4_signed_on="2026-02-02", filing_status=None
		)
		view = self.get_view("2027-01-15")
		self.assertIn("lasts until Tuesday, February 16, 2027", self.get_messages(view, is_stop=False))
		frappe.db.delete("Cit Pay Run", {"docstatus": 0, "employer": self.employer.name})
		lines = self.pay_staff(clerk, "2027-01-15")
		self.assertNotIn(("Federal Income Tax", "Withheld"), lines)
		self.assertIn(("Medicare", "Withheld"), lines)

		self.pay_staff(clerk, "2027-01-29")
		self.assertEqual(self.get_tax(clerk, "2027-02-16"), 0)
		view = self.get_view("2027-02-26")
		self.assertIn("ended on", self.get_messages(view, is_stop=False))
		self.assertEqual(view["workers"][0]["withheld_parts"][0], 86.33)

	def test_answers_without_the_form_stop_the_run(self):
		clerk = self.make_staff("_Test Priscilla", WAGES)
		answers = frappe.get_doc("Cit US Tax Answers", {"worker": clerk.name})
		answers.db_set("filing_status", None)
		view = self.get_view("2027-01-15")
		self.assertIn("Form W-4 is missing", self.get_messages(view, is_stop=True))
		self.assertEqual(view["problems"][0]["route"], f"/desk/cit-us-tax-answers/{answers.name}")
		with self.assertRaisesRegex(frappe.ValidationError, "filing status"):
			answers.reload().save()

	def test_pay_of_a_minister_is_not_for_other_staff(self):
		clerk = self.make_staff("_Test Priscilla", WAGES, ("Housing Allowance", "Pay", 500))
		self.assertNotIn("Housing Allowance", get_pay_items(self.employer.name, clerk.name))
		self.assertIn("only for a pastor", self.get_messages(self.get_view("2027-01-15"), is_stop=True))

	def test_a_minister_with_ordinary_work_answers_how_much(self):
		pastor = self.make_pastor(("Ministry Pay", "Pay", 4000), ("Ordinary Wages", "Pay", 500))
		answers = frappe.get_doc("Cit US Tax Answers", {"worker": pastor.name})
		run = make_run(self.employer, "2027-01-29")
		view = get_run_view(run)
		self.assertIn("how much ordinary work", self.get_messages(view, is_stop=True))

		answers.update({"other_work": "Half of the Time or More"}).save()
		self.assertIn("Ask an accountant", self.get_messages(get_run_view(run), is_stop=True))

		answers.update({"other_work": "Less Than Half of the Time"}).save()
		view = get_run_view(run)
		self.assertTrue(view["can_submit"])
		self.assertEqual(view["workers"][0]["withheld_parts"][1], 0)
		self.assertGreater(view["workers"][0]["withheld_parts"][0], 973.33)
