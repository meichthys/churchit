# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

import json
from datetime import date

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import getdate


class CitTaxTable(Document):
	"""One country's rates between two dates. The country's pack reads them, and the core never looks inside."""

	def validate(self):
		if getdate(self.to_date) < getdate(self.from_date):
			frappe.throw(_("To Date cannot be before From Date."))


def get_rates(country: str, payday: date) -> dict | None:
	"""The rates of *country* that count on *payday*: the highest revision, or None when no table covers the day."""
	# church-scope: tax tables are the same for every church
	rates = frappe.db.get_value(
		"Cit Tax Table",
		{"country": country, "from_date": ("<=", payday), "to_date": (">=", payday)},
		"rates",
		order_by="revision desc, creation desc",
	)
	return json.loads(rates) if rates else None
