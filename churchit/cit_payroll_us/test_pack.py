# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

from unittest.mock import patch

import frappe

from churchit.cit_payroll.packs import CALCULATE
from churchit.cit_payroll.roster import Roster
from churchit.cit_payroll.run_view import get_run_view
from churchit.cit_payroll.tax_tables import add_shipped_table
from churchit.cit_payroll_us.pack import UnitedStates
from churchit.cit_payroll_us.states import STATE_TAX_PAGES, STATES_WITHOUT_INCOME_TAX
from churchit.cit_payroll_us.tax_rates import UnitedStatesRates
from churchit.cit_payroll_us.test_withholding import read_rates
from churchit.tests.helpers import RollbackEachTest
from churchit.tests.payroll_helpers import (
	get_slip,
	make_answers,
	make_employer,
	make_run,
	make_worker,
	pay,
	submit_run,
	type_amounts,
)

MINISTRY_PAY = ("Ministry Pay", "Pay", 4000)
HOUSING = ("Housing Allowance", "Pay", 2000)
STATE_TAX = ("State Tax", "Withheld", 80)


class TestUnitedStates(RollbackEachTest):
	"""A pastor with $4,000 of ministry pay and $2,000 of housing a month, who asked for $850 more than the tables
	take, in the state of Arizona."""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		currency = "churchit.cit_payroll.doctype.cit_payroll_employer.cit_payroll_employer.get_currency"
		cls.enterClassContext(patch(currency, return_value="USD"))
		for year in (2026, 2027):
			add_shipped_table("United States", UnitedStatesRates(), read_rates(year))
		cls.employer = make_employer(
			"_Test US Church", country="United States", calculation=CALCULATE, us_state="Arizona"
		)

	def make_pastor(self, *lines, approved_on="2026-12-14", **answers):
		pastor = make_worker(self.employer, "_Test Aquila", *lines or (MINISTRY_PAY, HOUSING))
		for row in pastor.regular_pay:
			row.approved_on = approved_on if row.item == "Housing Allowance" else None
		pastor.save()
		make_answers(pastor, **answers)
		return pastor

	def get_view(self, payday="2027-01-29"):
		return get_run_view(make_run(self.employer, payday))

	def get_lines(self, worker, payday="2027-01-29", **typed):
		run = make_run(self.employer, payday)
		if typed:
			type_amounts(run, worker, **typed)
		run = submit_run(run)
		return {line.item: (line.amount, line.taxable_base) for line in get_slip(run, worker).lines}

	def get_messages(self, view, is_stop: bool) -> str:
		return " ".join(row["message"] for row in view["problems"] if bool(row["is_stop"]) == is_stop)

	def test_the_example_of_the_plan(self):
		"""Housing stays out of the taxable pay, and the tax on the rest is $973.33 a month."""
		self.assertEqual(
			self.get_lines(self.make_pastor()),
			{
				"Ministry Pay": (4000, 4000),
				"Housing Allowance": (2000, 0),
				"Federal Income Tax": (973.33, 4000),
			},
		)

	def test_housing_counts_only_from_the_day_after_its_approval(self):
		"""The IRS takes no approval that comes later, so the housing of that payday is taxed like other pay."""
		self.make_pastor(approved_on="2027-01-29")
		view = self.get_view()
		self.assertTrue(view["can_submit"])
		self.assertIn("housing is taxed", self.get_messages(view, is_stop=False))
		self.assertGreater(view["totals"]["withheld"], 973.33)

		self.assertNotIn("housing", self.get_messages(self.get_view("2027-02-26"), is_stop=False))

	def test_before_tax_deductions_lower_the_taxable_pay(self):
		plan = "Church retirement plan"
		lines = self.get_lines(
			self.make_pastor(
				MINISTRY_PAY,
				("403(b) Before Tax", "Withheld", 300, plan),
				("403(b) Roth", "Withheld", 100, plan),
				("Church's Retirement Contribution", "Church's Share", 200, plan),
				("Parsonage Value", "Shown Only", 1500),
			)
		)
		self.assertEqual(lines["Federal Income Tax"], (943.33, 3700))

	def test_no_request_means_no_tax_and_no_need_of_a_table(self):
		"""A church never withholds from a minister who did not ask, not even in a year without rates."""
		self.make_pastor(withhold_federal_tax=0)
		view = self.get_view("2031-01-31")
		self.assertEqual((view["totals"]["withheld"], view["can_submit"]), (0, True))

	def test_a_payday_without_rates_stops(self):
		self.make_pastor()
		view = self.get_view("2031-01-31")
		self.assertFalse(view["can_submit"])
		self.assertTrue(view["problems"][0]["needs_tax_table"])
		self.assertIn("no tax rates for 2031", self.get_messages(view, is_stop=True))

	def test_a_worker_without_answers_stops_the_run(self):
		make_worker(self.employer, "_Test Aquila", MINISTRY_PAY)
		view = self.get_view()
		self.assertFalse(view["can_submit"])
		self.assertIn("answer the tax questions", self.get_messages(view, is_stop=True))
		self.assertIn("/cit-us-tax-answers/new?worker=", view["problems"][0]["route"])

	def test_the_state_tax_is_asked_for(self):
		"""It is an amount or a tick, and the money goes to the state."""
		pastor = self.make_pastor(no_state_tax=0)
		self.assertIn("type the state tax", self.get_messages(self.get_view(), is_stop=True))

		pastor.append(
			"regular_pay",
			{**dict(zip(("item", "kind", "amount"), STATE_TAX, strict=True)), "from_date": "2025-01-01"},
		)
		pastor.save()
		run = submit_run(frappe.get_doc("Cit Pay Run", {"employer": self.employer.name}))
		self.assertEqual(
			[(row["owed_to"], row["amount"]) for row in get_run_view(run)["owed"]],
			[("IRS", 973.33), ("Arizona", 80)],
		)

	def test_the_state_tax_is_looked_up_again_after_a_raise(self):
		pastor = self.make_pastor(MINISTRY_PAY, STATE_TAX, no_state_tax=0)
		for row in pastor.regular_pay:
			row.checked_on = "2027-01-02"
		pastor.save()
		self.assertNotIn("state tax", self.get_messages(self.get_view(), is_stop=False))

		pastor.append(
			"regular_pay", {"item": "Ministry Pay", "kind": "Pay", "amount": 4200, "from_date": "2027-02-01"}
		)
		pastor.save()
		self.assertIn(
			"the state tax was last looked up", self.get_messages(self.get_view("2027-02-26"), False)
		)

	def test_a_state_without_an_income_tax_asks_nothing(self):
		self.employer.us_state = "Texas"
		self.employer.save()
		self.make_pastor(no_state_tax=0)
		self.assertTrue(self.get_view()["can_submit"])

	def test_an_item_that_is_not_on_the_list_stops(self):
		self.make_pastor(
			("Salary", "Pay", 1000), ("Social Security", "Withheld", 62), ("403(b) Roth", "Withheld", 10)
		)
		message = self.get_messages(self.get_view(), is_stop=True)
		for words in (
			"Salary (Pay) is not a pay item",
			"take off the line Social Security",
			"who gets the 403(b) Roth",
		):
			self.assertIn(words, message)

	def test_other_staff_are_typed_by_hand_and_owed_to_the_irs(self):
		clerk = make_worker(self.employer, "_Test Naomi")
		make_answers(clerk, kind="Other Staff")
		run = pay(
			clerk,
			"2027-01-29",
			("Ordinary Wages", "Pay", 1500),
			("Federal Income Tax", "Withheld", 86.33, "the irs office"),
			("Medicare", "Withheld", 21.75),
			("Medicare", "Church's Share", 21.75),
		)
		self.assertEqual(
			[(row["owed_to"], row["amount"]) for row in get_run_view(run)["owed"]], [("IRS", 129.83)]
		)

	def test_the_first_withheld_tax_starts_the_quarterly_form(self):
		self.make_pastor()
		self.assertIn("Form 941", self.get_messages(self.get_view(), is_stop=False))
		submit_run(frappe.get_doc("Cit Pay Run", {"employer": self.employer.name}))
		self.assertNotIn("Form 941", self.get_messages(self.get_view("2027-02-26"), is_stop=False))

	def test_the_reasons_name_each_rule(self):
		pastor = self.make_pastor()
		run = make_run(self.employer, "2027-01-29")
		slip = Roster(run).get_slip(pastor)
		reasons = " ".join(UnitedStates(self.employer).get_reasons(slip, pastor))
		for words in (
			"housing that the church approved",
			"tables of 2027",
			"850.00 more",
			"no Social Security",
		):
			self.assertIn(words, reasons)


class TestStates(RollbackEachTest):
	def test_each_state_has_a_page_or_no_income_tax(self):
		options = frappe.get_meta("Cit Payroll Employer").get_field("us_state").options.split()
		states = " ".join(sorted((*STATE_TAX_PAGES, *STATES_WITHOUT_INCOME_TAX))).split()
		self.assertEqual(sorted(options), sorted(states))
