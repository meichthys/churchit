# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.query_builder.functions import Coalesce, Sum
from frappe.utils import flt

from churchit.church_scope import refuse_another_churches_record
from churchit.cit_finances.doctype.cit_collection.cit_collection import warn_of_unlikely_date
from churchit.cit_finances.doctype.cit_fund.cit_fund import (
	add_transaction,
	remove_transactions,
	show_fund_change,
	warn_of_negative_balance,
)


class CitExpense(Document):
	def validate(self):
		self.refuse_payroll_by_hand()
		# A negative expense would add money to the fund. Only a pay run that takes pay back does that.
		if flt(self.amount) <= 0 and not self.flags.from_pay_run:
			frappe.throw(_("Enter the amount paid. To undo an expense, cancel it."))
		if self.type:
			self.associated_fund = frappe.db.get_value("Cit Expense Type", self.type, "fund")
		# An Expense Type is shared by every church, so the fund it names may not be.
		refuse_another_churches_record(self, "Cit Fund", self.associated_fund)
		self._warn_if_fund_would_go_negative()
		warn_of_unlikely_date(self)

	def refuse_payroll_by_hand(self):
		"""Refuse a hand-made copy of an expense that a pay run made, so one payday leaves the funds once."""
		is_payroll = self.pay_run or (
			self.amended_from and frappe.db.get_value("Cit Expense", self.amended_from, "pay_run")
		)
		if is_payroll and not self.flags.from_pay_run:
			frappe.throw(_("This expense comes from payroll. Amend the pay run instead."))

	def _warn_if_fund_would_go_negative(self):
		if self.docstatus != 0 or not self.associated_fund or not self.amount or self.flags.from_pay_run:
			return
		warn_of_negative_balance(
			self.associated_fund,
			_("Submitting this expense will reduce the {0} fund balance to {1}."),
			-self.amount,
		)

	def on_trash(self):
		# A submitted Expense is still reducing its Fund balance, so it has to be
		# cancelled first. A draft never touched the balance.
		if self.docstatus == 1:
			frappe.throw(_("Cancel this expense before you delete it."))

	def before_cancel(self):
		if self.pay_run and not self.flags.from_pay_run:
			frappe.throw(_("This expense comes from payroll. Cancel the pay run to put its money back."))

	def on_cancel(self):
		for fund_name in remove_transactions("Cit Expense", self.name):
			self.show_fund_change(fund_name, _("{0} fund increased by {1}"))

		if self.ministry:
			_update_ministry_total(self.ministry)

		self.move_alms_requests(self.name, "Distributed", "Approved")

	def move_alms_requests(self, expense: str, from_status: str, to_status: str):
		"""Link the Alms Requests that *expense* paid to this expense, and set a *from_status* one to *to_status*.

		A cancel keeps the link, so the amended copy takes the requests over and Create Expense does not
		pay them a second time.
		"""
		# church-scope: the requests that this expense, or the expense it amends, paid
		for request in frappe.get_all(
			"Cit Alms Request", {"associated_expense": expense}, ["name", "status"]
		):
			values = {"associated_expense": self.name}
			if request.status == from_status:
				values["status"] = to_status
			frappe.db.set_value("Cit Alms Request", request.name, values)

	def on_submit(self):
		fund_name = self.associated_fund

		if not fund_name:
			frappe.throw(_("The Expense Type {0} has no fund. Set its Fund first.").format(self.type))

		add_transaction(fund_name, -self.amount, "Cit Expense", self.name, self.date, notes=self.notes)
		self.show_fund_change(fund_name, _("{0} fund decreased by {1}"))
		if not self.flags.from_pay_run:
			warn_of_negative_balance(fund_name, _("The {0} fund balance is now {1}."))

		if self.ministry:
			_update_ministry_total(self.ministry)

		if self.amended_from:
			self.move_alms_requests(self.amended_from, "Approved", "Distributed")

	def show_fund_change(self, fund_name: str, message: str):
		"""Tell the user what the fund lost or got back. A pay run says it itself, for all its expenses together."""
		if not self.flags.from_pay_run:
			show_fund_change(fund_name, message, self.amount)


def _update_ministry_total(ministry_name):
	# church-scope: every expense booked against this ministry. A ministry shared with
	# every church holds the joint figure on purpose; per-church spending comes from
	# the Expense rows, which each keep their own church.
	CitExpense = frappe.qb.DocType("Cit Expense")
	total = (
		frappe.qb.from_(CitExpense)
		.select(Coalesce(Sum(CitExpense.amount), 0))
		.where((CitExpense.ministry == ministry_name) & (CitExpense.docstatus == 1))
		.run()[0][0]
	)
	frappe.db.set_value("Cit Ministry", ministry_name, "total_expenses", total)
