# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.model.naming import make_autoname
from frappe.utils import getdate

from churchit.cit_payroll.lines import CHURCH_SHARE, PAY, WITHHELD, get_sum, round_amount
from churchit.cit_payroll.posting import refuse_another_churches_funds
from churchit.cit_payroll.year_totals import get_year_lines


class CitPaySlip(Document):
	"""What one worker is paid on one payday. Only its pay run saves, submits and cancels it."""

	def autoname(self):
		self.name = make_autoname(f"SLIP-{getdate(self.payday).year}-.#####")

	def validate(self):
		self.refuse_a_change_outside_the_run()
		if getdate(self.period_to) < getdate(self.period_from):
			frappe.throw(_("Pay Period To cannot be before Pay Period From."))
		refuse_another_churches_funds(self, (line.expense_type for line in self.lines))
		self.set_totals()

	def before_cancel(self):
		self.refuse_a_change_outside_the_run()

	def before_update_after_submit(self):
		self.refuse_a_change_outside_the_run()

	def refuse_a_change_outside_the_run(self):
		if not self.flags.from_pay_run:
			frappe.throw(_("Open the pay run to change a pay slip."), frappe.PermissionError)

	@property
	def is_by_hand(self) -> bool:
		"""True when the treasurer typed on this slip, added the worker or skipped them."""
		by_hand = self.is_added or self.is_period_typed or self.no_regular_pay
		return bool(by_hand) or any(line.is_typed for line in self.lines)

	def set_totals(self):
		"""Round the lines and add them up. Nothing else sets these fields, so they always match the lines."""
		for line in self.lines:
			line.amount = round_amount(line.amount)
		self.gross_pay = get_sum(self.lines, PAY)
		self.withheld = get_sum(self.lines, WITHHELD)
		self.take_home_pay = round_amount(self.gross_pay - self.withheld)
		self.church_share = get_sum(self.lines, CHURCH_SHARE)

	def get_year_lines(self) -> list[frappe._dict]:
		"""The items with the amounts of this payday and of the year so far, for the print."""
		return get_year_lines(self)
