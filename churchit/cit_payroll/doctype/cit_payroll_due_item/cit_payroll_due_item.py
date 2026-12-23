# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import getdate

from churchit.church_scope import refuse_another_churches_parent
from churchit.cit_payroll.lines import clean_text


class CitPayrollDueItem(Document):
	"""One payment to make or one form to file. A draft is to do, a submitted one is done."""

	def validate(self):
		refuse_another_churches_parent(
			self, "employer", _("{0} belongs to another church, so only that church can record its payments.")
		)

	def before_submit(self):
		if not self.done_on:
			frappe.throw(_("Type the day you paid or filed it first."))
		if getdate(self.done_on) > getdate():
			frappe.throw(_("Record it on the day you pay or file it, not before."))

	def before_discard(self):
		frappe.throw(_("This is still to pay or to file, so it stays on the list."))

	def on_cancel(self):
		self.put_back_on_the_list()

	def put_back_on_the_list(self):
		"""What was recorded by mistake is still to do, so a new open item takes the place of this one."""
		item = frappe.copy_doc(self)
		item.update({"docstatus": 0, "done_on": None, "confirmation_number": None})
		item.insert(ignore_permissions=True)


@frappe.whitelist(methods=["POST"])
def record_as_done(due_item: str, done_on: str, confirmation_number: str | None = None) -> None:
	"""Record that a payment was made or a form was filed, which moves no fund. Changes data."""
	item = frappe.get_doc("Cit Payroll Due Item", due_item, for_update=True)
	item.check_permission("submit")
	item.done_on = getdate(done_on)
	item.confirmation_number = clean_text(confirmation_number)
	item.submit()


@frappe.whitelist(methods=["POST"])
def set_due_date(due_item: str, due_date: str) -> None:
	"""Add the date by which a payment or a form is due, when Churchit does not know it. Changes data."""
	item = frappe.get_doc("Cit Payroll Due Item", due_item, for_update=True)
	item.check_permission("write")
	item.due_date = getdate(due_date)
	item.save()
