# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

import uuid
from unittest.mock import call, patch

import frappe
from frappe.custom.doctype.property_setter.property_setter import make_property_setter
from frappe.utils import add_days, add_to_date, convert_utc_to_system_timezone, get_datetime, now_datetime

from churchit.cit_communications.consent import allowed, latest_statuses
from churchit.cit_communications.doctype.cit_communication_consent.cit_communication_consent import (
	EMAIL,
	GIVEN,
	PHONE,
	SMS,
	VERBAL,
	WITHDRAWN,
	record,
)
from churchit.cit_communications.doctype.cit_communication_purpose.cit_communication_purpose import (
	CHURCH_NEWS,
	PASTORAL_CARE,
	create_communication_purposes,
)
from churchit.cit_foundations.church_access import set_user_church
from churchit.cit_people import people_provider as provider
from churchit.cit_people.derived import BIRTH, CHILD
from churchit.cit_people.doctype.cit_connection_card.cit_connection_card import (
	CARD_KEEPER_ROLES,
	CARD_WITHDRAWN,
	CONNECTION_CARD,
	NO_FOLLOW_UP,
	tell_card_keepers,
)
from churchit.cit_people.followup import CLOSED, OPEN, add_card
from churchit.cit_people.people_provider import TAKEN_BACK, TAKEN_BACK_PERSON_STAYS
from churchit.cit_people.person_data_map import linked_records
from churchit.cit_people.privacy import ANONYMIZED, anonymize
from churchit.tests.helpers import (
	RollbackEachTest,
	ensure,
	ensure_root_church,
	ensure_user,
	force_single_church,
	make_person,
	make_two_churches,
)
from churchit.tests.people_contract import get_problems

CARD = "Cit Connection Card"
FOLLOW_UP_CARD = "Cit Follow-up Card"


def make_contact(**values) -> dict:
	"""A contact as another app hands it over: a friend who agreed on the page, with no church news."""
	return {
		"reference": str(uuid.uuid4()),
		"source_app": "Evangelizeit",
		"first_name": "_Test Friend",
		"last_name": None,
		"email": None,
		"phone": None,
		"address": None,
		"message": None,
		"wants": ["pray"],
		"how_heard": "Evangelizeit: The Romans Road",
		"church": None,
		"language": "en",
		"church_news": False,
		"consent_method": "On the page",
		"consent_wording": "_Test consent text, version 1",
		"consented_at": str(add_days(get_datetime(), -1)),
		"is_adult": True,
		**values,
	}


def make_workflow(name: str, triggers: list[dict], **values) -> str:
	workflow = frappe.get_doc(
		{
			"doctype": "Cit Follow-up Workflow",
			"workflow_name": name,
			"steps": [{"step": "Call"}],
			"triggers": triggers,
			**values,
		}
	)
	return workflow.insert(ignore_permissions=True).name


class PeopleProviderTestCase(RollbackEachTest):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		ensure_root_church()
		create_communication_purposes()

	def setUp(self):
		super().setUp()
		# A card queues its processing after the commit a test never makes; tests process it themselves.
		enqueue = patch("frappe.enqueue_doc")
		self.enqueue_doc = enqueue.start()
		self.addCleanup(enqueue.stop)
		frappe.db.set_single_value("Cit People Settings", "match_threshold", 80)

	def receive(self, **values) -> frappe.model.document.Document:
		result = provider.receive_contact(make_contact(**values))
		self.assertEqual(result["doctype"], CARD)
		return frappe.get_doc(CARD, result["name"])

	def process(self, card) -> frappe.model.document.Document:
		card.process()
		return frappe.get_doc(CARD, card.name)


class TestReceiveContact(PeopleProviderTestCase):
	def test_a_contact_makes_one_card_and_a_second_call_finds_it(self):
		contact = make_contact(email="_test_provider_twice@example.com")

		first = provider.receive_contact(contact)
		second = provider.receive_contact(contact)

		self.assertEqual(first, second)
		self.assertEqual(frappe.db.count(CARD, {"reference": contact["reference"]}), 1)
		self.assertEqual(frappe.db.get_value(CARD, first["name"], "status"), "New")

	def test_a_retry_queues_a_waiting_card_again_and_never_a_processed_one(self):
		contact = make_contact(last_name="Retry")
		card = frappe.get_doc(CARD, provider.receive_contact(contact)["name"])

		def processing_queued() -> int:
			return self.enqueue_doc.call_args_list.count(
				call(CARD, card.name, "process", enqueue_after_commit=True)
			)

		provider.receive_contact(contact)
		self.assertEqual(processing_queued(), 2)

		self.process(card)
		provider.receive_contact(contact)
		self.assertEqual(processing_queued(), 2)

	def test_only_the_follow_up_of_someone_known_to_be_younger_names_a_parent_or_guardian(self):
		"""Frappe keeps a Check as 1 or 0, so the other app may hand over the value that it stores."""
		make_workflow("_Test Provider Ages", [{"trigger": CONNECTION_CARD}])
		for is_adult, is_younger in ((True, False), (1, False), (False, True), (0, True), (None, False)):
			email = f"_test_provider_age_{is_adult}@example.com"
			card = self.process(self.receive(is_adult=is_adult, last_name=f"Said {is_adult}", email=email))
			reason = frappe.db.get_value(FOLLOW_UP_CARD, {"source_name": card.name}, "reason")

			self.assertEqual(card.under_adult_age, is_younger, is_adult)
			self.assertEqual("parent or guardian" in reason, is_younger, is_adult)

	def test_the_card_carries_the_contact(self):
		card = self.receive(
			last_name="Rivers",
			email="_test_provider_fields@example.com",
			message="_Test Please call after six.",
		)

		self.assertEqual(card.first_name, "_Test Friend")
		self.assertEqual(card.last_name, "Rivers")
		self.assertEqual(card.email, "_test_provider_fields@example.com")
		self.assertEqual(card.how_heard, "Evangelizeit: The Romans Road")
		self.assertTrue(card.message.startswith("_Test Please call after six."))
		self.assertEqual(card.consent_method, "Web Form")
		self.assertEqual(card.consent_wording, "_Test consent text, version 1")

	def test_the_card_shows_the_app_and_the_language_of_the_answer(self):
		"""The language with its name in Frappe's list. One that Frappe does not know refuses nothing."""
		for code, language in (
			("es", "Español (es)"),
			("pt-BR", "Português Brasileiro (pt-BR)"),
			("_test-lang", "_test-lang"),
			(None, None),
		):
			card = self.receive(language=code)
			self.assertEqual((card.source_app, card.answer_language), ("Evangelizeit", language))

	def test_a_reply_kind_named_like_an_interest_becomes_that_interest(self):
		ensure("Cit Connection Card Interest", {"interest": "Please pray for me"})

		card = self.receive(wants=["pray", "question"], address="_Test 12 Example Road")

		self.assertEqual([row.interest for row in card.interests], ["Please pray for me"])
		self.assertIn("I have a question", card.message)
		self.assertNotIn("Please pray for me", card.message)
		self.assertIn("_Test 12 Example Road", card.message)

	def test_church_news_ticks_the_box_beside_each_contact_given(self):
		news = self.receive(church_news=True, email="_test_provider_news@example.com")
		no_news = self.receive(email="_test_provider_no_news@example.com", phone="+1 555 010 4491")

		self.assertEqual((news.email_consent, news.sms_consent), (1, 0))
		self.assertEqual((no_news.email_consent, no_news.sms_consent), (0, 0))

	def test_a_reply_kind_that_churchit_does_not_know_stays_as_text(self):
		"""A newer app may send it, so it never becomes an interest of the church by chance."""
		ensure("Cit Connection Card Interest", {"interest": "camp"})

		card = self.receive(wants=["camp", "question", "camp"])

		self.assertEqual((card.interests, card.message), ([], "Reply: camp; I have a question"))

	def assertRefused(self, contact, key: str) -> None:
		"""A plain frappe.throw, because the other app takes every other error for a fault. The sentence names the
		key and never holds the value."""
		with self.assertRaises(frappe.ValidationError) as refused:
			provider.receive_contact(contact)
		self.assertIs(type(refused.exception), frappe.ValidationError, contact)
		self.assertEqual(str(refused.exception), f"The field {key} is not valid.", contact)

	def test_a_contact_that_breaks_a_rule_is_refused_with_the_name_of_the_field(self):
		cards = frappe.db.count(CARD)
		for key, *values in (
			("reference", None, "", "_test-not-a-uuid", 17),
			("source_app", None, "", "x" * 41, 17),
			("first_name", None, "", " ", "<b></b>", "x" * 141, 17),
			("last_name", "x" * 141, 17),
			(
				"email",
				"_test not an address",
				"_Test Friend <_test_friend@example.com>",
				f"{'x' * 130}@example.com",
			),
			("email", "_test_friend_a@example.com, _test_friend_b@example.com", ["_test_friend@example.com"]),
			("phone", "_test call at noon", "+1 555 0142 0142 0142 0142", 5550142),
			("address", "x" * 501, 17),
			("message", "x" * 2001, ["x"]),
			("wants", "pray", [["pray"]], [""], ["pray", "Summer Camp"], ["x" * 41]),
			("how_heard", "x" * 141, 17),
			("church", "_test-no-such-church", 17),
			("language", "x" * 11, 17),
			("church_news", "yes", "0", 2),
			("consent_method", None, "", "_test by pigeon", ["On the page"]),
			("consent_wording", None, "", " ", "x" * 2001, 17),
			("consented_at", None, "", "monday", "1", get_datetime(), str(add_days(get_datetime(), 1))),
			("consented_at", "2026-12-20T10:00:00+25:00", "0001-01-01T00:00:00+05:00"),
			("is_adult", "0", "no", 2, 1.0),
		):
			for value in values:
				self.assertRefused(make_contact(**{key: value}), key)

		self.assertRefused(make_contact(first_name="x" * 70, last_name="y" * 70), "last_name")
		self.assertRefused(["not", "a", "dict"], "contact")
		self.assertEqual(frappe.db.count(CARD), cards)

	def test_a_missing_or_empty_value_and_an_unknown_key_refuse_nothing(self):
		contact = make_contact(consent_method="Told a member")
		required = ("source_app", "first_name", "consent_method", "consented_at")
		optional = set(contact) - {"reference", *required}
		least = {key: contact[key] for key in required}
		for others in ({}, dict.fromkeys(optional), dict.fromkeys(optional, ""), {"_test_next_year": "x"}):
			answer = provider.receive_contact({**least, "reference": str(uuid.uuid4()), **others})
			card = frappe.get_doc(CARD, answer["name"])
			for field in ("last_name", "email", "phone", "message", "how_heard", "consent_wording"):
				self.assertIsNone(card.get(field), (field, others))
			self.assertEqual((card.under_adult_age, card.email_consent, card.interests), (0, 0, []), others)

	def test_a_time_with_a_zone_is_kept_in_the_sites_time(self):
		card = self.receive(consented_at="2026-12-01T10:00:00+00:00")

		expected = convert_utc_to_system_timezone(get_datetime("2026-12-01 10:00:00")).replace(tzinfo=None)
		self.assertEqual(get_datetime(card.consented_at), expected)

	def test_a_processed_card_records_church_news_as_the_person_agreed(self):
		agreed_on = add_to_date(get_datetime(), hours=-3).replace(microsecond=0)
		card = self.process(
			self.receive(
				last_name="Told",
				email="_test_provider_told@example.com",
				church_news=True,
				consent_method="Told a member",
				consented_at=str(agreed_on),
			)
		)

		rows = frappe.get_all(
			"Cit Communication Consent",
			filters={"person": card.person},
			fields=["channel", "purpose", "status", "method", "recorded_on", "notes"],
		)
		self.assertEqual(
			rows,
			[
				{
					"channel": EMAIL,
					"purpose": CHURCH_NEWS,
					"status": GIVEN,
					"method": VERBAL,
					"recorded_on": agreed_on,
					"notes": "_Test consent text, version 1",
				}
			],
		)


class TestContract(PeopleProviderTestCase):
	"""Other apps find Churchit only through its hooks, so a wrong name there would cut them off with no error.

	The check file is the same in each IBTools app. It knows no logins and processes no card, so the other tests of
	this module, and those of test_privacy_cards, have what the contract asks about these.
	"""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		root, branch, _other = make_two_churches()
		cls.addClassCleanup(frappe.clear_cache)
		# The check file asks for the contact line of each church. The one that is not public must have none.
		for church, publish in ((root, 1), (branch, 0)):
			frappe.db.set_value("Cit Church", church, {"publish": publish, "phone": "+1 555 010 4498"})

	def test_the_module_that_the_hook_names_keeps_the_contract(self):
		module = frappe.get_module(frappe.get_hooks("ibt_people_provider", app_name="churchit")[0])

		self.assertIs(module, provider)
		self.assertEqual(get_problems(module), [])

	def test_the_palette_hook_names_a_function_that_gives_text(self):
		function = frappe.get_attr(frappe.get_hooks("ibt_palette_style", app_name="churchit")[0])
		self.assertIsInstance(function(), str)


class TestMandatoryFields(PeopleProviderTestCase):
	"""A church can make any field mandatory (Customize Form). That is no rule for a contact, because nobody can fill
	the field in for it, and nobody at the church would hear of the person."""

	def setUp(self):
		super().setUp()
		make_workflow("_Test Provider Mandatory", [{"trigger": CONNECTION_CARD}])
		for doctype, fieldname in (
			(CARD, "interests"),
			("Cit Person", "middle_name"),
			("Cit Email Address", "notification_address"),
			(FOLLOW_UP_CARD, "outcome"),
			("Cit Communication Consent", "notes"),
			# The one field of a Possible Duplicate that is always empty stands in for a field of the church.
			("Cit Possible Duplicate", "comparison"),
		):
			make_property_setter(doctype, fieldname, "reqd", 1, "Check", validate_fields_for_doctype=False)

	def test_they_stop_a_contact_nowhere(self):
		email = "_test_provider_mandatory@example.com"
		make_person(
			"_Test Card",
			"Mandatory",
			middle_name="_Test",
			emails=[{"email_address": email, "notification_address": email}],
		)
		card = self.process(
			self.receive(
				first_name="T",
				last_name="Mandatory",
				email=email,
				church_news=True,
				consent_method="Told a member",
				consent_wording=None,
			)
		)

		self.assertEqual(provider.get_contact_status(card.reference), "done")
		self.assertTrue(allowed(card.person, EMAIL, CHURCH_NEWS))
		self.assertTrue(frappe.db.exists("Cit Possible Duplicate", {"other_person": card.person}))
		follow_up = frappe.db.get_value(FOLLOW_UP_CARD, {"source_name": card.name})
		self.assertEqual(frappe.db.get_value(FOLLOW_UP_CARD, follow_up, "status"), OPEN)
		# Whoever saves the card sees the field and can fill it in.
		self.assertRaises(frappe.MandatoryError, card.save)

		provider.withdraw_contact(card.reference)
		self.assertEqual(provider.get_contact_status(card.reference), "gone")
		self.assertFalse(allowed(card.person, EMAIL, CHURCH_NEWS))
		self.assertEqual(frappe.db.get_value(FOLLOW_UP_CARD, follow_up, "status"), CLOSED)

		anonymize(card.person)
		self.assertEqual(frappe.db.get_value("Cit Person", card.person, "first_name"), "Anonymized")


class TestContactStatus(PeopleProviderTestCase):
	def test_a_contact_waits_then_is_done_then_gone_when_the_church_removes_the_persons_data(self):
		card = self.receive(last_name="Status")
		self.assertEqual(provider.get_contact_status(card.reference), "waiting")

		card = self.process(card)
		self.assertEqual(provider.get_contact_status(card.reference), "done")

		anonymize(card.person)
		self.assertEqual(provider.get_contact_status(card.reference), "gone")

	def test_a_contact_is_gone_when_the_person_is(self):
		card = self.process(self.receive(last_name="NoPerson"))
		frappe.db.delete("Cit Person", {"name": card.person})

		self.assertEqual(provider.get_contact_status(card.reference), "gone")

	def test_a_reference_that_no_card_has_is_unknown(self):
		"""The cards of the website's own form have no reference, so asking about none must not find one."""
		deleted = self.receive()
		frappe.delete_doc(CARD, deleted.name, ignore_permissions=True)
		own = {"doctype": CARD, "first_name": "_Test Own", "last_name": "Form"}
		card = frappe.get_doc(own).insert(ignore_permissions=True)

		for reference in (deleted.reference, str(uuid.uuid4()), "", None):
			self.assertEqual(provider.get_contact_status(reference), "unknown", reference)
			provider.withdraw_contact(reference)
		self.assertEqual(frappe.db.get_value(CARD, card.name, "first_name"), "_Test Own")


class TestWithdrawContact(PeopleProviderTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.workflow = make_workflow("_Test Provider Welcome", [{"trigger": CONNECTION_CARD}])
		cls.other_workflow = make_workflow("_Test Provider By Hand", [])

	def withdraw(self, reference: str) -> None:
		"""As a guest, who opens the link of the other app without a login."""
		frappe.set_user("Guest")
		provider.withdraw_contact(reference)
		frappe.set_user("Administrator")

	def test_withdrawing_stops_only_the_church_news_that_the_card_gave_and_closes_its_follow_up_once(self):
		card = self.process(
			self.receive(
				last_name="Withdraw",
				email="_test_provider_withdraw@example.com",
				phone="+1 555 010 4492",
				church_news=True,
			)
		)
		record([card.person], EMAIL, GIVEN, PASTORAL_CARE)
		follow_up = frappe.db.get_value(FOLLOW_UP_CARD, {"source_name": card.name, "workflow": self.workflow})
		self.assertEqual(frappe.db.get_value(FOLLOW_UP_CARD, follow_up, "status"), OPEN)

		self.withdraw(card.reference)
		rows = frappe.db.count("Cit Communication Consent", {"person": card.person})
		notices = frappe.db.count("Notification Log")
		self.withdraw(card.reference)

		self.assertEqual(frappe.db.count("Cit Communication Consent", {"person": card.person}), rows)
		self.assertEqual(frappe.db.count("Notification Log"), notices)
		self.assertEqual(frappe.db.get_value(FOLLOW_UP_CARD, follow_up, "status"), CLOSED)
		for channel in (EMAIL, SMS):
			self.assertEqual(
				latest_statuses([card.person], channel, CHURCH_NEWS), {card.person: WITHDRAWN}, channel
			)
		self.assertTrue(allowed(card.person, EMAIL, PASTORAL_CARE))
		self.assertFalse(
			frappe.db.exists("Cit Communication Consent", {"person": card.person, "channel": PHONE})
		)
		self.assertFalse(
			frappe.db.exists(
				"Cit Communication Consent", {"person": card.person, "purpose": ("is", "not set")}
			)
		)

	def test_withdrawing_a_card_without_church_news_keeps_the_church_news_given_before(self):
		card = self.process(self.receive(last_name="NoNews", email="_test_provider_no_news@example.com"))
		record([card.person], EMAIL, GIVEN, CHURCH_NEWS)

		self.withdraw(card.reference)

		self.assertTrue(allowed(card.person, EMAIL, CHURCH_NEWS))

	def test_withdrawing_stops_the_church_news_of_the_card_after_the_church_corrected_the_address(self):
		card = self.process(
			self.receive(last_name="Typo", email="_test_provider_tpyo@example.com", church_news=True)
		)
		person = frappe.get_doc("Cit Person", card.person)
		person.emails[0].email_address = "_test_provider_typo@example.com"
		person.save()
		self.assertTrue(allowed(card.person, EMAIL, CHURCH_NEWS))

		self.withdraw(card.reference)

		self.assertFalse(allowed(card.person, EMAIL, CHURCH_NEWS))

	def test_withdrawing_keeps_the_church_news_of_an_address_that_came_to_the_person_later(self):
		"""The card gave no yes for it, so the one that is there comes from the person."""
		phone, email = "+1 555 010 4496", "_test_provider_later@example.com"
		person = make_person("_Test Friend", "Later", phones=[{"phone_number": phone}])
		record([person.name], EMAIL, GIVEN, CHURCH_NEWS)
		card = self.process(self.receive(last_name="Later", phone=phone, email=email, church_news=True))
		self.assertEqual(card.person, person.name)
		person.reload()
		person.append("emails", {"email_address": email})
		person.save()

		self.withdraw(card.reference)

		self.assertTrue(allowed(person.name, EMAIL, CHURCH_NEWS))
		self.assertFalse(allowed(person.name, SMS, CHURCH_NEWS))

	def test_withdrawing_keeps_the_church_news_that_the_person_said_yes_to_again(self):
		"""The later yes is not from the card, whether it names Church News or no purpose."""
		phones = {CHURCH_NEWS: "+1 555 010 4494", None: "+1 555 010 4495"}
		for purpose, phone in phones.items():
			email = f"_test_provider_again_{phone[-1]}@example.com"
			card = self.process(self.receive(email=email, phone=phone, church_news=True))
			record([card.person], EMAIL, GIVEN, purpose)

			self.withdraw(card.reference)

			self.assertTrue(allowed(card.person, EMAIL, CHURCH_NEWS), purpose)
			self.assertFalse(allowed(card.person, SMS, CHURCH_NEWS), purpose)

	def test_withdrawing_at_once_stops_a_church_news_that_another_clock_dated_ahead(self):
		consented_at = str(add_to_date(now_datetime(), minutes=4))
		email = "_test_provider_ahead@example.com"
		card = self.process(self.receive(email=email, church_news=True, consented_at=consented_at))

		self.withdraw(card.reference)

		self.assertFalse(allowed(card.person, EMAIL, CHURCH_NEWS))

	def test_withdrawing_stops_the_church_news_of_a_card_that_staff_deleted(self):
		"""The person whom the card added is still there, and so is the yes that the card gave."""
		given = {"email": "_test_provider_deleted@example.com", "phone": "+1 555 010 4497"}
		card = self.process(self.receive(last_name="Deleted", church_news=True, **given))
		record([card.person], EMAIL, GIVEN, PASTORAL_CARE)
		frappe.delete_doc(FOLLOW_UP_CARD, frappe.db.get_value(FOLLOW_UP_CARD, {"source_name": card.name}))
		frappe.delete_doc(CARD, card.name)
		self.assertTrue(allowed(card.person, EMAIL, CHURCH_NEWS))

		self.withdraw(card.reference)

		for channel in (EMAIL, SMS):
			self.assertFalse(allowed(card.person, channel, CHURCH_NEWS), channel)
		self.assertTrue(allowed(card.person, EMAIL, PASTORAL_CARE))
		self.assertNotIn(card.name, self.get_deleted_cards())

	def test_withdrawing_a_deleted_card_whose_person_is_gone_changes_nothing_else(self):
		card = self.process(self.receive(last_name="Gone"))
		card.db_set("person", "_Test No Person")
		frappe.delete_doc(FOLLOW_UP_CARD, frappe.db.get_value(FOLLOW_UP_CARD, {"source_name": card.name}))
		frappe.delete_doc(CARD, card.name)
		notices = frappe.db.count("Notification Log")

		self.withdraw(card.reference)

		self.assertEqual(frappe.db.count("Notification Log"), notices)
		self.assertNotIn(card.name, self.get_deleted_cards())

	def test_withdrawing_leaves_follow_up_that_the_card_did_not_start(self):
		card = self.process(self.receive(last_name="Other"))
		by_hand = add_card(card.person, self.other_workflow, reason="_Test started by hand")

		self.withdraw(card.reference)

		self.assertEqual(
			frappe.db.get_value(FOLLOW_UP_CARD, by_hand, ["status", "reason"]),
			(OPEN, "_Test started by hand"),
		)

	def test_a_card_withdrawn_before_its_job_ran_is_empty_and_the_job_does_nothing(self):
		card = self.receive(email="_test_provider_early@example.com")

		self.withdraw(card.reference)
		card.process()  # the job read the card before the withdrawal

		self.assertEqual(
			frappe.db.get_value(CARD, card.name, ["status", "first_name", "email", "person"]),
			(CARD_WITHDRAWN, None, None, None),
		)
		self.assertFalse(frappe.db.exists("Cit Email Address", {"email_address": card.email}))
		self.assertEqual(provider.get_contact_status(card.reference), "gone")

	def test_a_contact_that_comes_again_after_its_withdrawal_fills_nothing_in(self):
		contact = make_contact(message="_Test Please call me.")
		first = provider.receive_contact(contact)
		self.withdraw(contact["reference"])
		self.enqueue_doc.reset_mock()

		self.assertEqual(provider.receive_contact(contact), first)

		self.enqueue_doc.assert_not_called()
		self.assertEqual(frappe.db.count(CARD, {"reference": contact["reference"]}), 1)
		self.assertIsNone(frappe.db.get_value(CARD, first["name"], "message"))

	def get_deleted_cards(self) -> list[str]:
		return frappe.get_all("Deleted Document", {"deleted_doctype": CARD}, pluck="deleted_name")

	def test_the_copy_of_a_card_that_staff_deleted_goes_when_the_contact_came_again(self):
		contact = make_contact()
		first = provider.receive_contact(contact)["name"]
		self.receive()  # so that Frappe does not give the number of the first card again
		frappe.delete_doc(CARD, first)
		self.assertIn(first, self.get_deleted_cards())
		self.assertNotEqual(provider.receive_contact(contact)["name"], first)

		self.withdraw(contact["reference"])

		self.assertNotIn(first, self.get_deleted_cards())

	def test_only_the_reference_of_a_deleted_card_reaches_its_copy(self):
		"""The cards of the website's own form have no reference. In a search, "%" and "_" stand for any text."""
		card = self.receive()
		card.db_set("connected_site", "")  # a form can save an empty field as a text
		own = {"doctype": CARD, "first_name": "_Test Own", "last_name": "Form"}
		for name in (card.name, frappe.get_doc(own).insert(ignore_permissions=True).name):
			frappe.delete_doc(CARD, name)
		copies = self.get_deleted_cards()

		wildcards = ("%", "%" * 36, "_" * 36, f"{card.reference[:-1]}_", f"{card.reference}%")
		for reference in (None, "", *wildcards, card.name, "null", str(uuid.uuid4())):
			self.withdraw(reference)
		self.assertEqual(self.get_deleted_cards(), copies)

		self.withdraw(card.reference.upper())
		self.assertEqual(len(self.get_deleted_cards()), len(copies) - 1)

	def get_locks(self, run) -> list[tuple]:
		"""(doctype, filters) of each row that *run* locks, in order."""
		with patch.object(frappe.db, "get_values", wraps=frappe.db.get_values) as get_values:
			run()
		return [read.args[:2] for read in get_values.mock_calls if read.kwargs.get("for_update")]

	def test_withdrawals_and_removals_at_once_wait_for_each_other(self):
		"""Each locks a row that they share, before anything else, so none holds what the other needs."""
		card = self.process(self.receive(last_name="At Once"))

		withdrawal = self.get_locks(lambda: self.withdraw(card.reference))
		removal = self.get_locks(lambda: anonymize(card.person))

		self.assertEqual(withdrawal[:2], [("DocType", CARD), (CARD, {"reference": card.reference})])
		self.assertEqual(removal[0], ("DocType", CARD))

	def test_a_removal_takes_the_name_off_the_consent_of_a_withdrawal_that_it_waited_for(self):
		"""Its transaction is older than that consent, so the reads of the removal do not show it."""
		email = "_test_provider_removed@example.com"
		card = self.process(self.receive(last_name="Removed", email=email, church_news=True))
		self.withdraw(card.reference)
		consent = "Cit Communication Consent"

		def get_older_records(person: str) -> list:
			return [record for record in linked_records(person) if record.doctype != consent]

		with patch("churchit.cit_people.privacy.linked_records", get_older_records):
			anonymize(card.person)

		names = frappe.get_all(consent, filters={"person": card.person}, pluck="person_name")
		self.assertEqual(names, [ANONYMIZED] * 2)

	def test_a_withdrawal_that_waited_for_the_cards_job_fails_and_changes_nothing(self):
		"""Its transaction is older than what the job made, so it would leave the follow-up as it is."""
		card = self.process(self.receive(last_name="Stale"))
		locked = provider.get_card(card.reference)
		before_the_job = frappe._dict(locked, status="New", person=None)

		with (
			patch.object(provider, "get_card", side_effect=[locked, before_the_job]) as get_card,
			self.assertRaises(frappe.DocumentLockedError),
		):
			provider.withdraw_contact(card.reference)

		self.assertEqual(get_card.call_args_list[0], call(card.reference, for_update=True))
		self.assertEqual(frappe.db.get_value(CARD, card.name, "status"), "Processed")


class TestCardKeepers(PeopleProviderTestCase):
	"""The bell notices of the logins that look after the cards of a church."""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.root, cls.branch_a, cls.branch_b = make_two_churches()
		cls.addClassCleanup(frappe.clear_cache)
		cls.manager, cls.editor, cls.manager_b, cls.staff, cls.left = cls.logins = [
			ensure_user(f"_test_keeper_{name}@example.com", name, roles=(role,))
			for name, role in (
				("manager", "Church Manager"),
				("editor", "Church People Editor"),
				("manager_b", "Church Manager"),
				("staff", "Church Staff"),
				("left", "Church Manager"),
			)
		]
		set_user_church(cls.manager, cls.branch_a)
		set_user_church(cls.manager_b, cls.branch_b)
		# A new login starts limited to the main church. This one sees every church.
		frappe.db.delete("User Permission", {"user": cls.editor})
		frappe.clear_cache(user=cls.editor)
		frappe.db.set_value("User", cls.left, "enabled", 0)

	def get_notices(self) -> list[tuple]:
		"""(login, text, what the notice opens) of each notice to the logins of this test."""
		return sorted(
			frappe.get_all(
				"Notification Log",
				filters={"for_user": ("in", self.logins)},
				fields=["for_user", "subject", "document_type", "document_name"],
				as_list=True,
			)
		)

	def assertTold(self, text: str, doctype: str, name: str) -> None:
		"""Only the enabled logins with one of the two roles that see the cards of branch A have a notice."""
		self.assertEqual(
			self.get_notices(), [(user, text, doctype, name) for user in (self.editor, self.manager)]
		)

	def test_they_hear_of_a_contact_that_started_no_follow_up(self):
		"""The login of the person who asked, when they were signed in, does not stay on the notices."""
		frappe.set_user(self.staff)
		card = self.process(self.receive(church=self.branch_a, last_name="Alone"))

		self.assertTold(NO_FOLLOW_UP, CARD, card.name)
		self.assertEqual(
			set(frappe.get_all("Notification Log", {"document_name": card.name}, pluck="owner")), {"Guest"}
		)

	def test_they_hear_when_only_an_earlier_contact_has_a_follow_up(self):
		triggers = [{"trigger": CONNECTION_CARD}]
		workflow = make_workflow("_Test Keepers Welcome", triggers, church=self.branch_a)
		same = {"last_name": "Twice", "email": "_test_keepers_twice@example.com", "church": self.branch_a}

		first = self.process(self.receive(**same))
		self.assertEqual(self.get_notices(), [])

		second = self.process(self.receive(**same))
		self.assertEqual(second.person, first.person)
		self.assertEqual(frappe.db.count(FOLLOW_UP_CARD, {"person": first.person, "workflow": workflow}), 1)
		self.assertTold(NO_FOLLOW_UP, CARD, second.name)

	def test_a_card_of_the_websites_own_form_tells_nobody(self):
		own = {"doctype": CARD, "first_name": "_Test Own", "last_name": "Form", "church": self.branch_a}
		self.process(frappe.get_doc(own).insert(ignore_permissions=True))

		self.assertEqual(self.get_notices(), [])

	def test_they_read_that_a_person_took_their_contact_back(self):
		card = self.process(self.receive(church=self.branch_a, last_name="Back"))
		provider.withdraw_contact(card.reference)
		self.assertTold(TAKEN_BACK_PERSON_STAYS, "Cit Person", card.person)

		frappe.db.delete("Notification Log")
		waiting = self.receive(church=self.branch_a, last_name="Waiting")
		provider.withdraw_contact(waiting.reference)
		self.assertTold(TAKEN_BACK, CARD, waiting.name)

	def test_they_read_it_once_also_when_they_deleted_the_card(self):
		card = self.process(self.receive(church=self.branch_a, last_name="Deleted"))
		frappe.delete_doc(CARD, card.name)
		frappe.db.delete("Notification Log")

		for _time in range(2):
			provider.withdraw_contact(card.reference)

		self.assertTold(TAKEN_BACK_PERSON_STAYS, "Cit Person", card.person)

	def test_the_church_where_the_person_is_now_reads_that_they_stay(self):
		"""Only its staff can remove their personal data, also when the card came to another church."""
		for last_name, is_deleted in (("Moved", False), ("Moved Deleted", True)):
			card = self.process(self.receive(church=self.branch_a, last_name=last_name))
			frappe.db.set_value("Cit Person", card.person, "church", self.branch_b)
			if is_deleted:
				frappe.delete_doc(CARD, card.name)
			frappe.db.delete("Notification Log")

			provider.withdraw_contact(card.reference)

			opens = (TAKEN_BACK_PERSON_STAYS, "Cit Person", card.person)
			told = [(user, *opens) for user in (self.editor, self.manager_b)]
			self.assertEqual(self.get_notices(), told, last_name)

	def test_removing_the_persons_data_tells_nobody(self):
		"""Somebody of the church did it, so nobody has to hear of it."""
		card = self.process(self.receive(church=self.branch_a, last_name="Removed"))
		anonymize(card.person)

		self.assertEqual(self.get_notices(), [])

	def test_the_system_managers_hear_when_nobody_looks_after_the_cards(self):
		frappe.db.delete("Has Role", {"role": ("in", CARD_KEEPER_ROLES)})
		card = self.process(self.receive(church=self.branch_a, last_name="Nobody"))

		self.assertEqual(self.get_notices(), [])
		notices = {"document_name": card.name, "for_user": "Administrator"}
		self.assertEqual(frappe.get_all("Notification Log", notices, pluck="subject"), [NO_FOLLOW_UP])

	def test_each_of_them_reads_it_in_their_language(self):
		module = "churchit.cit_people.doctype.cit_connection_card.cit_connection_card"
		languages = {self.manager: "de", self.editor: "sw"}
		with (
			patch(f"{module}._", side_effect=lambda text, lang=None: f"{lang}: {text}"),
			patch(f"{module}.get_user_lang", side_effect=lambda user: languages.get(user, "en")),
		):
			tell_card_keepers(self.branch_a, NO_FOLLOW_UP, CARD, "_test-keepers-card")

		self.assertEqual(
			[(user, text) for user, text, *_opens in self.get_notices()],
			[(self.editor, f"sw: {NO_FOLLOW_UP}"), (self.manager, f"de: {NO_FOLLOW_UP}")],
		)


class TestMemberLookups(PeopleProviderTestCase):
	def make_member(self, user: str, birth_date=None) -> str:
		ensure_user(user, "_Test Provider")
		life_events = [{"event_type": BIRTH, "date": birth_date}] if birth_date else []
		return make_person("_Test Provider", "Member", user=user, life_events=life_events).name

	def test_a_member_is_an_adult_from_the_birthday_that_people_settings_names(self):
		"""The same logins, also after the church changed the number."""
		birth_dates = ("2005-06-15", "2005-06-16", "2008-06-15", "2008-06-16")
		users = [f"_test_provider_born_{birth_date}@example.com" for birth_date in birth_dates]
		for user, birth_date in zip(users, birth_dates, strict=True):
			self.make_member(user, birth_date)

		for adult_age, adults in ((18, 3), (21, 1), (18, 3)):
			frappe.db.set_single_value("Cit People Settings", "adult_age", adult_age)
			with patch("churchit.cit_people.derived.nowdate", return_value="2026-06-15"):
				statuses = [provider.get_age_status(user) for user in users]

			self.assertEqual(provider.get_adult_age(), adult_age)
			self.assertEqual(statuses, ["adult"] * adults + ["minor"] * (4 - adults), adult_age)

	def test_without_a_birth_date_only_a_child_has_a_known_age(self):
		"""Of a login without a Person, the church knows nothing."""
		person = self.make_member("_test_provider_no_birth@example.com")
		self.assertIsNone(provider.get_age_status("_test_provider_no_birth@example.com"))
		frappe.db.set_value("Cit Person", person, "life_stage", CHILD)
		self.assertEqual(provider.get_age_status("_test_provider_no_birth@example.com"), "minor")

		ensure_user("_test_provider_no_person@example.com", "_Test Provider")
		self.assertIsNone(provider.get_age_status("_test_provider_no_person@example.com"))

	def test_send_push_says_whether_a_browser_took_it(self):
		with patch("churchit.cit_communications.push.send_push", side_effect=[2, 0]) as send:
			self.assertTrue(
				provider.send_push("_test@example.com", "3 friends", "Pray today.", "/evangelize")
			)
			self.assertFalse(
				provider.send_push("_test@example.com", "3 friends", "Pray today.", "/evangelize")
			)

		send.assert_called_with("_test@example.com", "3 friends", "Pray today.", "/evangelize")


class TestChurchLookups(PeopleProviderTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.root, cls.branch_a, cls.branch_b = make_two_churches()
		cls.addClassCleanup(frappe.clear_cache)
		cls.leader = ensure_user("_test_provider_leader_a@example.com", "LeaderA", roles=("Church Manager",))
		make_person("_Test Provider", "Leader A", church=cls.branch_a, user=cls.leader)

	def set_church(self, church: str, **values) -> None:
		frappe.db.set_value("Cit Church", church, values)
		frappe.clear_document_cache("Cit Church", church)
		self.addCleanup(frappe.clear_document_cache, "Cit Church", church)

	def get_church_names(self) -> list[str]:
		return [church["name"] for church in provider.get_churches()]

	def test_every_church_is_listed_the_main_church_first_and_says_whether_it_is_public(self):
		self.set_church(self.branch_a, publish=1)
		self.set_church(self.branch_b, publish=0)

		churches = {church.pop("name"): church for church in provider.get_churches()}

		self.assertEqual(next(iter(churches)), self.root)
		for name, is_public in ((self.branch_a, True), (self.branch_b, False)):
			title = frappe.db.get_value("Cit Church", name, "church_name")
			self.assertEqual(churches[name], {"title": title, "is_public": is_public})
			self.assertIsInstance(churches[name]["is_public"], bool)

	def test_a_login_that_reads_the_cards_leads_the_churches_that_it_may_see(self):
		staff = ensure_user("_test_provider_staff@example.com", "Staff", roles=("Church Staff",))
		# A new login starts limited to the main church. This one sees every church.
		frappe.db.delete("User Permission", {"user": staff})
		frappe.clear_cache(user=staff)

		self.assertEqual(provider.get_leader_churches(self.leader), [self.branch_a])
		for user in (staff, "Administrator"):
			self.assertEqual(provider.get_leader_churches(user), self.get_church_names(), user)

	def test_a_login_that_may_not_read_the_cards_leads_no_church(self):
		"""Not with a church of its own, and not with one card that somebody assigned to it, which shares it."""
		member = ensure_user("_test_provider_member@example.com", "Member")
		set_user_church(member, self.branch_a)
		card = self.receive(church=self.branch_a)
		frappe.share.add_docshare(CARD, card.name, member, flags={"ignore_share_permission": True})

		self.assertTrue(frappe.has_permission(CARD, "read", doc=card.name, user=member))
		for user in (member, "Guest", "_test_provider_nobody@example.com"):
			self.assertEqual(provider.get_leader_churches(user), [], user)

	def test_a_member_has_the_church_of_their_person(self):
		self.assertEqual(provider.get_member_church(self.leader), self.branch_a)
		self.assertIsNone(provider.get_member_church("_test_provider_nobody@example.com"))

	def test_a_contact_without_a_church_belongs_to_the_main_church(self):
		"""Also when a member of another church is signed in, whose own records get that church."""
		frappe.set_user(self.leader)
		self.assertEqual(self.receive(church=None).church, self.root)

	def test_a_login_without_a_person_belongs_to_its_own_church(self):
		login = ensure_user("_test_provider_login@example.com", "Login")
		set_user_church(login, self.branch_b)
		self.addCleanup(frappe.set_user, "Administrator")

		for asked_by in ("Administrator", "Guest", self.leader):
			frappe.set_user(asked_by)
			self.assertEqual(provider.get_member_church(login), self.branch_b)
			self.assertIsNone(provider.get_member_church("Administrator"))

	def test_an_empty_login_is_nobody(self):
		"""Not the leader who is signed in, and not one of the many people who have no login."""
		child = make_person("_Test Provider", "No Login", church=self.branch_a).name
		frappe.db.set_value("Cit Person", child, "life_stage", CHILD)
		frappe.set_user(self.leader)

		for user in (None, ""):
			self.assertEqual(provider.get_leader_churches(user), [], user)
			self.assertIsNone(provider.get_member_church(user), user)
			self.assertIsNone(provider.get_age_status(user), user)

	def test_one_church_means_every_church(self):
		force_single_church()
		self.assertEqual(provider.get_leader_churches(self.leader), self.get_church_names())

	def test_only_a_public_church_has_a_contact_line(self):
		"""It goes on a public page. Without a church, it is the line of the main church."""
		lines = {}
		for index, (church, publish) in enumerate(((self.root, 1), (self.branch_a, 1), (self.branch_b, 0))):
			email = f"_test_provider_church_{index}@example.com"
			self.set_church(church, publish=publish, phone="+1 555 010 4493", email=email)
			name = frappe.db.get_value("Cit Church", church, "church_name")
			lines[church] = f"{name} · +1 555 010 4493 · {email}"

		for church, line in (
			(self.root, lines[self.root]),
			(None, lines[self.root]),
			(self.branch_a, lines[self.branch_a]),
			(self.branch_b, None),
			("_test-no-such-church", None),
		):
			self.assertEqual(provider.get_contact_line(church), line, church)

		self.set_church(self.root, publish=0)
		for church, line in ((self.root, None), (None, None), (self.branch_a, lines[self.branch_a])):
			self.assertEqual(provider.get_contact_line(church), line, church)

	def test_no_contact_line_without_a_phone_or_email(self):
		self.set_church(self.root, publish=1, phone=None, email=None)
		frappe.db.set_single_value("Contact Us Settings", {"phone": None, "email_id": None})
		frappe.clear_document_cache("Contact Us Settings", "Contact Us Settings")
		self.addCleanup(frappe.clear_document_cache, "Contact Us Settings", "Contact Us Settings")

		self.assertIsNone(provider.get_contact_line(None))
