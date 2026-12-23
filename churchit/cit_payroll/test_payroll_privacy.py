# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Who does what with pay. `tests/test_confidential.py` proves what pay shares with a Discipline Case."""

import json

import frappe
from frappe import client
from frappe.desk import query_report, reportview
from frappe.desk.form import assign_to
from frappe.desk.form.save import cancel, savedocs
from frappe.utils import today

from churchit.cit_foundations.church_access import set_include_branches, set_user_church
from churchit.cit_payroll.access import EDITOR, READER
from churchit.cit_payroll.doctype.cit_payroll_due_item.cit_payroll_due_item import (
	record_as_done,
	set_due_date,
)
from churchit.cit_payroll.due_items import get_money_owed
from churchit.cit_payroll.slip_window import get_new_run_values, get_pay_slip
from churchit.exports import download_template
from churchit.tests.helpers import (
	RollbackEachTest,
	ensure_user,
	force_single_church,
	make_person,
	make_two_churches,
)
from churchit.tests.payroll_helpers import (
	INCOME_TAX,
	PENSION,
	WAGES,
	get_slip,
	make_employer,
	make_run,
	make_worker,
	submit_run,
)

EMPLOYER, WORKER = "_Test Privacy Church", "_Test Privacy Zebedee"
RECORDS = (
	"Cit Pay Run",
	"Cit Pay Slip",
	"Cit Payroll Due Item",
	"Cit Payroll Employer",
	"Cit Payroll Worker",
)


class PayrollPrivacyTest(RollbackEachTest):
	def refuse_each(self, calls: dict, message: str = "") -> None:
		"""Assert that each of *calls* is refused to the current user."""
		for what, call in calls.items():
			with self.assertRaises(frappe.PermissionError, msg=f"{what} {message}"):
				call()


class TestWhoChangesPay(PayrollPrivacyTest):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		force_single_church()
		cls.employer = make_employer(EMPLOYER)
		cls.worker = make_worker(cls.employer, WORKER, WAGES, INCOME_TAX, PENSION)
		cls.pay_run = submit_run(make_run(cls.employer, "2026-10-30"))
		cls.draft = make_run(cls.employer, "2026-11-30")
		cls.slip = get_slip(cls.pay_run, cls.worker)
		cls.due_item = frappe.db.get_value("Cit Payroll Due Item", {"pay_run": cls.pay_run.name})
		cls.records = dict(
			zip(
				RECORDS,
				(cls.pay_run.name, cls.slip.name, cls.due_item, cls.employer.name, cls.worker.name),
				strict=True,
			)
		)
		cls.reader = ensure_user("_test_privacy_reader@example.com", "Reader", (READER,))
		cls.editor = ensure_user("_test_privacy_editor@example.com", "Editor", (EDITOR,))

	def tearDown(self):
		super().tearDown()
		frappe.local.form_dict = frappe._dict()
		frappe.local.response = frappe._dict(docs=[])

	def export(self, doctype: str) -> None:
		frappe.local.form_dict = frappe._dict(doctype=doctype, fields=["name"], file_format_type="CSV")
		reportview.export_query()

	def test_a_reader_reads_pay_and_changes_none(self):
		frappe.set_user(self.reader)
		for doctype, name in self.records.items():
			self.assertEqual(client.get(doctype, name)["name"], name)
			copy = {**frappe.get_doc(doctype, name).as_dict(), "name": None, "docstatus": 0}
			self.refuse_each(
				{
					"save": lambda: frappe.get_doc(doctype, name).save(),
					"change a value": lambda: client.set_value(doctype, name, "church", None),
					"add": lambda: client.insert(copy),
					"amend": lambda: client.insert({**copy, "amended_from": name}),
					"cancel": lambda: cancel(doctype, name),
					"delete": lambda: client.delete(doctype, name),
					"export": lambda: self.export(doctype),
					"export for an import": lambda: download_template(doctype, {doctype: ["name"]}, "all"),
					"import": lambda: frappe.has_permission(doctype, "import", throw=True),
				},
				doctype,
			)

	def test_a_reader_submits_no_run_and_records_no_payment(self):
		"""`test_slip_window` tries the windows of a run."""
		frappe.set_user(self.reader)
		self.refuse_each(
			{
				"submit": lambda: frappe.get_doc("Cit Pay Run", self.draft.name).submit(),
				"record a payment": lambda: record_as_done(self.due_item, today()),
				"set a due date": lambda: set_due_date(self.due_item, today()),
			}
		)

	def test_an_editor_changes_a_pay_slip_only_through_its_run(self):
		"""Not on its own, not through one of its lines, and no slip of their own making."""
		frappe.set_user(self.editor)
		slip, line = self.slip.as_dict(), self.slip.lines[0].name
		changed = json.dumps({**slip, "check_number": "7"}, default=str)
		new_line = {**slip["lines"][0], "name": None, "amount": 1}
		self.refuse_each(
			{
				"save": lambda: savedocs(changed, "Update"),
				"change a value": lambda: client.set_value("Cit Pay Slip", self.slip.name, "check_number", 7),
				"cancel": lambda: cancel("Cit Pay Slip", self.slip.name),
				"delete": lambda: client.delete("Cit Pay Slip", self.slip.name),
				"add a slip": lambda: client.insert({**slip, "name": None, "docstatus": 0}),
				"change a line": lambda: client.set_value("Cit Pay Slip Line", line, "amount", 1),
				"add a line": lambda: client.insert(new_line),
			}
		)
		with self.assertRaises(frappe.DoesNotExistError, msg="Frappe's answer without the right to the slip"):
			client.delete("Cit Pay Slip Line", line)

	def test_nobody_else_gets_pay_from_the_screens_of_payroll(self):
		"""Each checks its own permission, because it reads pay with a query of its own."""
		for role in ("System Manager", "Church Manager", "Church Finance"):
			frappe.set_user(ensure_user(f"_test_privacy_{frappe.scrub(role)}@example.com", role, (role,)))
			self.refuse_each(
				{
					"the window of a slip": lambda: get_pay_slip(self.pay_run.name, self.worker.name),
					"a new run": get_new_run_values,
					"the card": get_money_owed,
					"the register": lambda: query_report.run("Payroll Register"),
				},
				role,
			)


class TestWhatLeavesPayroll(PayrollPrivacyTest):
	"""The Expenses of a run and a task about a payment reach people who can't see pay."""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		force_single_church()
		cls.employer = make_employer(EMPLOYER)
		make_worker(cls.employer, WORKER, WAGES, INCOME_TAX, PENSION)
		cls.pay_run = submit_run(make_run(cls.employer, "2026-10-30"))

	def test_an_expense_of_a_run_names_nobody_and_shows_only_the_total(self):
		frappe.set_user(
			ensure_user("_test_privacy_finance@example.com", "Finance", ("Church Finance", "Church Staff"))
		)
		expenses = frappe.get_list("Cit Expense", filters={"pay_run": self.pay_run.name}, pluck="name")
		self.assertEqual(len(expenses), 2)
		for name in expenses:
			self.assertNotIn(WORKER, json.dumps(client.get("Cit Expense", name), default=str))

		(row, *_rest) = client.get_list(
			"Cit Expense", fields=["name", "pay_run.total_cost"], filters={"pay_run": self.pay_run.name}
		)
		self.assertNotIn("total_cost", row)

	def test_the_fund_shows_no_name_of_a_worker(self):
		fund = frappe.get_doc("Cit Fund", {"fund": f"{EMPLOYER} Fund"})
		self.assertTrue(fund.transactions)
		self.assertNotIn(WORKER, fund.as_json())

	def test_a_task_about_a_payment_tells_no_amount(self):
		"""A System Manager reads every ToDo, and the notification goes out by email too."""
		item = frappe.get_doc("Cit Payroll Due Item", {"pay_run": self.pay_run.name, "amount": 200})
		assignee = ensure_user("_test_privacy_assignee@example.com", "Assignee", (READER,))
		frappe.set_user(ensure_user("_test_privacy_editor@example.com", "Editor", (EDITOR,)))
		assign_to.add({"doctype": item.doctype, "name": item.name, "assign_to": [assignee]})

		frappe.set_user("Administrator")
		task = frappe.get_doc("ToDo", {"reference_name": item.name})
		notification = frappe.get_doc("Notification Log", {"document_name": item.name, "for_user": assignee})
		for told in (item.title, task.description, notification.subject, notification.email_content or ""):
			self.assertNotIn("200", told)
			self.assertNotIn(WORKER, told)


class TestPayOfSeveralChurches(PayrollPrivacyTest):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.root, cls.branch, _other = make_two_churches()
		cls.employers, cls.workers, cls.runs = {}, {}, {}
		for church, wages in ((cls.root, 1000), (cls.branch, 3000)):
			employer = make_employer(f"_Test Privacy {church}", church)
			cls.workers[church] = make_worker(
				employer, f"_Test Worker {church}", ("Wages", "Pay", wages), INCOME_TAX
			)
			cls.runs[church] = submit_run(make_run(employer, "2026-10-30"))
			cls.employers[church] = employer
		cls.main_editor, cls.branch_editor = (
			cls.make_editor(name, church) for name, church in (("main", cls.root), ("branch", cls.branch))
		)

	@classmethod
	def make_editor(cls, name: str, church: str) -> str:
		user = ensure_user(f"_test_privacy_{name}@example.com", name.title(), (EDITOR,))
		make_person("_Test Privacy", name.title(), church=church, user=user)
		set_user_church(user, church)
		return user

	def get_churches(self) -> dict[str, set[str]]:
		"""The churches whose pay the current user finds: in each list, and in the register."""
		found = {doctype: set(frappe.get_list(doctype, pluck="church")) for doctype in RECORDS}
		rows = query_report.run("Payroll Register", {})["result"]
		found["Payroll Register"] = {row["church"] for row in rows if isinstance(row, dict)}
		return found

	def test_an_editor_of_a_branch_reaches_only_the_pay_of_the_branch(self):
		frappe.set_user(self.branch_editor)
		for where, churches in self.get_churches().items():
			self.assertEqual(churches, {self.branch}, where)
		self.assertEqual(get_money_owed()["value"], 200)

		run, worker, employer = (
			records[self.root].name for records in (self.runs, self.workers, self.employers)
		)
		self.refuse_each(
			{
				"the window of a slip": lambda: get_pay_slip(run, worker),
				"a new run": lambda: get_new_run_values(employer),
				"a run for the employer": lambda: client.insert(
					{"doctype": "Cit Pay Run", "employer": employer, "payday": "2026-11-30"}
				),
				"cancel": lambda: cancel("Cit Pay Run", run),
			}
		)

	def test_an_editor_of_the_main_church_also_reaches_the_pay_of_the_branches(self):
		"""Once their branches are included, as for every other record."""
		frappe.set_user(self.main_editor)
		set_include_branches(True)
		for where, churches in self.get_churches().items():
			self.assertLessEqual({self.root, self.branch}, churches, where)
		slip = get_pay_slip(self.runs[self.branch].name, self.workers[self.branch].name)
		self.assertEqual(slip["gross_pay"], 3000)
