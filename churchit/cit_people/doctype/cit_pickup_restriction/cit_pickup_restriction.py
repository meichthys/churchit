# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import escape_html, getdate, today

from churchit.church_scope import refuse_another_churches_parent


class CitPickupRestriction(Document):
	def validate(self):
		refuse_another_churches_parent(
			self,
			"child",
			_("{0} belongs to another church, so only that church can restrict who collects them."),
		)
		self.link_typed_name()
		if not (self.restricted_person or self.restricted_name):
			frappe.throw(_("Choose the Restricted Person or type their name."))
		if self.restricted_person == self.child:
			frappe.throw(_("The Restricted Person cannot be the child."))
		if self.court_order and not frappe.db.get_value("File", {"file_url": self.court_order}, "is_private"):
			frappe.throw(_("Attach the court order as a private file, so only staff can open it."))

	def link_typed_name(self):
		"""Link a newly typed Restricted Name to the person of the child's household who has it: only a link blocks."""
		is_new_name = self.has_value_changed("restricted_name") or self.has_value_changed("child")
		if self.restricted_person or not self.restricted_name or not is_new_name:
			return
		people = get_people_named(self.child, self.restricted_name)
		if len(people) > 1:
			frappe.throw(
				_("More than one person in the household is named {0}. Choose the Restricted Person.").format(
					escape_html(self.restricted_name)
				)
			)
		if people:
			(person,) = people
			self.update({"restricted_person": person.name, "restricted_name": person.full_name})
			frappe.msgprint(
				_("{0} is in the child's household, so Churchit made them the Restricted Person.").format(
					escape_html(person.full_name)
				),
				alert=True,
			)

	@property
	def is_active(self) -> bool:
		"""Whether it applies today, as in `get_restrictions`."""
		return not self.valid_until or getdate(self.valid_until) >= getdate()


def get_people_named(child: str, name: str) -> list[dict]:
	"""The others of *child*'s household whose full name or display name is exactly *name*."""
	family = child and frappe.db.get_value("Cit Person", child, "family")
	if not family:
		return []
	name = name.strip()
	# church-scope: one household's own people, by name
	return frappe.get_all(
		"Cit Person",
		filters={"family": family, "name": ("!=", child)},
		or_filters={"full_name": name, "display_name": name},
		fields=["name", "full_name"],
	)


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
