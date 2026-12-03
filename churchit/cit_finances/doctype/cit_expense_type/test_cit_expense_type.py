# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

import frappe
from frappe.desk.treeview import make_tree_args
from frappe.tests.utils import FrappeTestCase

from churchit.tests.helpers import ensure_root_church


class TestExpenseType(FrappeTestCase):
	def test_add_child_in_the_tree_view_files_the_type_under_its_parent(self):
		fund = frappe.get_doc(
			{"doctype": "Cit Fund", "fund": "_Test Expense Tree Fund", "church": ensure_root_church()}
		).insert(ignore_permissions=True)
		parent = frappe.get_doc(
			{"doctype": "Cit Expense Type", "type": "_Test Tree Facilities", "fund": fund.name, "is_group": 1}
		).insert(ignore_permissions=True)

		args = make_tree_args(
			doctype="Cit Expense Type",
			parent=parent.name,
			is_root="false",
			type="_Test Tree Repairs",
			fund=fund.name,
		)
		child = frappe.get_doc(args).insert(ignore_permissions=True)

		self.assertEqual(child.parent_expense_type, parent.name)
