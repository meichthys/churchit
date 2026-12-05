# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

from contextlib import contextmanager
from unittest.mock import patch

import frappe
from frappe.exceptions import ValidationError
from frappe.handler import run_doc_method
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, add_years, getdate, nowdate

from churchit.cit_finances.doctype.cit_budget.cit_budget import (
	get_comparison_window,
	get_current_budget,
	get_window_scale,
)
from churchit.cit_finances.report.budget_vs_actual.budget_vs_actual import execute as budget_vs_actual
from churchit.tests.helpers import (
	RollbackEachTest,
	ensure_root_church,
	ensure_user,
	force_single_church,
	make_branch,
	set_multi_church,
)


def _ensure(doctype, filters, values):
	name = frappe.db.exists(doctype, filters)
	if name:
		return name
	doc = frappe.get_doc({"doctype": doctype, **values}).insert(ignore_permissions=True)
	# Expense Type is a tree doctype; inserting one commits internally and drops
	# the test's rollback savepoint. Only true the first time this fixture is
	# created, so only commit (and accept the loss of rollback protection) then.
	frappe.db.commit()
	return doc.name


class TestChurchBudget(FrappeTestCase):
	def setUp(self):
		# Expense Type is a tree doctype whose inserts commit, so keep the fund and
		# types as persistent fixtures and clear their expenses before each test.
		self.fund = _ensure("Cit Fund", {"fund": "_Test Budget Fund"}, {"fund": "_Test Budget Fund"})
		self.group_type = _ensure(
			"Cit Expense Type",
			{"type": "_Test Budget Group"},
			{"type": "_Test Budget Group", "fund": self.fund, "is_group": 1},
		)
		self.child_type = _ensure(
			"Cit Expense Type",
			{"type": "_Test Budget Child"},
			{"type": "_Test Budget Child", "fund": self.fund, "parent_expense_type": self.group_type},
		)
		self.other_type = _ensure(
			"Cit Expense Type",
			{"type": "_Test Budget Other"},
			{"type": "_Test Budget Other", "fund": self.fund},
		)
		for expense_type in (self.group_type, self.child_type, self.other_type):
			frappe.db.delete("Cit Expense", {"type": expense_type})
		fund = frappe.get_doc("Cit Fund", self.fund)
		fund.transactions = []
		fund.save(ignore_permissions=True)
		self.budgets = []

	def tearDown(self):
		# Budgets this test created may have outlived the per-test rollback (see
		# _ensure), so delete them by name explicitly rather than rely on it.
		# Never delete unscoped: this site's real Budget data lives in this table too.
		if self.budgets:
			frappe.db.delete("Cit Budget Line", {"parent": ("in", self.budgets)})
			frappe.db.delete("Cit Budget", {"name": ("in", self.budgets)})
			frappe.db.commit()

	def _make_budget(self, start, end, lines=None):
		budget = frappe.get_doc({"doctype": "Cit Budget", "start_date": start, "end_date": end})
		for expense_type, amount in lines or []:
			budget.append("lines", {"expense_type": expense_type, "budgeted_amount": amount})
		budget = budget.insert(ignore_permissions=True)
		self.budgets.append(budget.name)
		return budget

	def _make_expense(self, expense_type, amount, date=None, submit=True):
		expense = frappe.get_doc(
			{
				"doctype": "Cit Expense",
				"title": "Test Budget Expense",
				"amount": amount,
				"type": expense_type,
				"date": date or nowdate(),
			}
		).insert(ignore_permissions=True)
		if submit:
			expense.submit()
		return expense

	def test_total_is_sum_of_lines(self):
		budget = self._make_budget(
			"2020-01-01", "2020-12-31", [(self.child_type, 400), (self.other_type, 600)]
		)
		self.assertEqual(budget.budgeted_amount, 1000)

	def test_end_date_before_start_date_is_rejected(self):
		with self.assertRaises(ValidationError):
			self._make_budget("2020-12-31", "2020-01-01")

	def test_duplicate_expense_type_is_rejected(self):
		with self.assertRaises(ValidationError):
			self._make_budget("2021-01-01", "2021-12-31", [(self.other_type, 100), (self.other_type, 200)])

	def test_actual_rolls_child_expense_types_into_the_group(self):
		self._make_expense(self.child_type, 250)
		budget = self._make_budget(
			add_days(nowdate(), -30), add_days(nowdate(), 30), [(self.group_type, 1000)]
		)
		row = budget.get_progress()["rows"][0]
		self.assertEqual(row["actual"], 250)
		self.assertEqual(row["variance"], 750)
		self.assertEqual(row["status"], "Under Budget")

	def test_draft_expenses_are_pending_not_actual(self):
		self._make_expense(self.other_type, 75, submit=False)
		budget = self._make_budget(
			add_days(nowdate(), -30), add_days(nowdate(), 30), [(self.other_type, 100)]
		)
		row = budget.get_progress()["rows"][0]
		self.assertEqual(row["actual"], 0)
		self.assertEqual(row["pending"], 75)

	def test_status_flags_overspending(self):
		self._make_expense(self.other_type, 150)
		budget = self._make_budget(
			add_days(nowdate(), -30), add_days(nowdate(), 30), [(self.other_type, 100)]
		)
		row = budget.get_progress()["rows"][0]
		self.assertEqual(row["status"], "Over Budget")
		self.assertEqual(row["pct"], 150)

	def test_expenses_outside_the_period_are_excluded(self):
		self._make_expense(self.other_type, 500, date=add_days(nowdate(), -90))
		budget = self._make_budget(
			add_days(nowdate(), -30), add_days(nowdate(), 30), [(self.other_type, 100)]
		)
		self.assertEqual(budget.get_progress()["rows"][0]["actual"], 0)

	def test_same_period_last_year_comparison_uses_prior_year_expenses(self):
		self._make_expense(self.other_type, 300, date=add_years(nowdate(), -1))
		budget = self._make_budget(
			add_days(nowdate(), -30), add_days(nowdate(), 30), [(self.other_type, 1000)]
		)
		row = budget.get_progress("Same Period Last Year")["rows"][0]
		self.assertEqual(row["comparison_actual"], 300)
		# The window is the same length as the period, so the budget is not scaled down.
		self.assertEqual(row["comparison_budget"], 1000)

	def test_progress_counts_the_saved_budget_and_hands_the_form_its_copy_back(self):
		"""The form calls it on refresh with its own copy, which may hold unsaved edits."""
		budget = self._make_budget(
			add_days(nowdate(), -30), add_days(nowdate(), 30), [(self.other_type, 100)]
		)
		copy = budget.as_dict()
		copy.notes = "_Test unsaved"
		copy.lines[0].budgeted_amount = 999
		response = frappe._dict(docs=[])

		with (
			patch.object(frappe.local, "request", frappe._dict(method="POST"), create=True),
			patch.object(frappe.local, "response", response),
		):
			run_doc_method("get_progress", docs=frappe.as_json(copy))

		self.assertEqual(response.message["rows"][0]["budgeted"], 100)
		self.assertEqual(response.docs[0].notes, "_Test unsaved")

	def test_current_budget_prefers_the_budget_covering_today(self):
		with self._other_budgets_hidden():
			self._make_budget(add_years(nowdate(), -3), add_years(nowdate(), -2))
			current = self._make_budget(add_days(nowdate(), -1), add_days(nowdate(), 1))
			self.assertEqual(get_current_budget(), current.name)

	def test_current_budget_falls_back_to_the_latest_budget(self):
		with self._other_budgets_hidden():
			self._make_budget(add_years(nowdate(), -3), add_years(nowdate(), -2))
			latest = self._make_budget(add_years(nowdate(), -2), add_years(nowdate(), -1))
			self.assertEqual(get_current_budget(), latest.name)

	def test_a_portal_member_cannot_get_the_current_budget(self):
		member = ensure_user("_test_budget_member@example.com", "_Test Budget Member")
		finance = ensure_user("_test_budget_finance@example.com", "_Test Finance", roles=("Church Finance",))
		with self._other_budgets_hidden():
			current = self._make_budget(add_days(nowdate(), -1), add_days(nowdate(), 1))
			try:
				frappe.set_user(member)
				with self.assertRaises(frappe.PermissionError):
					get_current_budget()

				frappe.set_user(finance)
				self.assertEqual(get_current_budget(), current.name)
				message = budget_vs_actual(frappe._dict())[2]
				self.assertNotIn("No budget found", message)
			finally:
				frappe.set_user("Administrator")

	@contextmanager
	def _other_budgets_hidden(self):
		"""get_current_budget() has no fixture scoping, so these tests need a Budget
		table with only their own rows. A savepoint hides real Budgets for the
		test body and restores them after, instead of deleting them outright."""
		frappe.db.savepoint("test_current_budget")
		try:
			frappe.db.delete("Cit Budget")
			yield
		finally:
			frappe.db.rollback(save_point="test_current_budget")

	def test_window_scale_prorates_a_short_window_against_a_year(self):
		start, end = getdate("2026-01-01"), getdate("2026-12-31")
		window = (getdate("2026-01-01"), getdate("2026-01-31"))
		self.assertAlmostEqual(get_window_scale(window, start, end), 31 / 365)

	def test_last_quarter_window_is_the_previous_calendar_quarter(self):
		start, end = getdate("2026-01-01"), getdate("2026-12-31")
		window = get_comparison_window(start, end, "Last Quarter")
		quarter_start, quarter_end = window
		self.assertEqual(quarter_start.month % 3, 1)
		self.assertEqual(quarter_end.month % 3, 0)
		self.assertLess(quarter_end, getdate(nowdate()))

	def test_no_comparison_window_without_a_selection(self):
		self.assertIsNone(get_comparison_window(getdate("2026-01-01"), getdate("2026-12-31"), None))


class TestChurchBudgetName(RollbackEachTest):
	"""A budget is named after its church and period, so churches can budget the same dates."""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		ensure_root_church()
		set_multi_church(True)
		cls.branch_a = make_branch("_Test Budget Branch A", "TBNA")
		cls.branch_b = make_branch("_Test Budget Branch B", "TBNB")
		cls.addClassCleanup(frappe.clear_cache)

	def make_budget(self, **values):
		return frappe.get_doc(
			{"doctype": "Cit Budget", "start_date": "2034-01-01", "end_date": "2034-12-31", **values}
		).insert(ignore_permissions=True)

	def test_two_churches_can_budget_the_same_period(self):
		self.assertEqual(
			[self.make_budget(church=church).name for church in (self.branch_a, self.branch_b)],
			["BUDGET TBNA 2034-01-01 to 2034-12-31", "BUDGET TBNB 2034-01-01 to 2034-12-31"],
		)

	def test_a_budget_saved_with_no_church_is_named_after_the_church_it_takes(self):
		"""Frappe names a record before ensure_church fills its church."""
		budget = self.make_budget()
		abbreviation = frappe.db.get_value("Cit Church", budget.church, "abbreviation")
		self.assertEqual(budget.name, f"BUDGET {abbreviation} 2034-01-01 to 2034-12-31")

	def test_a_single_church_budget_is_named_after_its_period_alone(self):
		"""A user's default church can fill the hidden field on a single-church site."""
		force_single_church()
		budget = self.make_budget(church=self.branch_a)
		self.assertEqual(budget.church, self.branch_a)
		self.assertEqual(budget.name, "BUDGET 2034-01-01 to 2034-12-31")
