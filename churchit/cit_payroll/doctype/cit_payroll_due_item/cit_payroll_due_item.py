# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import getdate

from churchit.church_scope import refuse_another_churches_parent
from churchit.cit_payroll.due_items import DUE_ITEM, get_together
from churchit.cit_payroll.lines import clean_text
from churchit.cit_payroll.packs import get_pack


class CitPayrollDueItem(Document):
	"""One payment to make or one form to file. A draft is to do, a submitted one is done."""

	def onload(self):
		self.set_onload("together", get_together(self.as_dict(), get_pack(self.employer)))

	@property
	def is_first_of_its_payment(self) -> bool:
		"""False when an older open item is part of the same payment, so that a reminder comes once."""
		others = get_together(self.as_dict(), get_pack(self.employer))
		return all(self.name < other.name for other in others)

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
def record_as_done(
	due_item: str,
	done_on: str,
	confirmation_number: str | None = None,
	together: str | list | None = None,
) -> None:
	"""Record that a payment was made or a form was filed, which moves no fund. Changes data.

	*together* are the items of other runs that the same payment covered."""
	first, *others = lock_items(due_item, together)
	known = {other.name for other in get_together(first.as_dict(), get_pack(first.employer))}
	if any(other.name not in known for other in others):
		frappe.throw(_("What is owed changed while this page was open. Reload it and try again."))
	for item in (first, *others):
		item.done_on = getdate(done_on)
		item.confirmation_number = clean_text(confirmation_number)
		item.submit()


@frappe.whitelist(methods=["POST"])
def set_due_date(due_item: str, due_date: str, together: str | list | None = None) -> None:
	"""Add the date by which a payment or a form is due, when Churchit does not know it. Changes data.

	*together* are the items of other runs that belong to the same payment."""
	for item in lock_items(due_item, together):
		item.due_date = getdate(due_date)
		item.save()


def lock_items(due_item: str, together: str | list | None) -> list[CitPayrollDueItem]:
	"""*due_item* and those *together* with it, each only for a user who may change it. The rows are locked in the order
	of their names, so that two people who record the same payment do not wait for each other."""
	names = {due_item, *(frappe.parse_json(together) or [])}
	items = {name: frappe.get_doc(DUE_ITEM, name, for_update=True) for name in sorted(names)}
	for item in items.values():
		item.check_permission("write")
	return [items.pop(due_item), *items.values()]
