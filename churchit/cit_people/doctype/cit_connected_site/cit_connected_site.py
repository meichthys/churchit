# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

import frappe
from frappe import _
from frappe.model import no_value_fields
from frappe.model.document import Document
from frappe.utils import now_datetime

from churchit.cit_setup.doctype.cit_ai_settings.cit_ai_settings import can_loosen, refuse_for_some_churches

REGISTERED = "Registered"
WAITING = "Waiting"
APPROVED = "Approved"
STOPPED = "Stopped"
STOPPED_BY_APP = "Stopped by the app"
REFUSED = "Refused"
MEMBER = "Cit Connected Site Member"
# The fields an approver changes by hand. Code that checked its own rules changes the others.
EDITABLE_FIELDS = ("churches", "cards_per_day")


def get_not_allowed_message() -> str:
	return _("Only a System Manager, or a Church Manager who can see every church, can do this.")


def refuse_change_by_hand() -> None:
	frappe.throw(
		_("Only Churches and Cards a Day of a connected site can change by hand."), frappe.PermissionError
	)


class CitConnectedSite(Document):
	"""An app on another website that members connect their church account to (connected_sites.py).

	Frappe applies every field of a REST update, so the controller, not the form, guards the row.
	"""

	def onload(self):
		self.set_onload("can_loosen", can_loosen())

	def validate(self):
		if not self.flags.ignore_permissions:
			refuse_for_some_churches(get_not_allowed_message())
			self.refuse_changing_fixed_fields()
		self.refuse_changing_site_key()

	def refuse_changing_fixed_fields(self) -> None:
		fixed = [
			field.fieldname
			for field in self.meta.fields
			if field.fieldtype not in no_value_fields and field.fieldname not in EDITABLE_FIELDS
		]
		if any(self.has_value_changed(fieldname) for fieldname in fixed):
			refuse_change_by_hand()

	def refuse_changing_site_key(self) -> None:
		"""An empty value would remove the key that the app signs with, and a new value would replace it."""
		if not self.is_new() and not (self.site_key and self.is_dummy_password(self.site_key)):
			frappe.throw(_("The site key of a connected site cannot change."), frappe.PermissionError)

	def before_discard(self):
		"""Frappe discards any draft over REST, and a discarded site could never be stopped."""
		refuse_change_by_hand()

	def before_rename(self, old: str, new: str, merge: bool = False):
		"""Frappe's rename method takes force over REST, and the app signs its calls with this name."""
		refuse_change_by_hand()

	def on_trash(self):
		if not self.flags.ignore_permissions:
			refuse_for_some_churches(get_not_allowed_message())
		# church-scope: the member links of one connected site, whatever church each member is in
		for name in frappe.get_all(MEMBER, filters={"connected_site": self.name}, pluck="name"):
			# A Deleted Document would keep the member key.
			frappe.delete_doc(MEMBER, name, ignore_permissions=True, delete_permanently=True)

	def after_delete(self):
		# The sign-in client goes last, because this row linked to it.
		frappe.db.delete("OAuth Bearer Token", {"client": self.name})
		frappe.db.delete("OAuth Authorization Code", {"client": self.name})
		frappe.delete_doc("OAuth Client", self.name, ignore_permissions=True, delete_permanently=True)

	@frappe.whitelist(methods=["POST"])
	def approve(self) -> None:
		"""Let the app send replies to the listed churches and read the facts of its members. Changes data."""
		self.change_status(APPROVED, (WAITING, REFUSED))

	@frappe.whitelist(methods=["POST"])
	def refuse(self) -> None:
		"""Refuse the app: it cannot connect until an approver approves it. Changes data."""
		self.change_status(REFUSED, (WAITING,))

	@frappe.whitelist(methods=["POST"])
	def stop(self) -> None:
		"""Stop new replies and member facts from the app, which can still withdraw a reply. Changes data."""
		self.change_status(STOPPED, (APPROVED,))

	@frappe.whitelist(methods=["POST"])
	def start_again(self) -> None:
		"""Approve a stopped app again. Changes data."""
		self.change_status(APPROVED, (STOPPED,))

	def change_status(self, status: str, from_statuses: tuple[str, ...]) -> None:
		self.reload()
		self.check_permission("write")
		refuse_for_some_churches(get_not_allowed_message())
		if self.status not in from_statuses:
			frappe.throw(
				_("A connected site that is {0} cannot change to {1}.").format(_(self.status), _(status))
			)

		self.status = status
		if status == APPROVED:
			self.approved_by = frappe.session.user
			self.approved_on = now_datetime()
		self.save(ignore_permissions=True)
