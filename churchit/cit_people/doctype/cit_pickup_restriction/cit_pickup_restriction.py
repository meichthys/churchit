# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import getdate, today

from churchit.church_scope import refuse_another_churches_parent


class CitPickupRestriction(Document):
	def validate(self):
		refuse_another_churches_parent(
			self,
			"child",
			_("{0} belongs to another church, so only that church can restrict who collects them."),
		)
		if not (self.restricted_person or self.restricted_name):
			frappe.throw(_("Choose the Restricted Person or type their name."))
		if self.restricted_person == self.child:
			frappe.throw(_("The Restricted Person cannot be the child."))
		if self.court_order and not frappe.db.get_value("File", {"file_url": self.court_order}, "is_private"):
			frappe.throw(_("Attach the court order as a private file, so only staff can open it."))

	@property
	def is_active(self) -> bool:
		"""Whether it applies today, as in `get_restrictions`."""
		return not self.valid_until or getdate(self.valid_until) >= getdate()


def get_restrictions(children: list[str]) -> list[dict]:
	"""The Pickup Restrictions on *children* that apply today, without their reason or court order."""
	# church-scope: children the caller already found; the reason and the file stay with the office
	return frappe.get_all(
		"Cit Pickup Restriction",
		filters=[["child", "in", children]],
		or_filters=[["valid_until", "is", "not set"], ["valid_until", ">=", today()]],
		fields=["child", "restricted_person", "restricted_name", "description", "valid_until"],
		order_by="creation asc",
	)
