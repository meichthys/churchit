# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The yearly rate files of the United States, and the 46 numbers that somebody can type from IRS Publications 15-T and 15."""

from pathlib import Path

import frappe
import requests
from frappe import _

from churchit.cit_payroll.tax_tables import SECONDS_TO_WAIT, TaxRates
from churchit.cit_payroll_us.publication_15t import ADDRESS, read_page
from churchit.cit_payroll_us.withholding import (
	HEAD_OF_HOUSEHOLD,
	MARRIED,
	ONE_JOB,
	PERCENTS,
	SINGLE,
	TWO_JOBS,
	check_examples,
	check_rates,
	check_wage_base,
	make_brackets,
)


def get_status_labels() -> dict[str, str]:
	"""The names of the tables, in the order of the publication."""
	return {
		MARRIED: _("Married Filing Jointly"),
		SINGLE: _("Single or Married Filing Separately"),
		HEAD_OF_HOUSEHOLD: _("Head of Household"),
	}


class UnitedStatesRates(TaxRates):
	folder = Path(__file__).parent / "rates"
	address = "https://raw.githubusercontent.com/meichthys/churchit/version-16/churchit/cit_payroll_us/rates"
	official_address = ADDRESS

	def check(self, content: dict) -> None:
		check_rates(content["rates"])
		check_wage_base(content["rates"])
		check_examples(content["rates"], content["examples"])

	def get_numbers(self, rates: dict) -> list[dict]:
		numbers = [
			{
				"key": f"{jobs}.{status}.{index}",
				"group": group.format(label),
				"label": _("{0}% starts at").format(row[2]),
				"value": row[0],
			}
			for jobs, group in (
				(ONE_JOB, _("{0}: Standard Withholding")),
				(TWO_JOBS, _("{0}: Step 2 Box Checked")),
			)
			for status, label in get_status_labels().items()
			for index, row in enumerate(rates["brackets"][jobs][status])
			if index
		]
		other = _("Other Numbers")
		return [
			*numbers,
			{
				"key": "adjustment.married",
				"group": other,
				"label": _("Taken off, married filing jointly"),
				"value": rates["adjustment"][MARRIED],
			},
			{
				"key": "adjustment.other",
				"group": other,
				"label": _("Taken off, everyone else"),
				"value": rates["adjustment"]["other"],
			},
			{
				"key": "allowance",
				"group": other,
				"label": _("One allowance on a Form W-4 from before 2020"),
				"value": rates["allowance"],
			},
			{
				"key": "wage_base",
				"group": other,
				"label": _("Social Security wage base, from IRS Publication 15"),
				# The page of Publication 15-T does not have it.
				"value": rates.get("wage_base"),
			},
		]

	def make_rates(self, numbers: dict[str, float]) -> dict:
		rates = {
			"brackets": {
				jobs: {
					status: make_brackets(
						[numbers.get(f"{jobs}.{status}.{index}", 0) for index in range(1, len(PERCENTS))]
					)
					for status in get_status_labels()
				}
				for jobs in (ONE_JOB, TWO_JOBS)
			},
			"adjustment": {
				MARRIED: numbers.get("adjustment.married", 0),
				"other": numbers.get("adjustment.other", 0),
			},
			"allowance": numbers.get("allowance", 0),
			"wage_base": numbers.get("wage_base", 0),
		}
		self.refuse_wrong_order(rates)
		return rates

	def refuse_wrong_order(self, rates: dict) -> None:
		"""Each amount of a table is above the one before it."""
		numbers = self.get_numbers(rates)
		for before, row in zip([None, *numbers], numbers, strict=False):
			is_same_table = before and before["group"] == row["group"] and row["group"] != _("Other Numbers")
			lowest = before["value"] if is_same_table else 0
			if row["value"] <= lowest:
				frappe.throw(
					_("{0}, {1}: the amount must be higher than {2}.").format(
						row["group"], row["label"], frappe.format_value(lowest, "Float")
					)
				)
		try:
			check_rates(rates)
			check_wage_base(rates)
		except ValueError:
			frappe.throw(_("Check the amounts under {0}.").format(_("Other Numbers")))

	def read_official_page(self, year: int) -> dict | None:
		try:
			response = requests.get(ADDRESS, headers={"User-Agent": "Mozilla/5.0"}, timeout=SECONDS_TO_WAIT)
			response.raise_for_status()
			page_year, rates = read_page(response.text)
		except (requests.RequestException, ValueError) as error:
			frappe.log_error("Payroll: cannot read the tax tables from irs.gov", str(error))
			return None
		return rates if page_year == year else None
