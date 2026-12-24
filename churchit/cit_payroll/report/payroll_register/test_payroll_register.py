# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

import json
from unittest.mock import patch

import frappe
from frappe.desk.query_report import export_query, run
from frappe.utils import formatdate
from frappe.utils.xlsxutils import read_xlsx_file_from_attached_file

from churchit.cit_foundations.church_access import set_user_church
from churchit.cit_payroll.access import EDITOR, READER
from churchit.tests.helpers import RollbackEachTest, ensure_user, force_single_church, make_two_churches
from churchit.tests.payroll_helpers import (
	INCOME_TAX,
	PENSION,
	WAGES,
	make_employer,
	make_run,
	make_worker,
	submit_run,
	type_amounts,
)

REPORT = "Payroll Register"


def pay(employer, payday, worker, *lines, run_type="Regular"):
	run = make_run(employer, payday, run_type)
	type_amounts(run, worker, *lines)
	submit_run(run)


def read(**filters):
	"""(labels of the columns, rows as {label: value}, the row of totals) as the report shows them."""
	result = run(REPORT, filters)
	labels = [column["label"] for column in result["columns"]]
	fields = [column["fieldname"] for column in result["columns"]]
	*rows, total = result["result"] or [None]
	rows = [{label: row.get(field) for label, field in zip(labels, fields, strict=True)} for row in rows]
	return labels, rows, dict(zip(labels, total or [], strict=False))


class TestPayrollRegister(RollbackEachTest):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		force_single_church()
		cls.employer = make_employer()
		cls.worker = make_worker(cls.employer, "_Test Register Zoe")

	def read(self, show="Payday", employer=None, **filters):
		return read(employer=(employer or self.employer).name, show=show, **filters)

	def test_each_payday_has_its_sums_and_a_column_for_each_item(self):
		pay(self.employer, "2026-01-30", self.worker, WAGES, INCOME_TAX, PENSION)
		pay(self.employer, "2026-02-27", self.worker, WAGES)
		frappe.db.set_value("Cit Pay Slip", {"payday": "2026-02-27"}, "check_number", "1042")

		labels, rows, total = self.read()

		self.assertEqual(
			labels,
			[
				*("Worker", "Payday", "Pay", "Withheld", "Take-Home Pay", "Church's Share", "Total Cost"),
				*("Wages", "Income Tax", "Pension", "Check Number"),
			],
		)
		february, january = rows
		self.assertEqual(
			[january[label] for label in labels[2:10]], [1000, 200, 800, 50, 1050, 1000, 200, 50]
		)
		self.assertEqual((february["Income Tax"], february["Check Number"]), (None, "1042"))
		self.assertEqual([total[label] for label in labels[2:10]], [2000, 200, 1800, 50, 2050, 2000, 200, 50])

	def test_an_opening_month_counts_in_its_own_quarter(self):
		pay(self.employer, "2026-03-31", self.worker, ("Wages", "Pay", 3000), run_type="Opening")
		pay(self.employer, "2026-04-30", self.worker, WAGES)

		quarters = [(row["Quarter"], row["Pay"]) for row in self.read("Quarter")[1]]

		self.assertEqual(quarters, [("Apr 2026 to Jun 2026", 1000), ("Jan 2026 to Mar 2026", 3000)])
		self.assertEqual([(row["Year"], row["Pay"]) for row in self.read("Year")[1]], [("2026", 4000)])

	def test_the_periods_follow_a_tax_year_that_starts_in_the_middle_of_a_month(self):
		employer = make_employer("_Test April Church", tax_year_starts_on="2020-04-06")
		worker = make_worker(employer, "_Test April Worker")
		for payday in ("2026-04-03", "2026-04-10", "2026-05-01"):
			pay(employer, payday, worker, WAGES)

		for show, expected in (
			("Month", [("2026-04-06", "2026-05-05", 2000), ("2026-03-06", "2026-04-05", 1000)]),
			("Quarter", [("2026-04-06", "2026-07-05", 2000), ("2026-01-06", "2026-04-05", 1000)]),
			("Year", [("2026-04-06", "2027-04-05", 2000), ("2025-04-06", "2026-04-05", 1000)]),
		):
			self.assertEqual(
				[(row[show], row["Pay"]) for row in self.read(show, employer)[1]],
				[(f"{formatdate(start)} to {formatdate(end)}", amount) for start, end, amount in expected],
			)

	def test_a_period_that_the_dates_cut_names_only_what_is_left_of_it(self):
		"""Else a part of the tax year looks like all of it."""
		employer = make_employer("_Test Later Church", tax_year_starts_on="2020-04-01")
		worker = make_worker(employer, "_Test Later Worker")
		for payday in ("2025-11-28", "2026-01-30", "2026-03-31", "2026-04-30"):
			pay(employer, payday, worker, WAGES)

		for show, start, end, expected in (
			("Year", "2025-04-01", "2026-03-31", [("Apr 2025 to Mar 2026", 3000)]),
			(
				"Year",
				"2026-01-01",
				"2026-12-31",
				[("Apr 2026 to Dec 2026", 1000), ("Jan 2026 to Mar 2026", 2000)],
			),
			("Quarter", "2026-03-01", "2026-03-31", [("March 2026", 1000)]),
			("Month", "2026-01-15", "2026-02-10", [("2026-01-15", "2026-01-31", 1000)]),
		):
			rows = self.read(show, employer, from_date=start, to_date=end)[1]
			expected = [
				(f"{formatdate(row[0])} to {formatdate(row[1])}", row[2]) if len(row) == 3 else row
				for row in expected
			]
			with self.subTest(show=show, start=start, end=end):
				self.assertEqual([(row[show], row["Pay"]) for row in rows], expected)

	def test_each_period_lists_its_workers_by_name(self):
		early = make_worker(self.employer, "_Test Register Anna")
		for payday, worker in (
			("2026-01-02", early),
			("2026-01-30", self.worker),
			("2026-02-27", self.worker),
		):
			pay(self.employer, payday, worker, WAGES, run_type="Correction")

		rows = [(row["Month"], row["Worker"]) for row in self.read("Month")[1]]

		self.assertEqual(
			rows,
			[
				("February 2026", self.worker.legal_name),
				("January 2026", early.legal_name),
				("January 2026", self.worker.legal_name),
			],
		)

	def test_the_items_of_the_most_pay_slips_come_first(self):
		"""Capitals make no second column. Names that differ in a hyphen stay apart, each with its own amounts."""
		pay(self.employer, "2026-01-30", self.worker, ("Bonus", "Pay", 5), WAGES, ("Plan 4-B", "Withheld", 3))
		pay(self.employer, "2026-02-27", self.worker, ("WAGES", "Pay", 1000), ("Plan 4 B", "Withheld", 4))
		pay(self.employer, "2026-03-31", self.worker, WAGES, ("Pension", "Withheld", 1), PENSION)

		labels, _rows, total = self.read()

		self.assertEqual(
			labels[7:-1],
			["Wages", "Bonus", "Pension (Withheld)", "Plan 4 B", "Plan 4-B", "Pension (Church's Share)"],
		)
		self.assertEqual([total[label] for label in labels[7:-1]], [3000, 5, 1, 4, 3, 50])

	def test_an_item_cannot_add_markup_to_the_page(self):
		pay(self.employer, "2026-01-30", self.worker, ('Gift "x" onclick="y" <b', "Pay", 5))

		self.assertEqual(self.read()[0][7], "Gift 'x' onclick='y' (b")

	def test_a_correction_joins_the_row_of_its_payday_and_a_canceled_run_leaves(self):
		pay(self.employer, "2026-01-30", self.worker, WAGES)
		pay(self.employer, "2026-01-30", self.worker, ("Wages", "Pay", -100), run_type="Correction")
		pay(self.employer, "2026-02-27", self.worker, WAGES)
		frappe.get_doc("Cit Pay Run", {"payday": "2026-02-27", "docstatus": 1}).cancel()

		self.assertEqual([row["Pay"] for row in self.read()[1]], [900])

	def test_a_branch_sees_only_its_own_pay(self):
		root, branch, _other = make_two_churches()
		self.addCleanup(frappe.clear_cache)
		for church, payday in ((root, "2026-01-30"), (branch, "2026-02-27")):
			employer = make_employer(f"_Test Employer {church}", church)
			pay(employer, payday, make_worker(employer, f"_Test Worker {church}"), WAGES)
		reader = ensure_user("_test_branch_payroll@example.com", "Branch", (READER,))
		set_user_church(reader, branch)

		days = {"from_date": "2026-01-01", "to_date": "2026-12-31", "show": "Month"}

		def read_ours(label, **filters):
			rows = read(**days, **filters)[1]
			return [row[label] for row in rows if row["Worker"].startswith("_Test Worker")]

		self.assertEqual(read_ours("Church"), [branch, root])
		self.assertEqual(read_ours("Month", church=root), ["January 2026"])

		frappe.set_user(reader)
		self.assertEqual([row["Month"] for row in read(**days)[1]], ["February 2026"])
		with self.assertRaises(frappe.PermissionError):
			read(church=root, **days)

	def test_only_an_editor_downloads_the_register_and_nobody_prints_it(self):
		"""Frappe keeps a copy of a report's PDF that a System Manager can read."""
		for role, can_export in ((READER, False), (EDITOR, True)):
			frappe.set_user(ensure_user(f"_test_{frappe.scrub(role)}@example.com", role, (role,)))
			self.assertEqual(bool(frappe.permissions.can_export("Cit Pay Run")), can_export, role)
			self.assertFalse(frappe.has_permission("Cit Pay Run", "print"), role)

	def test_the_spreadsheet_holds_the_rows_of_the_filters(self):
		make_worker(self.employer, "_Test Register Yusuf", WAGES)
		for payday in ("2026-01-30", "2026-02-27"):
			pay(self.employer, payday, self.worker, WAGES, INCOME_TAX)
		self.addCleanup(setattr, frappe.local, "form_dict", frappe.local.form_dict)
		self.addCleanup(setattr, frappe.local, "response", frappe.local.response)
		frappe.set_user(ensure_user("_test_church_payroll_editor@example.com", EDITOR, (EDITOR,)))

		def download(**filters):
			"""[worker, wages] of each row that the button downloads, and of the row of totals."""
			filters["employer"] = self.employer.name
			frappe.local.response = frappe._dict()
			frappe.local.form_dict = frappe._dict(
				report_name=REPORT,
				file_format_type="Excel",
				filters=json.dumps(filters),
				ignore_visible_idx=1,
			)
			export_query()
			sheet = read_xlsx_file_from_attached_file(fcontent=frappe.local.response["filecontent"])
			columns = [sheet[0].index("Worker"), sheet[0].index("Wages")]
			return [[row[column] for column in columns] for row in sheet[1:]]

		zoes_year = download(show="Year", worker=self.worker.name)
		self.assertEqual(zoes_year, [["_Test Register Zoe", 2000], ["Total", 2000]])
		january = download(show="Month", from_date="2026-01-01", to_date="2026-01-31")
		self.assertEqual(
			january, [["_Test Register Yusuf", 1000], ["_Test Register Zoe", 1000], ["Total", 2000]]
		)

	def test_a_slow_register_does_not_move_to_the_background(self):
		"""Frappe moves a report there for good once it takes over 15 seconds, and the register refuses to run there."""
		with patch("frappe.core.doctype.report.report.threading.Timer") as timer:
			run(REPORT, {})
		timer.assert_not_called()

	def test_no_job_makes_the_register(self):
		"""Frappe attaches what a job makes to the report, where a System Manager can open it."""
		job = frappe._dict(user="Administrator", lang_resolved=True)
		with (
			patch.object(frappe.local, "job", job, create=True),
			self.assertRaises(frappe.PermissionError),
		):
			run(REPORT, {})
