# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

from unittest.mock import patch

import frappe

from churchit.cit_payroll.doctype.cit_payroll_worker.cit_payroll_worker import get_pay_items
from churchit.cit_payroll.packs import CALCULATE
from churchit.cit_payroll.report.payroll_register.payroll_register import execute
from churchit.cit_payroll.roster import Roster
from churchit.cit_payroll.run_view import get_run_view
from churchit.cit_payroll.slip_window import get_pay_slip, preview_pay_slip, save_pay_slip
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


class PastorTest(RollbackEachTest):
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

	def get_payments(self, run) -> list[tuple]:
		items = get_run_view(run)["due_items"]
		return [(item.title, item.amount) for item in items if item.item_type == "Payment"]

	def get_messages(self, view, is_stop: bool) -> str:
		return " ".join(row["message"] for row in view["problems"] if bool(row["is_stop"]) == is_stop)


class TestUnitedStates(PastorTest):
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
			self.get_payments(run),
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
			"end the line Social Security in the Regular Pay",
			"who gets the 403(b) Roth",
		):
			self.assertIn(words, message)

	def test_a_federal_tax_in_the_regular_pay_is_not_withheld_a_second_time(self):
		pastor = self.make_pastor(MINISTRY_PAY, ("Federal Income Tax", "Withheld", 400))
		view = self.get_view()
		self.assertFalse(view["can_submit"])
		self.assertIn("end the line Federal Income Tax", self.get_messages(view, is_stop=True))

		pastor.regular_pay[1].amount = 0
		pastor.save()
		view = self.get_view("2027-02-26")
		self.assertEqual((view["can_submit"], view["totals"]["withheld"]), (True, 973.33))

	def test_a_rare_case_is_typed_by_hand_and_owed_to_the_irs(self):
		clerk = make_worker(self.employer, "_Test Naomi")
		make_answers(clerk, kind="Other Staff", is_rare_case=1)
		run = pay(
			clerk,
			"2027-01-29",
			("Ordinary Wages", "Pay", 1500),
			("Federal Income Tax", "Withheld", 86.33, "the irs office"),
			("Medicare", "Withheld", 21.75),
			("Medicare", "Church's Share", 21.75),
		)
		self.assertEqual(self.get_payments(run), [("IRS", 129.83)])

	def test_the_register_shows_the_taxable_pay(self):
		"""Form 941 asks for it, and it is neither the pay nor one of the items."""
		self.make_pastor(MINISTRY_PAY, HOUSING, ("403(b) Before Tax", "Withheld", 300, "Plan"))
		clerk = make_worker(self.employer, "_Test Naomi")
		make_answers(clerk, kind="Other Staff", is_rare_case=1)
		typed = [("Ordinary Wages", "Pay", 1500), ("403(b) Before Tax", "Withheld", 100, "Plan")]
		pay(clerk, "2027-01-29", *typed)

		columns, rows = execute({"employer": self.employer.name, "show": "Quarter"})[:2]
		self.assertEqual([column["label"] for column in columns[2:4]], ["Pay", "Taxable Pay"])
		self.assertEqual(
			{row["worker_name"]: row["taxable_pay"] for row in rows},
			{"_Test Aquila": 3700, "_Test Naomi": 1400},
		)

	def test_the_first_withheld_tax_starts_the_quarterly_form(self):
		self.make_pastor()
		self.assertIn("Form 941", self.get_messages(self.get_view(), is_stop=False))
		submit_run(frappe.get_doc("Cit Pay Run", {"employer": self.employer.name}))
		self.assertNotIn("Form 941", self.get_messages(self.get_view("2027-02-26"), is_stop=False))

	def test_the_worker_form_offers_the_items_of_the_country(self):
		pastor = self.make_pastor()
		items = get_pay_items(self.employer.name, pastor.name)
		self.assertEqual(items["Housing Allowance"], ("Pay",))
		self.assertNotIn("Social Security", items)
		self.assertIn("Social Security", get_pay_items(self.employer.name))
		self.assertEqual(get_pay_items(make_employer("_Test Typed Church").name), {})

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


class TestTheWindow(PastorTest):
	"""The window of a pastor's pay slip: it saves only what somebody typed, and the rest is worked out again."""

	def type_in_window(self, run, worker, **values):
		window = get_pay_slip(run.name, worker.name)
		sent = {field: window[field] for field in ("period_from", "period_to", "no_regular_pay", "version")}
		sent |= values
		preview = preview_pay_slip(run.name, worker.name, sent)
		save_pay_slip(run.name, worker.name, sent)
		saved = get_pay_slip(run.name, worker.name)
		self.assertEqual(preview["lines"], saved["lines"], "the preview shows what is saved")
		return saved

	def test_a_gift_is_taxed_beside_the_regular_pay(self):
		pastor = self.make_pastor()
		run = make_run(self.employer, "2027-01-29")
		gift = {"item": "Ministry Pay", "amount": 500, "note": "Christmas gift"}
		window = self.type_in_window(run, pastor, one_time=[gift])

		self.assertTrue(window["is_calculated"])
		self.assertEqual([row["note"] for row in window["one_time"]], ["Christmas gift"])
		self.assertEqual([row["amount"] for row in window["lines"]], [4000, 2000, 500, 1023.33])
		run = submit_run(run)
		self.assertEqual(get_slip(run, pastor).take_home_pay, 5476.67)
		self.assertTrue(get_slip(run, pastor).settles_period)

	def test_other_pay_asks_for_another_state_tax(self):
		"""The amount on the worker fits the usual pay only."""
		pastor = self.make_pastor(MINISTRY_PAY, STATE_TAX, no_state_tax=0)
		run = make_run(self.employer, "2027-01-29")
		self.assertFalse(get_pay_slip(run.name, pastor.name)["asked"][0]["is_needed"])

		gift = [{"item": "Ministry Pay", "amount": 500}]
		window = self.type_in_window(run, pastor, one_time=gift)
		self.assertTrue(window["asked"][0]["is_needed"])
		self.assertIn("not the usual one", self.get_messages(get_run_view(run), is_stop=True))

		window = self.type_in_window(run, pastor, one_time=gift, asked={"State Tax": {"amount": 90}})
		state_taxes = [row["amount"] for row in window["lines"] if row["item"] == "State Tax"]
		self.assertEqual((state_taxes, window["asked"][0]["amount"]), ([90], 90))
		self.assertTrue(get_run_view(run)["can_submit"])

		window = self.type_in_window(run, pastor, one_time=gift, asked={"State Tax": {"is_none": 1}})
		self.assertEqual(window["asked"][0]["is_none"], 1)
		self.assertTrue(get_run_view(run)["can_submit"])

	def test_a_gift_on_a_payday_of_its_own_takes_no_extra_tax(self):
		"""The $850 more that the pastor asked for is taken on the regular payday."""
		pastor = self.make_pastor()
		run = make_run(self.employer, "2027-01-29")
		gift = [{"item": "Ministry Pay", "amount": 4000}]
		window = self.type_in_window(run, pastor, one_time=gift, no_regular_pay=1)
		self.assertEqual([row["amount"] for row in window["lines"]], [4000, 123.33])
		self.assertNotIn("more on each payday", " ".join(window["reasons"]))
		self.assertIn("can be too low", self.get_messages(get_run_view(run), is_stop=False))

	def test_other_pay_brings_a_note_on_the_local_tax(self):
		pastor = self.make_pastor(MINISTRY_PAY, ("Local Tax", "Withheld", 40, "City"))
		run = make_run(self.employer, "2027-01-29")
		self.assertNotIn("Local Tax", self.get_messages(get_run_view(run), is_stop=False))
		self.type_in_window(run, pastor, one_time=[{"item": "Ministry Pay", "amount": 500}])
		self.assertIn("the Local Tax is the usual", self.get_messages(get_run_view(run), is_stop=False))

	def test_no_regular_pay_leaves_no_line(self):
		pastor = self.make_pastor()
		run = make_run(self.employer, "2027-01-29")
		self.assertEqual(self.type_in_window(run, pastor, no_regular_pay=1)["lines"], [])

	def test_the_run_shows_each_tax_in_its_column(self):
		self.make_pastor(MINISTRY_PAY, STATE_TAX, ("403(b) Roth", "Withheld", 50, "Plan"), no_state_tax=0)
		view = self.get_view()
		self.assertEqual(view["withheld_columns"][0], "Federal Income Tax")
		self.assertEqual(view["workers"][0]["withheld_parts"], [973.33, 0, 80, 50])
		self.assertEqual(view["withheld_totals"], [973.33, 0, 80, 50])
		self.assertEqual(view["workers"][0]["kind_of_worker"], "Pastor")
		self.assertEqual(view["tax_table"]["title"], "United States 2027")
		run = submit_run(frappe.get_doc("Cit Pay Run", {"employer": self.employer.name}))
		self.assertEqual(run.tax_table, view["tax_table"]["name"])

	def test_an_amended_run_keeps_only_what_was_typed(self):
		pastor = self.make_pastor()
		run = make_run(self.employer, "2027-01-29")
		self.type_in_window(run, pastor, one_time=[{"item": "Ministry Pay", "amount": 500}])
		run = submit_run(run)
		run.cancel()
		amended = frappe.copy_doc(run)
		amended.update({"amended_from": run.name, "docstatus": 0})
		amended.insert()
		window = get_pay_slip(amended.name, pastor.name)
		self.assertEqual([row["amount"] for row in window["one_time"]], [500])
		self.assertEqual(len(window["lines"]), 4)


class TestStates(RollbackEachTest):
	def test_each_state_has_a_page_or_no_income_tax(self):
		options = frappe.get_meta("Cit Payroll Employer").get_field("us_state").options.split()
		states = " ".join(sorted((*STATE_TAX_PAGES, *STATES_WITHOUT_INCOME_TAX))).split()
		self.assertEqual(sorted(options), sorted(states))
