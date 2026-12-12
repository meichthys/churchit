# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

import frappe

from churchit.patches.after_install import get_searched_doctypes
from churchit.tests.helpers import RollbackEachTest

FILTER_BUTTONS = 5


class TestPutEventsBeforeSongsInSearch(RollbackEachTest):
	"""The search dialog's filter buttons take the shipped order only when nobody moved the rows."""

	def setUp(self):
		super().setUp()
		self.addCleanup(frappe.cache.hdel, "global_search", "search_priorities")

	def test_event_is_a_filter_button_and_song_is_not(self):
		self.assertIn("Cit Event", get_searched_doctypes()[:FILTER_BUTTONS])
		self.assertNotIn("Cit Song", get_searched_doctypes()[:FILTER_BUTTONS])
