# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

import frappe

from churchit.cit_finances.doctype.cit_payment_type.cit_payment_type import create_non_cash_payment_type
from churchit.tests.helpers import RollbackEachTest, ensure, make_event, make_person


class TestCollectionCountSheet(RollbackEachTest):
	def make_collection(self, rows, **values):
		collection = frappe.get_doc(
			{
				"doctype": "Cit Collection",
				"date": "2032-03-07 10:00:00",
				"expected_total": sum(row["amount"] for row in rows),
				"donations": rows,
				**values,
			}
		)
		return collection.insert(ignore_permissions=True)

	def test_the_header_names_the_event_without_its_date_again(self):
		event = make_event("_Test Count Worship", start_date="2032-03-07")
		cash = ensure("Cit Payment Type", {"type": "Cash"})
		fund = ensure("Cit Fund", {"fund": "_Test Count Fund"})
		collection = self.make_collection(
			[{"payment_type": cash, "fund": fund, "amount": 10}], event=event.name
		)

		html = frappe.get_print("Cit Collection", collection.name, "Collection Count Sheet")

		self.assertIn("Event: _Test Count Worship\n", html)
		self.assertNotIn("_Test Count Worship: 2032-03-07", html)
		self.assertNotIn("Non-Cash Gifts Received", html)

	def test_non_cash_gifts_are_listed_under_the_fund_table(self):
		create_non_cash_payment_type()
		giver = make_person("_Test Count", "Giver")
		fund = ensure("Cit Fund", {"fund": "_Test Count Building"})
		collection = self.make_collection(
			[
				{
					"payment_type": frappe.db.get_value("Cit Payment Type", {"is_non_cash": 1}),
					"fund": fund,
					"person": giver.name,
					"amount": 0,
					"description": "_Test hymnals <b>x12</b>",
				}
			]
		)

		html = frappe.get_print("Cit Collection", collection.name, "Collection Count Sheet")

		self.assertIn("Non-Cash Gifts Received", html)
		self.assertIn(f"<td>{giver.full_name}</td><td>_Test Count Building</td>", html)
		self.assertIn("_Test hymnals &lt;b&gt;x12&lt;/b&gt;", html)
