# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

from frappe.model.document import Document

from churchit.cit_people.doctype.cit_connected_site.cit_connected_site import get_not_allowed_message
from churchit.cit_setup.doctype.cit_ai_settings.cit_ai_settings import refuse_for_some_churches


class CitConnectedSiteChurch(Document):
	"""A church that a connected site serves.

	Frappe also saves and deletes one row by itself over REST, without the site's own checks.
	"""

	def validate(self):
		refuse_for_some_churches(get_not_allowed_message())

	def on_trash(self):
		refuse_for_some_churches(get_not_allowed_message())
