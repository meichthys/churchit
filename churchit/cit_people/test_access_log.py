# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Every way personal data leaves the desk as a file or a print writes an Access Log entry.

Frappe logs a list or Report Builder export, a print and a PDF itself, and a report's Export and Print from
the browser. These tests hold it to that for people, and cover the exports Churchit logs: the Church
Directory PDF and Data Import's Export Data.
"""

import json
from unittest import skipUnless

import frappe
from frappe.desk.reportview import export_query
from frappe.handler import execute_cmd
from frappe.tests.classes.context_managers import patch_hooks

from churchit.cit_people.report.church_directory_report.church_directory_report import (
	download_directory_pdf,
	has_weasyprint,
)
from churchit.tests.helpers import RollbackEachTest, make_person, pop_logs

DOWNLOAD_TEMPLATE = "frappe.core.doctype.data_import.data_import.download_template"


def pop_access_logs(**filters):
	return pop_logs("Access Log", {"user": frappe.session.user, **filters})


class TestAccessLog(RollbackEachTest):
	def setUp(self):
		super().setUp()
		self.person = make_person(
			"_Test Access", "Log", emails=[{"email_address": "access.log@example.com"}]
		).name

	def test_a_list_or_report_builder_export_is_logged(self):
		filters = {"export_from": "Cit Person", "file_type": "CSV", "filters": ("like", f"%{self.person}%")}
		pop_access_logs(**filters)
		frappe.local.form_dict = frappe._dict(
			doctype="Cit Person",
			fields=json.dumps(["`tabCit Person`.`name`", "`tabCit Person`.`full_name`"]),
			filters=json.dumps([["Cit Person", "name", "=", self.person]]),
			file_format_type="CSV",
			title="Person",
		)
		self.addCleanup(setattr, frappe.local, "form_dict", frappe._dict())

		export_query()

		self.assertEqual(len(pop_access_logs(**filters)), 1)

	def test_printing_a_person_is_logged_with_its_print_format(self):
		for print_format in ("Mailing Label", "Member Profile Card", "Standard"):
			with self.subTest(print_format):
				filters = {"reference_document": self.person, "page": f"Print Format: {print_format}"}
				pop_access_logs(**filters)

				frappe.get_print("Cit Person", self.person, print_format)

				self.assertEqual(len(pop_access_logs(**filters)), 1)

	@skipUnless(has_weasyprint(), "This Frappe has no WeasyPrint to print the directory.")
	def test_the_church_directory_pdf_is_logged(self):
		filters = {"report_name": "Church Directory Report", "file_type": "PDF"}
		pop_access_logs(**filters)

		download_directory_pdf(show_email=1)

		self.assertEqual(len(pop_access_logs(**filters)), 1)

	def test_data_import_export_data_is_logged_only_with_records(self):
		filters = {"export_from": "Cit Person", "method": "Export Data"}
		pop_access_logs(**filters)
		export_fields = json.dumps({"Cit Person": ["name", "first_name"], "emails": ["email_address"]})

		export_data(export_fields, "blank_template")
		self.assertEqual(pop_access_logs(**filters), [])

		export_data(export_fields, "all")
		self.assertEqual(len(pop_access_logs(**filters)), 1)
		self.assertIn("access.log@example.com", frappe.response.result)


def export_data(export_fields, export_records):
	"""What the Export Data dialog sends, through the override hooks.py registers."""
	frappe.local.form_dict = frappe._dict(
		doctype="Cit Person", export_fields=export_fields, export_records=export_records, file_type="CSV"
	)
	frappe.local.request = frappe._dict(method="POST")
	overrides = {DOWNLOAD_TEMPLATE: ["churchit.exports.download_template"]}
	try:
		with patch_hooks({"override_whitelisted_methods": overrides}):
			execute_cmd(DOWNLOAD_TEMPLATE)
	finally:
		frappe.local.form_dict = frappe._dict()
		del frappe.local.request
