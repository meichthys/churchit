# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The web forms the church website keeps for visitors. Members use the member app instead."""

import json
from pathlib import Path

import frappe
from frappe.tests.utils import FrappeTestCase


class TestFormEndings(FrappeTestCase):
	def test_the_visitor_forms_end_on_the_home_page(self):
		"""Frappe's survey buttons ("Submit another response") are not what a visitor expects."""
		for module, name, route in (
			("cit_prayers", "prayer_request_anonymous", "prayer-request-anonymous"),
			("cit_people", "connection_card", "connection-card"),
		):
			path = Path(frappe.get_app_path("churchit", module, "web_form", name, f"{name}.json"))
			form = json.loads(path.read_text())

			self.assertEqual(form["route"], route)
			self.assertEqual(form["success_url"], "/", name)
