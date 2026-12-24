# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

import json

import frappe
from frappe.utils import getdate

from churchit.cit_payroll.doctype.cit_tax_table.cit_tax_table import get_table
from churchit.tests.helpers import RollbackEachTest, ensure_user

TAX_TABLE = "Cit Tax Table"


def make_tax_table(revision=1, **values):
	"""A tax table of New Zealand for 2090, whose only rate is its revision."""
	return frappe.get_doc(
		{
			"doctype": TAX_TABLE,
			"title": "_Test New Zealand 2090",
			"country": "New Zealand",
			"from_date": "2090-01-01",
			"to_date": "2090-12-31",
			"revision": revision,
			"rates": json.dumps({"rate": revision}),
			**values,
		}
	).insert(ignore_permissions=True)


class TestTaxTable(RollbackEachTest):
	def test_the_highest_revision_counts(self):
		"""A correction of the rates counts, in whatever order the tables came."""
		make_tax_table(revision=2)
		make_tax_table(revision=1)

		self.assertEqual(get_table("New Zealand", getdate("2090-06-30")).rates, {"rate": 2})

	def test_a_table_counts_from_its_first_day_to_its_last(self):
		"""A payday outside every table gets no rates, never the ones of another year or country."""
		make_tax_table()

		for day in ("2090-01-01", "2090-12-31"):
			self.assertEqual(get_table("New Zealand", getdate(day)).rates, {"rate": 1}, day)
		for country, day in (
			("New Zealand", "2089-12-31"),
			("New Zealand", "2091-01-01"),
			("Australia", "2090-06-30"),
		):
			self.assertIsNone(get_table(country, getdate(day)), (country, day))

	def test_an_end_before_the_start_is_refused(self):
		self.assertRaisesRegex(
			frappe.ValidationError, "cannot be before", make_tax_table, to_date="2089-12-31"
		)

	def test_the_payroll_roles_read_a_table_and_change_none(self):
		table = make_tax_table().name
		for role in ("Church Payroll", "Church Payroll Editor"):
			frappe.set_user(ensure_user(f"_test_tax_{frappe.scrub(role)}@example.com", role, (role,)))
			self.assertTrue(frappe.has_permission(TAX_TABLE, "read", doc=table), role)
			for right in ("create", "write", "delete"):
				self.assertFalse(frappe.has_permission(TAX_TABLE, right), f"{role} {right}")
