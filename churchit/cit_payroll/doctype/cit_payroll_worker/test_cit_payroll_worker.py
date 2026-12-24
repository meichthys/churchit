# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

import frappe
from frappe.utils import getdate

from churchit.cit_payroll.doctype.cit_payroll_worker.cit_payroll_worker import get_name_and_address
from churchit.cit_people.merge import merge_people
from churchit.cit_people.privacy import anonymize_person
from churchit.cit_people.test_merge import make_family
from churchit.tests.helpers import (
	RollbackEachTest,
	ensure,
	ensure_user,
	force_single_church,
	make_address,
	make_person,
	make_two_churches,
	set_private_people,
)
from churchit.tests.payroll_helpers import INCOME_TAX, WAGES, make_employer, make_worker

WORKER = "Cit Payroll Worker"
TREASURER_ROLES = ("Church Staff", "Church Payroll Editor")


def home(title, **values):
	"""A row of the addresses table of a person or a family."""
	address = make_address(title, **values).name
	return {"address": address, "address_type": ensure("Cit Address Type", {"type": "Home"})}


def save_as_form(worker):
	"""Save *worker* the way its form does, with every date as text."""
	return frappe.get_doc(frappe.parse_json(worker.as_json())).save(ignore_permissions=True)


class TestPayrollWorker(RollbackEachTest):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		force_single_church()
		cls.employer = make_employer()

	def test_only_the_ending_of_a_tax_id_is_kept(self):
		self.assertRaisesRegex(
			frappe.ValidationError, "only the last 4", make_worker, self.employer, tax_id_ending="123-45-6789"
		)
		self.assertEqual(make_worker(self.employer, tax_id_ending=" 67-89 ").tax_id_ending, "6789")

	def test_an_end_before_the_start_is_refused_only_when_a_date_changes(self):
		"""A wrong date from before stays in nobody's way."""
		worker = make_worker(self.employer)
		worker.end_date = "2024-12-31"
		self.assertRaisesRegex(frappe.ValidationError, "End Date cannot be before", save_as_form, worker)

		worker.reload()
		worker.db_set("end_date", "2024-12-31")
		worker.city = "Antioch"
		self.assertEqual(save_as_form(worker).city, "Antioch")

	def test_two_rows_for_one_line_from_one_day_are_refused(self):
		"""Nobody could tell which of the two amounts counts."""
		self.assertRaisesRegex(
			frappe.ValidationError,
			"two rows for",
			make_worker,
			self.employer,
			"_Test Worker",
			WAGES,
			("  wages ", "Pay", 1100),
		)

	def test_only_a_changed_row_is_marked_as_checked(self):
		worker = make_worker(self.employer, "_Test Worker", WAGES, INCOME_TAX)
		for row in worker.regular_pay:
			row.db_set("checked_on", "2025-01-01")

		worker.reload()
		worker.regular_pay[1].amount = 210
		wages, income_tax = save_as_form(worker).regular_pay

		self.assertEqual(getdate(wages.checked_on), getdate("2025-01-01"))
		self.assertEqual(getdate(income_tax.checked_on), getdate())

	def test_the_form_knows_which_rows_count_today(self):
		"""It grays the row that a raise replaced, and the raise that somebody typed ahead."""
		worker = make_worker(self.employer, "_Test Worker", WAGES)
		for amount, from_date in ((1100, "2025-06-01"), (1200, "2099-01-01")):
			row = {"item": "Wages", "kind": "Pay", "amount": amount, "from_date": from_date}
			worker.append("regular_pay", row)
		worker.save(ignore_permissions=True)

		worker.run_method("onload")

		self.assertEqual(worker.get_onload("rows_counting_today"), [worker.regular_pay[1].name])

	def test_a_worker_keeps_the_name_when_the_person_is_merged_or_anonymized(self):
		"""A tax record must keep the name that is on the tax papers."""
		person = make_person("_Test Paid", "Person")
		worker = make_worker(self.employer, person.full_name)

		kept = make_person("_Test Kept", "Person")
		merge_people(kept.name, person.name)
		self.assertFalse(frappe.db.exists("Cit Person", person.name))
		self.assertEqual(worker.reload().legal_name, "_Test Paid Person")

		worker.db_set("legal_name", kept.full_name)
		anonymize_person(kept.name)
		self.assertEqual(kept.reload().first_name, "Anonymized")
		self.assertEqual(worker.reload().legal_name, "_Test Kept Person")


class TestCopyFromAPerson(RollbackEachTest):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		force_single_church()
		cls.treasurer = ensure_user("_test_payroll_copy@example.com", "Treasurer", TREASURER_ROLES)

	def test_it_gives_the_full_name_and_the_own_address_and_saves_nothing(self):
		person = make_person(
			"_Test Aquila",
			"Pontus",
			middle_name="Rufus",
			nickname="Quil",
			addresses=[home("_Test Aquila", address_line2="Unit 4", state="Arizona", pincode="85201")],
		)
		make_family("_Test Pontus", person, addresses=[home("_Test Pontus", city="Corinth")])
		workers = frappe.db.count(WORKER)

		frappe.set_user(self.treasurer)
		values = get_name_and_address(person.name)

		self.assertEqual(
			values,
			{
				"legal_name": "_Test Aquila Rufus Pontus",
				"address_line_1": "1 Main St",
				"address_line_2": "Unit 4",
				"city": "Springfield",
				"state": "Arizona",
				"postal_code": "85201",
				"country": "United States",
			},
		)
		self.assertEqual(frappe.db.count(WORKER), workers)

	def test_a_person_without_an_address_gives_the_one_of_their_family(self):
		person = make_person("_Test Priscilla", "Pontus")
		values = get_name_and_address(person.name)
		self.assertIsNone(values["city"], "no line of another person's address stays in the form")
		self.assertNotIn("country", values, "the form keeps the country of the church")

		make_family("_Test Pontus", person, addresses=[home("_Test Pontus", city="Corinth")])

		frappe.set_user(self.treasurer)
		self.assertEqual(get_name_and_address(person.name)["city"], "Corinth")

	def test_a_user_who_only_reads_pay_is_refused(self):
		person = make_person("_Test Priscilla", "Pontus").name
		frappe.set_user(
			ensure_user("_test_payroll_reader@example.com", "Reader", ("Church Staff", "Church Payroll"))
		)

		self.assertRaises(frappe.PermissionError, get_name_and_address, person)


class TestWorkersOfTwoChurches(RollbackEachTest):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		_root, cls.branch_a, cls.branch_b = make_two_churches()
		cls.treasurer_a = ensure_user("_test_payroll_branch_a@example.com", "Branch A", TREASURER_ROLES)
		make_person("Branch A", "_Test Payroll", church=cls.branch_a, user=cls.treasurer_a)

	def test_a_worker_never_joins_another_churchs_employer(self):
		theirs = make_employer("_Test Their Church", self.branch_b)
		worker = frappe.get_doc(
			{
				"doctype": WORKER,
				"legal_name": "_Test Worker",
				"employer": theirs.name,
				"pay_frequency": "Monthly",
				"start_date": "2025-01-01",
			}
		)

		frappe.set_user(self.treasurer_a)
		self.assertRaises(frappe.PermissionError, worker.insert)

	def test_a_line_never_comes_from_another_churchs_fund(self):
		"""Else the draft names their fund, and the run can't be submitted."""
		theirs = make_employer("_Test Their Church", self.branch_b)
		worker = make_worker(make_employer("_Test My Church", self.branch_a), "_Test Worker", WAGES)
		worker.regular_pay[0].expense_type = theirs.pay_expense_type
		with self.assertRaisesRegex(frappe.PermissionError, "belongs to another church"):
			worker.save(ignore_permissions=True)

	def test_a_person_of_a_private_church_is_not_copied(self):
		"""Without Keep People and Families Private, every church reads the whole directory."""
		set_private_people(True)
		person = make_person("_Test Priscilla", "Pontus", church=self.branch_b).name

		frappe.set_user(self.treasurer_a)
		self.assertRaises(frappe.PermissionError, get_name_and_address, person)
