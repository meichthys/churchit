# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import today

from churchit.church_scope import (
	church_filters,
	refuse_another_churches_parent,
	session_church,
	session_person,
)
from churchit.cit_people.derived import warn_if_after_death
from churchit.cit_people.member_access import is_portal_member
from churchit.portal.realtime import notify_person


class CitPledge(Document):
	def validate(self):
		if not self.amount or self.amount < 0:
			frappe.throw(_("Enter the amount you pledge."))

		if is_portal_member() or self.flags.from_member_app:
			self.take_members_own_pledge()
		else:
			# `person` and `family` are plain Links, which user permissions never measure against their church.
			frappe.has_permission("Cit Person", doc=self.person, throw=True)
			if self.family:
				frappe.has_permission("Cit Family", doc=self.family, throw=True)
			refuse_another_churches_parent(
				self,
				"campaign",
				_("{0} belongs to another church, so only that church can take pledges to it."),
			)

		if self.has_value_changed("person"):
			warn_if_after_death(self.person, today(), _("pledge"))

	def on_update(self):
		notify_person(self.person, "pledges", self.name)

	def before_save(self):
		person_name = frappe.db.get_value("Cit Person", self.person, "full_name")
		campaign_title = frappe.db.get_value("Cit Pledge Campaign", self.campaign, "title")
		self.title = " - ".join(filter(None, (person_name, campaign_title)))

	def take_members_own_pledge(self):
		"""A member pledges only for themselves, to an open campaign of their church."""
		own_person = session_person()
		if not own_person:
			frappe.throw(_("No Person record is linked to your account."))
		# Staff may write any pledge of their church; a save from the member app must not move it to them.
		if not self.is_new() and self.get_doc_before_save().person != own_person:
			frappe.throw(_("You can change only your own pledges here."), frappe.PermissionError)
		self.person = own_person
		if self.campaign not in get_open_campaigns():
			frappe.throw(_("This campaign is not open for your pledges."), frappe.PermissionError)
		if self.family and self.family != frappe.db.get_value("Cit Person", self.person, "family"):
			frappe.throw(_("You can pledge only for your own household."), frappe.PermissionError)


def get_open_campaigns() -> dict[str, str]:
	"""{name: title} of the campaigns the signed-in member may pledge to: their church's, not ended yet."""
	if not session_person():
		return {}
	return dict(
		frappe.get_all(
			"Cit Pledge Campaign",
			filters=church_filters(session_church(), end_date=(">=", today())),
			fields=["name", "title"],
			order_by="end_date asc",
			as_list=True,
		)
	)
