# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

import frappe
from frappe import _
from frappe.model.document import Document

from churchit.cit_finances.doctype.cit_giving_settings.cit_giving_settings import get_currency
from churchit.cit_payroll.due_items import update_open_items
from churchit.cit_payroll.packs import CALCULATE, get_pack_class
from churchit.cit_payroll.posting import refuse_another_churches_funds
from churchit.unique_names import refuse_a_second_with_this_name


class CitPayrollEmployer(Document):
	"""The church as an employer: its country, who works out the tax, and the expense types that pay comes from."""

	def validate(self):
		refuse_a_second_with_this_name(self, "legal_name", _("There is already an employer called {0}."))
		self.refuse_another_church_for_its_workers()
		self.refuse_a_country_without_a_pack()
		refuse_another_churches_funds(self, (self.pay_expense_type, self.share_expense_type))

	def on_update(self):
		if before := self.get_doc_before_save():
			update_open_items(self, before)

	def refuse_another_church_for_its_workers(self):
		"""The workers, runs and slips took their church from this employer, so it stays where they are."""
		if self.is_new() or not self.has_value_changed("church") or not self.get_doc_before_save().church:
			return
		if frappe.db.exists("Cit Payroll Worker", {"employer": self.name}):
			frappe.throw(
				_(
					"This employer has workers, so its church can't change. Add an employer for the other church."
				)
			)

	def refuse_a_country_without_a_pack(self):
		"""Calculate needs a pack for the country, in the currency of this site's funds."""
		if self.calculation != CALCULATE:
			return
		pack_class = get_pack_class(self.country)
		if not pack_class:
			frappe.throw(
				_("Churchit can't work out the tax for {0}. Choose Record Only.").format(_(self.country))
			)
		if pack_class.currency and pack_class.currency != get_currency():
			frappe.throw(
				_(
					"Churchit works out the tax for {0} in {1}, but your funds are in {2}. Choose Record Only."
				).format(_(self.country), pack_class.currency, get_currency())
			)
