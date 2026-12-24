# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

import json
from datetime import date

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import getdate

from churchit.cit_payroll import tax_tables


class CitTaxTable(Document):
	"""One country's rates between two dates. The country's pack reads them, and the core never looks inside."""

	def onload(self):
		"""The numbers of this table beside the ones of the table that it took over from."""
		tax_rates = tax_tables.get_tax_rates().get(self.country)
		if not tax_rates:
			return
		before = tax_tables.get_table_before(self)
		title, rates = (before and frappe.db.get_value(self.doctype, before, ["title", "rates"])) or (
			None,
			None,
		)
		self.set_onload("title_before", title)
		self.set_onload(
			"numbers",
			tax_tables.get_numbers_beside(tax_rates, json.loads(self.rates), rates and json.loads(rates)),
		)

	def validate(self):
		if getdate(self.to_date) < getdate(self.from_date):
			frappe.throw(_("To Date cannot be before From Date."))


def get_table(country: str, payday: date) -> frappe._dict | None:
	"""The `name`, `title`, `from_date` and `rates` of *country*'s table for *payday*: the highest revision, then the newest one.
	None when no table covers the day."""
	# church-scope: tax tables are the same for every church
	table = frappe.db.get_value(
		"Cit Tax Table",
		{"country": country, "from_date": ("<=", payday), "to_date": (">=", payday)},
		["name", "title", "from_date", "rates"],
		order_by="revision desc, creation desc",
		as_dict=True,
	)
	if table:
		table.rates = json.loads(table.rates)
	return table
