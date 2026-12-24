# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

import frappe
from frappe.model.document import Document

from churchit.cit_foundations.church_access import has_every_church, refuse_changing_shared_settings


class CitPayrollSettings(Document):
	"""Where the yearly tax rates of every church on the site come from."""

	def onload(self):
		self.set_onload("has_every_church", has_every_church(frappe.session.user))

	def validate(self):
		refuse_changing_shared_settings(self)
