# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

from decimal import Decimal
from unittest.mock import Mock, patch

import frappe
import requests
from frappe.tests.utils import FrappeTestCase

from churchit.cit_payroll_us import tax_rates
from churchit.cit_payroll_us.tax_rates import UnitedStatesRates
from churchit.cit_payroll_us.test_withholding import make_page, read_rates
from churchit.cit_payroll_us.withholding import MARRIED, W4, get_income_tax


class TestUnitedStatesRates(FrappeTestCase):
	def setUp(self):
		self.rates = read_rates(2027)["rates"]
		self.numbers = {row["key"]: row["value"] for row in UnitedStatesRates().get_numbers(self.rates)}

	def test_the_shipped_files_pass_the_check(self):
		files = sorted(UnitedStatesRates.folder.glob("*.json"))
		self.assertEqual([path.stem for path in files], ["2026", "2027"])
		for path in files:
			UnitedStatesRates().check(read_rates(int(path.stem)))

	def test_the_typed_numbers_give_the_same_tax(self):
		self.assertEqual(len(self.numbers), 46)
		typed = UnitedStatesRates().make_rates(self.numbers)
		self.assertEqual(get_income_tax(typed, Decimal(4000), 12, W4(status=MARRIED)), Decimal("123.33"))

	def test_numbers_out_of_order_are_refused(self):
		for key, value, message in (
			("one_job.married.2", 10, "must be higher than"),
			("two_jobs.single.1", 0, "must be higher than 0"),
			("allowance", 90000, "Check the amounts"),
			("adjustment.married", 10, "Check the amounts"),
			("wage_base", 0, "must be higher than 0"),
			("wage_base", 8000, "Check the amounts"),
		):
			with self.subTest(key), self.assertRaisesRegex(frappe.ValidationError, message):
				UnitedStatesRates().make_rates({**self.numbers, key: value})

	def test_the_official_page_counts_only_for_its_own_year(self):
		page = Mock(text=make_page(2027, self.rates))
		with patch.object(tax_rates.requests, "get", return_value=page):
			official = UnitedStatesRates().read_official_page(2027)
			self.assertEqual({**official, "wage_base": 192300}, self.rates)
			self.assertIsNone(UnitedStatesRates().read_official_page(2028))
		with patch.object(tax_rates.requests, "get", side_effect=requests.Timeout):
			self.assertIsNone(UnitedStatesRates().read_official_page(2027))
