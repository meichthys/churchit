# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

import re
from datetime import date
from pathlib import Path
from unittest.mock import patch

import frappe
from frappe.tests.classes.context_managers import patch_hooks
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, flt, getdate

from churchit.cit_finances.doctype.cit_giving_settings.cit_giving_settings import get_currency
from churchit.cit_payroll.doctype.cit_payroll_due_item.cit_payroll_due_item import record_as_done
from churchit.cit_payroll.lines import CHURCH_SHARE, PAY, WITHHELD
from churchit.cit_payroll.packs import CALCULATE, PACKS_HOOK, Problem, RecordOnly
from churchit.cit_payroll.report.payroll_register.payroll_register import execute as get_register
from churchit.cit_payroll.run_view import get_run_view
from churchit.tests.helpers import RollbackEachTest
from churchit.tests.payroll_helpers import (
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

ONE_COUNTRYS_WORDS = re.compile(
	r"\b(SSN|EIN|W-2|W-4|941|1099|FICA|IRS|federal|Social Security|Medicare|housing allowance)\b",
	re.IGNORECASE,
)


class InventedCountry(RecordOnly):
	"""Its tax year starts in July, its taxes have no decimals, and it wants a return after each payday."""

	def get_year_start(self, day: date) -> date:
		return date(day.year if day.month >= 7 else day.year - 1, 7, 1)

	def get_lines(self, slip, worker) -> list[dict]:
		lines = [line for line in super().get_lines(slip, worker) if line["kind"] == PAY]
		wages = sum(flt(line["amount"]) for line in lines)
		if not wages:
			return lines
		return lines + [
			{"item": item, "kind": kind, "amount": round(amount), "owed_to": "Revenue Office"}
			for item, kind, amount in (
				("Income Tax", WITHHELD, wages * 0.1),
				("Family Refund", WITHHELD, -25),
				("Employer Levy", CHURCH_SHARE, wages * 0.04),
			)
		]

	def get_problems(self, slip, worker) -> list[Problem]:
		if slip.lines and not worker.tax_id_ending:
			return [Problem("the tax ID is missing.")]
		return super().get_problems(slip, worker)

	def get_due_items(self, run, slips) -> list[dict]:
		form = {"item_type": "Form", "title": "Wage Return", "due_date": add_days(run.payday, 20)}
		return [*super().get_due_items(run, slips), form]


class TestInventedCountry(RollbackEachTest):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		paths = {"nz": [f"{__name__}.InventedCountry"]}
		cls.enterClassContext(patch_hooks({PACKS_HOOK: paths}))
		cls.enterClassContext(patch.object(InventedCountry, "currency", get_currency()))
		cls.employer = make_employer("_Test Invented Church", calculation=CALCULATE)

	def test_the_pack_works_out_a_whole_payday(self):
		anna = make_worker(self.employer, "_Test Anna", ("Wages", "Pay", 1234.5), tax_id_ending="1234")
		run = make_run(self.employer, "2025-06-30")
		type_amounts(run, anna, ("Wages", "Pay", 1234.5), ("Overtime", "Pay", 100))
		run = submit_run(run)

		slip = get_slip(run, anna)
		self.assertEqual(
			[(line.item, line.amount) for line in slip.lines],
			[
				("Wages", 1234.5),
				("Overtime", 100),
				("Income Tax", 133),
				("Family Refund", -25),
				("Employer Levy", 53),
			],
		)
		self.assertEqual((slip.withheld, slip.take_home_pay, slip.church_share), (108, 1226.5, 53))
		self.assertEqual((run.total_cost, get_balance(self.employer)), (1387.5, -1387.5))

		payment, form = get_run_view(run)["due_items"]
		self.assertEqual(
			(payment.item_type, payment.title, payment.amount), ("Payment", "Revenue Office", 161)
		)
		self.assertEqual(
			(form.item_type, form.title, form.due_date), ("Form", "Wage Return", getdate("2025-07-20"))
		)
		record_as_done(form.name, "2025-07-18")
		self.assertFalse(get_run_view(run)["can_cancel"], "the return is filed")

	def test_the_tax_year_of_the_pack_starts_in_july(self):
		anna = make_worker(self.employer, "_Test Anna", WAGES, tax_id_ending="1234")
		pay(anna, "2025-06-30")
		pay(anna, "2025-07-31")

		_columns, rows = get_register({"employer": self.employer.name, "show": "Year"})
		self.assertEqual(
			[(row["period"], row["gross_pay"]) for row in rows],
			[("Jul 2025 to Jun 2026", 1000), ("Jul 2024 to Jun 2025", 1000)],
		)

	def test_a_missing_answer_stops_the_run_until_it_is_given(self):
		anna = make_worker(self.employer, "_Test Anna", WAGES)
		run = make_run(self.employer, "2025-06-30")
		self.assertFalse(get_run_view(run)["can_submit"])
		with self.assertRaisesRegex(frappe.ValidationError, "_Test Anna</strong>: the tax ID is missing."):
			submit_run(run)

		anna.tax_id_ending = "1234"
		anna.save()
		self.assertEqual(submit_run(run).total_cost, 1040)

	def test_an_employer_on_record_only_types_the_lines_in_the_same_country(self):
		employer = make_employer("_Test Typed Church")
		ben = make_worker(employer, "_Test Ben")
		run = pay(ben, "2025-06-30", WAGES, ("Income Tax", "Withheld", 88.88, "Revenue Office"))

		self.assertEqual([line.item for line in get_slip(run, ben).lines], ["Wages", "Income Tax"])
		self.assertEqual([item.title for item in get_run_view(run)["due_items"]], ["Revenue Office"])

	def test_a_pack_in_another_currency_than_the_funds_is_refused(self):
		with (
			patch.object(InventedCountry, "currency", "ZZZ"),
			self.assertRaisesRegex(
				frappe.ValidationError, "in ZZZ, but your funds are in .* Choose Record Only"
			),
		):
			make_employer("_Test Foreign Church", calculation=CALCULATE)


class TestNoCountryInTheCore(FrappeTestCase):
	def test_no_file_of_the_core_names_a_thing_of_one_country(self):
		"""The rules and forms of one country belong in its pack, so the core works in every country. The page of the
		manual has a chapter for each."""
		app = Path(frappe.get_app_path("churchit"))
		manual = app / "cit_payroll/workspace/manual:_church_payroll"
		pay_slip = app / "templates/print_formats/pay_slip.html"
		found = [
			f"{path.relative_to(app)}: {match}"
			for path in (*(app / "cit_payroll").rglob("*"), pay_slip)
			if path.is_file() and "__pycache__" not in path.parts and not path.name.startswith("test_")
			if manual not in path.parents
			for match in ONE_COUNTRYS_WORDS.findall(path.read_text())
		]

		self.assertEqual(found, [])
