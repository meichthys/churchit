# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

import copy
import gzip
import json
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

from frappe.tests.utils import FrappeTestCase

from churchit.cit_payroll_us.publication_15t import read_page
from churchit.cit_payroll_us.withholding import (
	HEAD_OF_HOUSEHOLD,
	MARRIED,
	SINGLE,
	W4,
	check_examples,
	check_rates,
	convert_old_form,
	get_exact_income_tax,
	get_income_tax,
	make_brackets,
	to_decimal,
)

FOLDER = Path(__file__).parent
PAYDAYS = {"weekly": 52, "biweekly": 26, "semimonthly": 24, "monthly": 12, "daily": 260}


def read_rates(year: int) -> dict:
	return json.loads((FOLDER / f"rates/{year}.json").read_text())


def round_as_printed(tax: Decimal, period: str) -> Decimal:
	"""The IRS prints its tables in whole dollars, and the daily ones in tenths."""
	return tax.quantize(Decimal("0.1" if period == "daily" else "1"), ROUND_HALF_UP)


class TestIncomeTax(FrappeTestCase):
	"""Each printed amount is the tax at the middle of its wage bracket."""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.rates = read_rates(2027)["rates"]
		data = gzip.decompress((FOLDER / "test_data/wage_brackets_2027.json.gz").read_bytes())
		cls.printed = json.loads(data)

	def get_tax(self, row: list, period: str, w4: W4) -> Decimal:
		pay = (to_decimal(row[0]) + to_decimal(row[1])) / 2
		return round_as_printed(get_exact_income_tax(self.rates, pay, PAYDAYS[period], w4), period)

	def test_the_printed_tables_for_a_form_from_2020_on_match(self):
		columns = [
			W4(status=status, has_two_jobs=has_two_jobs)
			for status in (MARRIED, HEAD_OF_HOUSEHOLD, SINGLE)
			for has_two_jobs in (False, True)
		]
		wrong = [
			(period, row[0], w4.status, w4.has_two_jobs)
			for period, rows in self.printed["new_form"].items()
			for row in rows
			for w4, tax in zip(columns, row[2:], strict=True)
			if self.get_tax(row, period, w4) != to_decimal(tax)
		]
		# The IRS made this one cell from a bracket that it had not rounded yet.
		self.assertEqual(wrong, [("monthly", 5385, HEAD_OF_HOUSEHOLD, True)])

	def test_the_printed_tables_for_an_older_form_match(self):
		wrong = []
		for name, rows in self.printed["old_form"].items():
			period, status = name.split("/")
			forms = [
				convert_old_form(self.rates, status == "married", allowances, Decimal(0))
				for allowances in range(11)
			]
			for row in rows:
				wrong += [
					(name, row[0], allowances)
					for allowances, tax in enumerate(row[2:])
					if self.get_tax(row, period, forms[allowances]) != to_decimal(tax)
				]
		self.assertEqual(wrong, [])

	def test_the_answers_on_the_form_change_the_tax(self):
		pay = Decimal(4000)
		self.assertEqual(get_income_tax(self.rates, pay, 12, W4(status=MARRIED)), Decimal("123.33"))
		for more, tax in (
			({"extra": Decimal(850)}, "973.33"),
			({"credits": Decimal(1200)}, "23.33"),
			({"credits": Decimal(2300)}, "0.00"),
			({"other_income": Decimal(1200)}, "133.33"),
			({"deductions": Decimal(1200)}, "113.33"),
		):
			with self.subTest(more):
				self.assertEqual(
					get_income_tax(self.rates, pay, 12, W4(status=MARRIED, **more)), Decimal(tax)
				)


class TestRateFiles(FrappeTestCase):
	def test_every_file_passes_its_own_checks(self):
		for path in sorted((FOLDER / "rates").glob("*.json")):
			with self.subTest(path.name):
				content = json.loads(path.read_text())
				self.assertEqual(content["title"], f"United States {path.stem}")
				check_rates(content["rates"])
				check_examples(content["rates"], content["examples"])

	def test_a_damaged_file_is_refused(self):
		content = read_rates(2027)

		def damage(row: int, value: float) -> dict:
			rates = copy.deepcopy(content["rates"])
			rates["brackets"]["one_job"]["single"][row][0] = value
			return rates

		with self.assertRaisesRegex(ValueError, "is not above"):
			check_rates(damage(2, 7000))
		with self.assertRaisesRegex(ValueError, "does not follow from the row above"):
			check_rates(damage(2, 20900))
		with self.assertRaisesRegex(ValueError, "no worked examples"):
			check_examples(content["rates"], [])
		with self.assertRaisesRegex(ValueError, "gives"):
			check_examples(read_rates(2026)["rates"], content["examples"])

	def test_the_seven_starts_of_a_table_give_the_rest_of_it(self):
		for jobs, tables in read_rates(2027)["rates"]["brackets"].items():
			for status, rows in tables.items():
				with self.subTest(jobs=jobs, status=status):
					made = make_brackets([row[0] for row in rows[1:]])
					for row, made_row in zip(rows, made, strict=True):
						self.assertAlmostEqual(row[1], made_row[1], delta=0.11)


class TestPage(FrappeTestCase):
	def test_the_page_of_the_publication_gives_the_rates(self):
		rates = read_rates(2027)["rates"]
		page = make_page(2027, rates)
		del rates["wage_base"]  # Publication 15 has it
		self.assertEqual(read_page(page), (2027, rates))

	def test_a_page_that_looks_different_is_refused(self):
		page = make_page(2027, read_rates(2027)["rates"])
		for changed in (page.replace("line 1j", "line 2k"), page.replace("Head of Household", "Others")):
			with self.assertRaises(ValueError):
				read_page(changed)


def make_page(year: int, rates: dict) -> str:
	"""A page with the words and the table rows that the reader looks for on irs.gov."""
	names = {
		MARRIED: "Married Filing Jointly",
		SINGLE: "Single or Married Filing Separately",
		HEAD_OF_HOUSEHOLD: "Head of Household",
	}
	rows = []
	for status, name in names.items():
		rows.append(f"<th>{name}</th><th>{name}</th>")
		both = zip(*(rates["brackets"][jobs][status] for jobs in ("one_job", "two_jobs")), strict=True)
		for pair in both:
			rows.append(
				"".join(
					f"<td>${start:,}</td><td></td><td>${tax:,}</td><td>{percent}%</td><td>${start:,}</td>"
					for start, tax, percent in pair
				)
			)
	table = "".join(f"<tr>{row}</tr>" for row in rows)
	married, other = (f"{rates['adjustment'][key]:,}" for key in (MARRIED, "other"))
	return (
		f"<title>Publication 15-T ({year}), Methods</title><table>{table}</table>"
		f"<p>enter ${married} if the taxpayer is married filing jointly or ${other} otherwise</p>"
		f"<p>Multiply line 1j by ${rates['allowance']:,}</p>"
	)
