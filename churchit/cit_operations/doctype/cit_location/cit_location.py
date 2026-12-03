# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

import frappe
from frappe.utils.nestedset import NestedSet


class CitLocation(NestedSet):
	def before_insert(self):
		# The tree view's Add Child names the parent after the doctype, not after nsm_parent_field. Under
		# the tree's root it names the root's label, All Locations, and the location goes at the top.
		if not self.get("is_root"):
			self.parent_location = self.parent_location or self.get("parent_cit_location")

	def before_save(self):
		if not self.address and self.parent_location:
			self.address = frappe.db.get_value(self.doctype, self.parent_location, "address")
