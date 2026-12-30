# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

import frappe
from frappe.utils import today

from churchit.cit_payroll_us.add_worker import add_worker, get_choices, preview_worker
from churchit.cit_payroll_us.test_pack import PastorTest
from churchit.tests.payroll_helpers import make_employer


class TestAddWorker(PastorTest):
	def get_values(self, **values) -> dict:
		"""What the window sends for the pastor of the plan's example, who starts in 2027."""
		return {
			"employer": self.employer.name,
			"legal_name": "_Test Aquila",
			"start_date": "2027-01-01",
			"pay_frequency": "Monthly",
			"city": "Mesa",
			"regular_pay": [
				{"item": "Ministry Pay", "amount": 4000},
				{"item": "Housing Allowance", "amount": 2000, "approved_on": "2026-12-14"},
				{"item": "403(b) Before Tax", "amount": 300, "owed_to": "Church retirement plan"},
			],
			"kind": "Pastor or Other Minister",
			"decided_by": "Elders' meeting",
			"decided_on": "2026-12-14",
			"withhold_federal_tax": 1,
			"no_state_tax": 1,
			"w4_signed_on": "2026-12-20",
			"filing_status": "Married Filing Jointly or Qualifying Surviving Spouse",
			"extra_withholding": 850,
			**values,
		}

	def test_the_preview_shows_what_the_first_payday_will_be(self):
		preview = preview_worker(self.get_values())
		self.assertEqual((preview["gross_pay"], preview["take_home_pay"]), (6000, 4756.67))
		self.assertEqual(preview["withheld_parts"], [943.33, 0, 0, 300])
		self.assertFalse(preview["problems"])

		added = add_worker(self.get_values())
		row = next(row for row in self.get_view()["workers"] if row["worker"] == added["name"])
		self.assertEqual(row["take_home_pay"], 4756.67)

	def test_the_worker_and_the_answers_are_saved_together(self):
		added = add_worker(self.get_values())
		worker = frappe.get_doc("Cit Payroll Worker", added["name"])
		answers = frappe.get_doc("Cit US Tax Answers", {"worker": worker.name})
		self.assertEqual((worker.city, worker.regular_pay[2].kind), ("Mesa", "Withheld"))
		self.assertEqual((answers.from_date, answers.extra_withholding), (worker.start_date, 850))
		self.assertEqual(str(added["report_by"]), "2027-01-21")

		with self.assertRaisesRegex(frappe.ValidationError, "filing status"):
			add_worker(self.get_values(filing_status=None))

	def test_the_preview_says_what_it_still_needs(self):
		self.assertIn("Form W-4", preview_worker(self.get_values(filing_status=None))["note"])
		self.assertIn("no tax for this worker", preview_worker(self.get_values(is_rare_case=1))["note"])
		problems = preview_worker(self.get_values(no_state_tax=0))["problems"]
		self.assertIn("type the state tax", problems[0])

	def test_the_preview_of_pay_by_the_hour_is_for_40_hours(self):
		"""The state tax is typed on each payday, so the take-home pay is before it."""
		staff = {
			"kind": "Other Staff",
			"pay_frequency": "Twice a Month",
			"no_state_tax": 0,
			"has_w4": 1,
			"filing_status": "Single or Married Filing Separately",
			"extra_withholding": 0,
			"regular_pay": [{"item": "Ordinary Wages", "rate": 20}],
		}
		preview = preview_worker(self.get_values(**staff))
		self.assertEqual((preview["hours"], preview["typed"], preview["problems"]), (40, ["State Tax"], []))
		self.assertEqual(preview["withheld_parts"], [10.83, 61.2, 0, 0])
		self.assertEqual((preview["take_home_pay"], preview["church_share"]), (727.97, 61.2))

		added = add_worker(self.get_values(**staff))
		self.assertEqual(frappe.get_doc("Cit Payroll Worker", added["name"]).regular_pay[0].rate, 20)

	def test_each_kind_of_worker_has_its_own_items(self):
		choices = get_choices(self.employer.name)
		pastor, staff = (choices["items"][kind] for kind in ("Pastor or Other Minister", "Other Staff"))
		self.assertIn("Housing Allowance", pastor)
		self.assertNotIn("Housing Allowance", staff)
		self.assertNotIn("Medicare", staff)
		self.assertIn("Medicare", choices["items"]["by_hand"])
		self.assertFalse(choices["has_opted_out"])

	def test_only_items_of_the_list_and_only_a_calculated_employer(self):
		with self.assertRaisesRegex(frappe.ValidationError, "from the list"):
			preview_worker(self.get_values(regular_pay=[{"item": "Salary", "amount": 1}]))
		typed = make_employer("_Test Typed US Church", country="United States")
		with self.assertRaisesRegex(frappe.ValidationError, "full form"):
			add_worker(self.get_values(employer=typed.name, start_date=today()))

	def test_only_someone_who_may_add_workers_sees_or_adds(self):
		with self.set_user("Guest"):
			for method in (preview_worker, add_worker):
				with self.subTest(method.__name__), self.assertRaises(frappe.PermissionError):
					method(self.get_values())
