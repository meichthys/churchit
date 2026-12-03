# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

from frappe.utils.nestedset import NestedSet


class CitExpenseType(NestedSet):
	def before_insert(self):
		# The tree view's Add Child names the parent after the doctype, not after nsm_parent_field.
		self.parent_expense_type = self.parent_expense_type or self.get("parent_cit_expense_type")
