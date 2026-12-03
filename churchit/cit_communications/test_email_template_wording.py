# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

import json
from pathlib import Path
from unittest.mock import patch

import frappe

from churchit.cit_finances.doctype.cit_online_donation.test_cit_online_donation import (
	ensure_online_payment_type,
	log_charge,
	make_gift,
)
from churchit.cit_foundations.doctype.cit_church.cit_church import church_name
from churchit.patches.after_install import create_unsynced_records
from churchit.tests.helpers import RollbackEachTest, ensure_root_church

ROOT = Path(frappe.get_app_path("churchit", "cit_communications", "email_template"))


def shipped(folder: str) -> dict:
	return json.loads((ROOT / folder / f"{folder}.json").read_text())


class TestEmailTemplateWording(RollbackEachTest):
	def test_the_receipt_names_the_fund_and_claims_no_attachment(self):
		create_unsynced_records()
		receipt = shipped("donation_acknowledgment_template")
		frappe.db.set_value("Email Template", receipt["name"], "response_html", receipt["response_html"])
		ensure_online_payment_type()
		fund = frappe.get_doc({"doctype": "Cit Fund", "fund": "_Test Receipt Fund"}).insert(
			ignore_permissions=True
		)
		gift = make_gift(fund.name, 50, donor_name="Ruth Giver", email="ruth.giver@example.com")
		log_charge(gift)

		with patch.object(frappe, "sendmail") as sendmail:
			gift.send_acknowledgment()

		message = sendmail.call_args.kwargs["message"]
		self.assertIn("_Test Receipt Fund fund on", message)
		self.assertNotIn("attached", message)
		self.assertNotIn("Treasury Team", message)


class TestChurchNameInEmailDialog(RollbackEachTest):
	def test_frappe_s_email_dialog_signs_with_the_church_of_the_document(self):
		"""Frappe fills a template with the document's fields; church_name would print the Jinja method."""
		church = ensure_root_church()
		template = frappe.get_doc(
			{
				"doctype": "Email Template",
				"name": "_Test Church Name Sign-Off",
				"subject": "Hello from {{ church_name }}",
				"use_html": 1,
				"response_html": "<p>{{ first_name }}, from {{ church_name }}</p>",
			}
		).insert(ignore_permissions=True)

		email = template.get_formatted_email(
			json.dumps({"doctype": "Cit Person", "first_name": "Ann", "church": church})
		)

		self.assertEqual(email["message"], f"<p>Ann, from {church_name({'church': church})}</p>")
		self.assertNotIn("event", email["subject"])
