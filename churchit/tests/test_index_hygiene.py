# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Every link on the Person form's Connections is indexed.

The form counts each connected doctype by the link column on every open. Without an index each
count scans the whole table, and the cost grows with the history a church keeps.
"""

import frappe
from frappe.tests.utils import FrappeTestCase


class TestConnectionIndexes(FrappeTestCase):
	def test_every_person_connection_link_is_indexed(self):
		unindexed = []
		for link in frappe.get_meta("Cit Person").links:
			field = frappe.get_meta(link.link_doctype).get_field(link.link_fieldname)
			if field and not (field.search_index or field.unique):
				unindexed.append(f"{link.link_doctype}.{link.link_fieldname}")

		assert not unindexed, (
			"These Connections link fields have no index, so each Person open scans their table. "
			"Set search_index: 1 on them: " + ", ".join(unindexed)
		)
