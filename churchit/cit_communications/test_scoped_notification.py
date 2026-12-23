# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

from unittest.mock import patch

import frappe

from churchit.cit_communications.doctype.cit_communication_consent.cit_communication_consent import (
	EMAIL,
	GIVEN,
	SMS,
	WITHDRAWN,
	record,
)
from churchit.cit_communications.doctype.cit_communication_purpose.cit_communication_purpose import (
	CHURCH_NEWS,
	create_communication_purposes,
)
from churchit.cit_people.test_household import make_protected_household, set_adult_age
from churchit.contacts import EMAIL_DOCTYPE
from churchit.tests.helpers import (
	RollbackEachTest,
	ensure_root_church,
	ensure_user,
	force_single_church,
	make_person,
)

STAFF_ROLE = "Church Manager"


def make_notification(channel, field, document_type="Cit Person"):
	return frappe.get_doc(
		{
			"doctype": "Notification",
			"name": "_Test Consent Notification",
			"document_type": document_type,
			"event": "New",
			"channel": channel,
			"subject": "_Test",
			"message": "_Test",
			"recipients": [{"receiver_by_document_field": field}, {"receiver_by_role": STAFF_ROLE}],
		}
	)


class TestNotificationConsent(RollbackEachTest):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		force_single_church()
		ensure_root_church()
		create_communication_purposes()
		cls.staff = ensure_user("_test_consent_staff@example.com", "_Test Consent Staff", roles=(STAFF_ROLE,))
		cls.staff_person = make_person(
			"_Test Consent",
			"Staff",
			user=cls.staff,
			emails=[{"email_address": cls.staff}],
			phones=[{"phone_number": "555 010 0101"}],
		)
		frappe.db.set_value("User", cls.staff, "mobile_no", "555 010 0101")

	def setUp(self):
		super().setUp()
		self.member = make_person(
			"_Test Consent",
			"Member",
			emails=[{"email_address": "_test_consent_notified@example.com"}],
			phones=[{"phone_number": "555 010 0102"}],
		)

	def email_recipients(self):
		notification = make_notification("Email", "notification_address,emails")
		recipients, _cc, _bcc = notification.get_list_of_recipients(self.member, {"doc": self.member})
		return recipients

	def sms_receivers(self):
		notification = make_notification("SMS", "phone_number,phones")
		return notification.get_receiver_list(self.member, {"doc": self.member})

	def test_a_member_who_withdrew_email_is_left_out_and_staff_are_kept(self):
		self.assertIn("_test_consent_notified@example.com", self.email_recipients())

		record([self.member.name, self.staff_person.name], EMAIL, WITHDRAWN)
		recipients = self.email_recipients()

		self.assertNotIn("_test_consent_notified@example.com", recipients)
		self.assertIn(self.staff, recipients)

	def test_withdrawing_one_purpose_does_not_stop_notifications(self):
		record([self.member.name], EMAIL, WITHDRAWN, CHURCH_NEWS)
		self.assertIn("_test_consent_notified@example.com", self.email_recipients())

	def test_a_member_gets_texts_only_while_they_agree_and_staff_always_do(self):
		receivers = self.sms_receivers()
		self.assertNotIn("555 010 0102", receivers)
		self.assertIn("555 010 0101", receivers)

		record([self.member.name], SMS, GIVEN)
		self.assertIn("555 010 0102", self.sms_receivers())

		record([self.member.name, self.staff_person.name], SMS, WITHDRAWN)
		receivers = self.sms_receivers()
		self.assertNotIn("555 010 0102", receivers)
		self.assertIn("555 010 0101", receivers)

	def test_another_apps_notification_ignores_church_consent(self):
		# Contact stands in for a doctype of another app, such as an ERPNext Customer.
		self.enterContext(patch.dict(frappe.local.module_app, {"contacts": "_test_other_app"}))
		record([self.member.name], EMAIL, WITHDRAWN)
		contact = frappe.get_doc(
			{
				"doctype": "Contact",
				"email_id": "_test_consent_notified@example.com",
				"mobile_no": "555 010 0102",
			}
		)

		email = make_notification("Email", "email_id", "Contact")
		recipients, _cc, _bcc = email.get_list_of_recipients(contact, {"doc": contact})
		self.assertIn("_test_consent_notified@example.com", recipients)

		sms = make_notification("SMS", "mobile_no", "Contact")
		self.assertIn("555 010 0102", sms.get_receiver_list(contact, {"doc": contact}))


class TestNotificationToAProtectedChild(RollbackEachTest):
	"""A Notification sends nothing to an address or number of a child with an active Pickup Restriction."""

	def setUp(self):
		super().setUp()
		force_single_church()
		create_communication_purposes()
		set_adult_age(18)
		_family, self.father, self.mother, self.son = make_protected_household()
		record([self.father, self.mother, self.son], SMS, GIVEN)

	def recipients(self, person):
		"""Who an email Notification about *person* reaches by To, CC and BCC, and a text one."""
		doc = frappe.get_doc("Cit Person", person)
		notification = make_notification("Email", "notification_address,emails")
		address = doc.emails[0].email_address
		notification.recipients[0].update({"cc": address, "bcc": address})
		email = notification.get_list_of_recipients(doc, {"doc": doc})
		receivers = make_notification("SMS", "phone_number,phones").get_receiver_list(doc, {"doc": doc})
		return [address in found for found in email], doc.phones[0].phone_number in receivers

	def test_the_childs_own_address_and_number_are_dropped_and_an_adults_kept(self):
		self.assertEqual(self.recipients(self.son), ([False] * 3, False))
		self.assertEqual(self.recipients(self.father), ([True] * 3, True))

	def test_an_address_an_unrestricted_adult_holds_too_is_kept(self):
		mother = "_test_protected_mother@example.com"
		row = {"parent": self.son, "parenttype": "Cit Person"}
		frappe.db.set_value(EMAIL_DOCTYPE, row, {"email_address": mother, "notification_address": mother})

		self.assertEqual(self.recipients(self.son)[0], [True] * 3)

	def test_an_address_the_restricted_person_shares_is_dropped_but_not_from_their_own_messages(self):
		shared = "_test_protected_home@example.com"
		rows = {"parenttype": "Cit Person", "parent": ("in", [self.father, self.mother, self.son])}
		frappe.db.set_value(EMAIL_DOCTYPE, rows, {"email_address": shared, "notification_address": shared})

		self.assertEqual(self.recipients(self.son)[0], [False] * 3)
		self.assertEqual(self.recipients(self.father)[0], [True] * 3)
