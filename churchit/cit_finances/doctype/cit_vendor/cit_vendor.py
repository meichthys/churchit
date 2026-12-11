# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

from frappe import _
from frappe.model.document import Document

from churchit.unique_names import get_church_name, refuse_a_second_with_this_name


class CitVendor(Document):
	"""Someone the church pays. Its name carries the church's abbreviation on a multi-church site."""

	def autoname(self):
		self.name = get_church_name(self, self.vendor_name)

	def validate(self):
		refuse_a_second_with_this_name(
			self, "vendor_name", _("There is already a vendor called {0}. Give this vendor another name.")
		)
