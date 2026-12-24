# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

import frappe
import requests
from frappe.tests.classes.context_managers import patch_hooks
from frappe.utils import getdate

from churchit.cit_finances.doctype.cit_giving_settings.cit_giving_settings import get_currency
from churchit.cit_payroll import tax_tables
from churchit.cit_payroll.doctype.cit_tax_table.cit_tax_table import get_table
from churchit.cit_payroll.packs import CALCULATE, PACKS_HOOK, RecordOnly
from churchit.tests.helpers import RollbackEachTest, ensure_user
from churchit.tests.payroll_helpers import make_employer

COUNTRY = "New Zealand"
EDITOR = "_test_tax_rates@example.com"


class OneRate(tax_tables.TaxRates):
	"""A country whose rates are one number, which has to be above 0."""

	address = "https://rates.example.com"
	official_address = "https://tax-office.example.com"

	def check(self, content):
		if content["rates"]["rate"] <= 0:
			raise ValueError("the rate is not above 0")

	def get_numbers(self, rates):
		return [{"key": "rate", "group": "Rates", "label": "Rate", "value": rates["rate"]}]

	def make_rates(self, numbers):
		return {"rate": numbers["rate"]}


class OneRatePack(RecordOnly):
	tax_rates = OneRate


def make_file(year=None, rate=10, revision=1) -> dict:
	year = year or getdate().year
	return {
		"title": f"_Test Rates {year}",
		"from_date": f"{year}-01-01",
		"to_date": f"{year}-12-31",
		"revision": revision,
		"source": "The tax office",
		"rates": {"rate": rate},
		"examples": [],
	}


def answer(files: dict):
	"""What the internet answers: *files* is {year: content}, and a year without a file is not found."""

	def get(address, timeout):
		content = files.get(int(address.split("/")[-1].removesuffix(".json")))
		found = Mock(status_code=200, json=lambda: content)
		return found if content else Mock(status_code=requests.codes.not_found)

	return patch.object(tax_tables.requests, "get", side_effect=get)


class TestTaxTables(RollbackEachTest):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.enterClassContext(patch_hooks({PACKS_HOOK: {"nz": [f"{__name__}.OneRatePack"]}}))
		cls.enterClassContext(patch.object(OneRatePack, "currency", get_currency()))
		ensure_user(EDITOR, "Editor", ("Church Payroll Editor",))

	def get_rate(self, day=None):
		table = get_table(COUNTRY, getdate(day))
		return table and table.rates["rate"]

	def make_employer(self):
		return make_employer("_Test Rates Church", country=COUNTRY, calculation=CALCULATE)

	def test_the_files_of_the_app_load_once(self):
		with TemporaryDirectory() as folder, patch.object(OneRate, "folder", Path(folder), create=True):
			(Path(folder) / "this_year.json").write_text(json.dumps(make_file()))
			tax_tables.load_shipped_tables()
			tax_tables.load_shipped_tables()

		self.assertEqual(self.get_rate(), 10)
		self.assertEqual(frappe.db.count("Cit Tax Table", {"country": COUNTRY}), 1)

	def test_the_daily_job_gets_a_correction_and_the_next_year(self):
		self.make_employer()
		next_year = getdate().year + 1
		tax_tables.add_shipped_table(COUNTRY, OneRate(), make_file())
		with answer({getdate().year: make_file(rate=11, revision=2), next_year: make_file(next_year, 12)}):
			tax_tables.get_new_rates_daily()
			self.assertEqual(tax_tables.get_new_rates(), [], "the same files again")

		self.assertEqual((self.get_rate(), self.get_rate(f"{next_year}-01-31")), (11, 12))

	def test_the_daily_job_asks_nobody_without_a_need(self):
		"""Not while no employer calculates, and not with Get New Rates off."""
		with answer({}) as get:
			tax_tables.get_new_rates_daily()
			self.make_employer()
			frappe.db.set_single_value("Cit Payroll Settings", "get_new_rates", 0)
			tax_tables.get_new_rates_daily()
			get.assert_not_called()

	def test_a_wrong_file_or_no_internet_keeps_the_old_rates(self):
		self.make_employer()
		tax_tables.add_shipped_table(COUNTRY, OneRate(), make_file())
		with answer({getdate().year: make_file(rate=0, revision=2)}):
			self.assertEqual(tax_tables.get_new_rates(), [])
		with answer({getdate().year: make_file(getdate().year + 1, rate=11)}):
			self.assertEqual(tax_tables.get_new_rates(), [], "a file with the days of another year")
		with answer({getdate().year: make_file(rate="ten", revision=2)}):
			self.assertEqual(tax_tables.get_new_rates(), [])
		with patch.object(tax_tables.requests, "get", side_effect=requests.ConnectionError):
			self.assertEqual(tax_tables.get_new_rates(), [])
		self.assertEqual(self.get_rate(), 10)

	def test_a_churchs_own_rates_count_until_a_newer_revision_comes(self):
		year = getdate().year
		tax_tables.add_shipped_table(COUNTRY, OneRate(), make_file())
		frappe.set_user(EDITOR)
		table = tax_tables.make_tax_table(COUNTRY, year, {"rate": 15})
		frappe.set_user("Administrator")
		self.assertEqual(self.get_rate(), 15)

		tax_tables.add_shipped_table(COUNTRY, OneRate(), make_file())
		self.assertEqual(self.get_rate(), 15, "the same file changes nothing")
		tax_tables.add_shipped_table(COUNTRY, OneRate(), make_file(rate=16, revision=2))
		self.assertEqual(self.get_rate(), 16)

		doc = frappe.get_doc("Cit Tax Table", table)
		doc.run_method("onload")
		self.assertEqual(doc.get_onload().numbers[0]["value_before"], 10)

	def test_only_someone_who_runs_payroll_for_every_church_enters_rates(self):
		tax_tables.add_shipped_table(COUNTRY, OneRate(), make_file())
		frappe.set_user(ensure_user("_test_tax_reader@example.com", "Reader", ("Church Payroll",)))
		for call in (
			lambda: tax_tables.make_tax_table(COUNTRY, getdate().year, {"rate": 1}),
			lambda: tax_tables.get_table_to_fill(COUNTRY, getdate().year),
			tax_tables.check_for_new_rates,
		):
			self.assertRaises(frappe.PermissionError, call)

		frappe.set_user(EDITOR)
		with patch.object(tax_tables, "has_every_church", return_value=False):
			self.assertRaises(frappe.PermissionError, tax_tables.check_for_new_rates)
		with self.assertRaisesRegex(frappe.ValidationError, "last year, this year or next year"):
			tax_tables.make_tax_table(COUNTRY, 2000, {"rate": 1})

	def test_the_window_shows_the_old_amount_beside_the_official_one(self):
		tax_tables.add_shipped_table(COUNTRY, OneRate(), make_file())
		frappe.set_user(EDITOR)
		year = getdate().year + 1
		empty = tax_tables.get_table_to_fill(COUNTRY, year)["numbers"][0]
		self.assertEqual((empty["value"], empty["value_before"]), (None, 10))
		with patch.object(OneRate, "read_official_page", return_value={"rate": 12}):
			filled = tax_tables.get_table_to_fill(COUNTRY, year)["numbers"][0]
		self.assertEqual((filled["value"], filled["value_before"]), (12, 10))
