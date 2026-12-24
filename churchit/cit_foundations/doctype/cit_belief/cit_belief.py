# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

from frappe import _
from frappe.website.website_generator import WebsiteGenerator

from churchit.scripture import format_reference
from churchit.unique_names import get_record_name, refuse_a_second_with_this_name


class CitBelief(WebsiteGenerator):
	def autoname(self):
		# WebsiteGenerator names a record by its title as a web address, before the doctype's own naming.
		self.name = get_record_name(self, self.scrubbed_title())

	def validate(self):
		super().validate()
		refuse_a_second_with_this_name(
			self, "title", _("There is already a belief called {0}. Give this belief another name.")
		)
		self.bible_references = format_reference(self.bible_references)
