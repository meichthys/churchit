# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

from frappe.model.document import Document

from churchit.cit_people.doctype.cit_connected_site.cit_connected_site import get_not_allowed_message
from churchit.cit_people.merge import drop_deleted_document
from churchit.cit_setup.doctype.cit_ai_settings.cit_ai_settings import refuse_for_some_churches


class CitConnectedSiteMember(Document):
	"""A member's link to a connected site. Only an approver reads the rows or ends a link by hand."""

	def on_trash(self):
		if not self.flags.ignore_permissions:
			refuse_for_some_churches(get_not_allowed_message())
		# The copy holds the member key, and restoring it would bring the link back.
		drop_deleted_document(self.doctype, self.name)
