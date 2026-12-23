# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

import frappe
from frappe.exceptions import PermissionError, ValidationError
from frappe.tests.utils import FrappeTestCase

from churchit.cit_people.test_household import make_protected_household, set_adult_age
from churchit.contacts import (
	create_default_contact_types,
	format_phone_number,
	get_emails_for,
	get_mailing_address,
	get_primary_address,
	get_primary_email,
	get_primary_emails,
	get_primary_phone,
	get_text_numbers,
	mailing_address,
	pick,
	primary_address,
	primary_email,
	primary_email_query,
	primary_phone,
	primary_phone_query,
	search_holders,
)
from churchit.tests.helpers import RollbackEachTest, ensure_user, make_address, make_person, make_restriction


class TestPick(FrappeTestCase):
	"""Reading contact values off an in-memory document."""

	def _person(self, emails=(), phones=(), addresses=()):
		person = frappe.new_doc("Cit Person")
		for email, is_primary in emails:
			person.append("emails", {"email_address": email, "is_primary": is_primary})
		for phone, is_primary in phones:
			person.append("phones", {"phone_number": phone, "is_primary": is_primary})
		for address, is_primary, is_mailing in addresses:
			person.append(
				"addresses", {"address": address, "is_primary": is_primary, "is_mailing_address": is_mailing}
			)
		return person

	def test_pick_prefers_the_flagged_row_then_the_first(self):
		rows = [frappe._dict(value="a", is_primary=0), frappe._dict(value="b", is_primary=1)]
		self.assertEqual(pick(rows, "value"), "b")
		self.assertEqual(pick([frappe._dict(value="a", is_primary=0)], "value"), "a")
		self.assertIsNone(pick([], "value"))

	def test_primary_helpers_read_the_flagged_rows(self):
		person = self._person(
			emails=[("one@example.com", 0), ("two@example.com", 1)],
			phones=[("111", 1), ("222", 0)],
			addresses=[("ADDR-1", 1, 0), ("ADDR-2", 0, 1)],
		)
		self.assertEqual(primary_email(person), "two@example.com")
		self.assertEqual(primary_phone(person), "111")
		self.assertEqual(primary_address(person), "ADDR-1")
		self.assertEqual(mailing_address(person), "ADDR-2")

	def test_mailing_address_falls_back_to_the_primary(self):
		self.assertEqual(mailing_address(self._person(addresses=[("ADDR-1", 1, 0)])), "ADDR-1")
		self.assertIsNone(mailing_address(self._person()))


class TestContactLookups(RollbackEachTest):
	"""Lookups and report subqueries against saved records."""

	def setUp(self):
		super().setUp()
		self.home = make_address("_Test Home").name
		self.box = make_address("_Test PO Box").name
		self.person = make_person("_Test Lookup", "Person")
		self.person.append("emails", {"email_address": "work@example.com"})
		self.person.append("emails", {"email_address": "home@example.com", "is_primary": 1})
		self.person.append("phones", {"phone_number": "555-0100", "is_primary": 1})
		self.person.append("addresses", {"address": self.home, "is_primary": 1})
		self.person.append("addresses", {"address": self.box, "is_mailing_address": 1})
		self.person.save(ignore_permissions=True)
		self.emailless = make_person("_Test Lookup", "Emailless")

	def test_single_record_lookups(self):
		self.assertEqual(get_primary_email("Cit Person", self.person.name), "home@example.com")
		self.assertEqual(get_primary_phone("Cit Person", self.person.name), "555-0100")
		self.assertEqual(get_primary_address("Cit Person", self.person.name), self.home)
		self.assertEqual(get_mailing_address("Cit Person", self.person.name), self.box)
		self.assertIsNone(get_primary_email("Cit Person", self.emailless.name))
		self.assertIsNone(get_primary_email("Cit Person", None))

	def test_mailing_lookup_falls_back_to_primary(self):
		person = make_person("_Test Lookup", "Home Only")
		person.append("addresses", {"address": self.home})
		person.save(ignore_permissions=True)
		self.assertEqual(get_mailing_address("Cit Person", person.name), self.home)

	def test_bulk_email_map_skips_records_without_email(self):
		by_person = get_primary_emails("Cit Person", [self.person.name, self.emailless.name, None])
		self.assertEqual(by_person, {self.person.name: "home@example.com"})
		self.assertEqual(get_primary_emails("Cit Person", []), {})

	def test_report_subqueries_resolve_the_primary_value(self):
		Person = frappe.qb.DocType("Cit Person")
		row = (
			frappe.qb.from_(Person)
			.select(
				primary_email_query(Person).as_("email"),
				primary_phone_query(Person).as_("phone"),
			)
			.where(Person.name == self.person.name)
			.run(as_dict=True)
		)[0]
		self.assertEqual(row.email, "home@example.com")
		self.assertEqual(row.phone, "555-0100")

	def test_subqueries_reject_doctypes_without_contact_tables(self):
		with self.assertRaises(ValidationError):
			primary_email_query(frappe.qb.DocType("User"), parenttype="User")

	def test_get_emails_for_returns_found_and_missing(self):
		result = get_emails_for("Cit Person", frappe.as_json([self.person.name, self.emailless.name]))
		self.assertEqual(result, {"emails": ["home@example.com"], "missing": [self.emailless.name]})

	def test_get_emails_for_gives_the_unrestricted_adult_for_a_protected_child(self):
		set_adult_age(18)
		_family, _father, mother, son = make_protected_household()
		self.assertEqual(
			get_emails_for("Cit Person", [son, mother]),
			{"emails": ["_test_protected_mother@example.com"], "missing": []},
		)

		make_restriction(son, mother)
		self.assertEqual(get_emails_for("Cit Person", [son]), {"emails": [], "missing": [son]})

	def test_get_emails_for_enforces_read_permission(self):
		frappe.set_user(ensure_user("_test_contact_nobody@example.com", "_Test Nobody", roles=()))
		with self.assertRaises(PermissionError):
			get_emails_for("Cit Person", [self.person.name])

	def test_get_emails_for_rejects_other_doctypes(self):
		with self.assertRaises(ValidationError):
			get_emails_for("User", ["Administrator"])


class TestValidateContactTables(RollbackEachTest):
	"""The normalisation every contact-carrying doctype runs in validate()."""

	def _person(self, name, emails=(), addresses=()):
		person = make_person("_Test Validate", name)
		for row in emails:
			person.append("emails", row)
		for row in addresses:
			person.append("addresses", row)
		person.save(ignore_permissions=True)
		return person

	def test_values_are_trimmed(self):
		person = self._person("Trim", emails=[{"email_address": "  padded@example.com  "}])
		self.assertEqual(person.emails[0].email_address, "padded@example.com")

	def test_duplicates_are_rejected_case_insensitively(self):
		with self.assertRaises(ValidationError):
			self._person(
				"Dupe",
				emails=[{"email_address": "same@example.com"}, {"email_address": "SAME@example.com"}],
			)

	def test_first_row_becomes_primary_when_none_is_flagged(self):
		person = self._person(
			"Default", emails=[{"email_address": "a@example.com"}, {"email_address": "b@example.com"}]
		)
		self.assertEqual([row.is_primary for row in person.emails], [1, 0])

	def test_newly_ticked_row_wins_over_the_previous_primary(self):
		person = self._person(
			"Switch",
			emails=[{"email_address": "a@example.com", "is_primary": 1}, {"email_address": "b@example.com"}],
		)
		# Tick the second row without unticking the first, as a portal form would.
		person.emails[1].is_primary = 1
		person.save(ignore_permissions=True)
		self.assertEqual([row.is_primary for row in person.emails], [0, 1])

	def test_last_flagged_row_wins_on_a_new_record(self):
		person = self._person(
			"Both",
			emails=[
				{"email_address": "a@example.com", "is_primary": 1},
				{"email_address": "b@example.com", "is_primary": 1},
			],
		)
		self.assertEqual([row.is_primary for row in person.emails], [0, 1])

	def test_mailing_flag_is_single_but_not_defaulted(self):
		home = make_address("_Test Validate Home").name
		box = make_address("_Test Validate Box").name
		person = self._person("Mail", addresses=[{"address": home}, {"address": box}])
		self.assertEqual([row.is_mailing_address for row in person.addresses], [0, 0])

		person.addresses[0].is_mailing_address = 1
		person.addresses[1].is_mailing_address = 1
		person.save(ignore_permissions=True)
		self.assertEqual([row.is_mailing_address for row in person.addresses], [0, 1])

	def test_notification_address_mirrors_only_the_primary_email(self):
		person = self._person(
			"Notify",
			emails=[{"email_address": "a@example.com"}, {"email_address": "b@example.com", "is_primary": 1}],
		)
		self.assertEqual([row.notification_address for row in person.emails], [None, "b@example.com"])

	def test_a_new_address_on_a_bounced_row_unticks_email_bounced(self):
		person = self._person("Bounced", emails=[{"email_address": "old@example.com"}])
		frappe.db.set_value("Cit Email Address", person.emails[0].name, "is_bounced", 1)
		person.reload()

		person.emails[0].email_address = "new@example.com"
		person.save(ignore_permissions=True)

		self.assertEqual(frappe.db.get_value("Cit Email Address", person.emails[0].name, "is_bounced"), 0)

	def test_email_bounced_stays_while_the_address_is_the_same(self):
		person = self._person("Kept", emails=[{"email_address": "kept@example.com"}])
		frappe.db.set_value("Cit Email Address", person.emails[0].name, "is_bounced", 1)
		person.reload()

		person.emails[0].email_address = "KEPT@example.com"
		person.append("emails", {"email_address": "second@example.com", "is_bounced": 1})
		person.save(ignore_permissions=True)

		self.assertEqual([row.is_bounced for row in person.emails], [1, 1])


class TestContactDetailsBelongToOneRecord(RollbackEachTest):
	"""An unshared email or phone may sit on one record of each doctype only."""

	def setUp(self):
		super().setUp()
		self.holder = make_person("_Test Unique", "Holder")
		self.holder.append("emails", {"email_address": "unique.holder@example.com"})
		self.holder.append("phones", {"phone_number": "+1 (202) 555-0147"})
		self.holder.save(ignore_permissions=True)

	def _person_with(self, name, **row):
		fieldname = "emails" if "email_address" in row else "phones"
		person = frappe.new_doc("Cit Person")
		person.update({"first_name": "_Test Unique", "last_name": name})
		person.append(fieldname, row)
		return person.insert(ignore_permissions=True)

	def test_an_email_already_on_another_person_is_refused(self):
		with self.assertRaises(ValidationError) as caught:
			self._person_with("Copy", email_address="UNIQUE.HOLDER@example.com")
		self.assertIn(self.holder.full_name, str(caught.exception))

	def test_a_phone_matches_however_it_is_formatted(self):
		with self.assertRaises(ValidationError):
			self._person_with("Copy", phone_number="12025550147")

	def test_a_phone_with_extra_digits_is_a_different_number(self):
		self._person_with("Extension", phone_number="+1 (202) 555-01470")

	def test_a_row_shared_from_the_holder_may_repeat_it(self):
		person = self._person_with(
			"Spouse",
			email_address="unique.holder@example.com",
			shared_from=self.holder.name,
			shared_from_type="Cit Person",
		)
		self.holder.save(ignore_permissions=True)
		self.assertEqual(person.emails[0].shared_from, self.holder.name)
		self.assertEqual(person.emails[0].shared_from_type, "Cit Person")

	def test_several_people_may_share_with_one_holder(self):
		for name in ("Spouse", "Child"):
			self._person_with(
				name,
				email_address="unique.holder@example.com",
				shared_from=self.holder.name,
				shared_from_type="Cit Person",
			)

	def test_shared_from_must_name_a_record_that_has_it(self):
		other = make_person("_Test Unique", "Other")
		with self.assertRaises(ValidationError):
			self._person_with(
				"Copy",
				email_address="unique.holder@example.com",
				shared_from=other.name,
				shared_from_type="Cit Person",
			)

	def test_a_row_may_not_be_shared_from_its_own_record(self):
		self.holder.emails[0].shared_from = self.holder.name
		with self.assertRaises(ValidationError):
			self.holder.save(ignore_permissions=True)

	def test_a_family_may_hold_a_members_email(self):
		family = frappe.get_doc({"doctype": "Cit Family", "family_name": "_Test Unique"})
		family.append("emails", {"email_address": "unique.holder@example.com"})
		family.insert(ignore_permissions=True)

	def test_an_existing_duplicate_does_not_block_sharing_another_row(self):
		spouse = self._person_with("Spouse", phone_number="+1 (202) 555-0198")
		# Saved before the rule existed: each holds the other's phone unshared.
		for parent, number in ((spouse.name, "+1 (202) 555-0147"), (self.holder.name, "+1 (202) 555-0198")):
			frappe.get_doc(
				{
					"doctype": "Cit Phone Number",
					"parenttype": "Cit Person",
					"parentfield": "phones",
					"parent": parent,
					"phone_number": number,
					"phone_type": "Mobile",
					"shared_from_type": "Cit Person",
					"idx": 2,
				}
			).db_insert()
		spouse.reload()
		spouse.phones[1].shared_from = self.holder.name
		spouse.save(ignore_permissions=True)
		self.holder.reload()
		self.holder.phones[1].shared_from = spouse.name
		self.holder.save(ignore_permissions=True)

	def test_clearing_shared_from_checks_the_row_again(self):
		person = self._person_with(
			"Spouse",
			email_address="unique.holder@example.com",
			shared_from=self.holder.name,
			shared_from_type="Cit Person",
		)
		person.emails[0].shared_from = None
		with self.assertRaises(ValidationError):
			person.save(ignore_permissions=True)

	def test_shared_from_search_offers_only_other_holders(self):
		spouse = self._person_with(
			"Spouse",
			email_address="unique.holder@example.com",
			shared_from=self.holder.name,
			shared_from_type="Cit Person",
		)
		make_person("_Test Unique", "Other")

		def search(txt, parent):
			filters = {
				"child_doctype": "Cit Email Address",
				"value": "unique.holder@example.com",
				"parent": parent,
			}
			return [row[0] for row in search_holders("Cit Person", txt, "name", 0, 20, filters)]

		self.assertEqual(sorted(search("", "new-person-1")), sorted([self.holder.name, spouse.name]))
		self.assertEqual(search("", spouse.name), [self.holder.name])
		self.assertEqual(search("Spouse", "new-person-1"), [spouse.name])

	def test_the_holder_is_not_named_to_someone_who_may_not_read_it(self):
		# A desk user who cannot read people; a portal member may not add a person at all.
		treasurer = ensure_user(
			"_test_contact_treasurer@example.com", "_Test Treasurer", roles=("Church Finance",)
		)
		frappe.set_user(treasurer)
		with self.assertRaises(ValidationError) as caught:
			self._person_with("Copy", email_address="unique.holder@example.com")
		self.assertNotIn(self.holder.full_name, str(caught.exception))
		self.assertIn("another Person record", str(caught.exception))


class TestDefaultContactTypes(FrappeTestCase):
	def test_seeding_is_idempotent(self):
		create_default_contact_types()
		before = (
			frappe.db.count("Cit Email Type"),
			frappe.db.count("Cit Phone Type"),
			frappe.db.count("Cit Address Type"),
		)
		create_default_contact_types()
		self.assertEqual(
			(
				frappe.db.count("Cit Email Type"),
				frappe.db.count("Cit Phone Type"),
				frappe.db.count("Cit Address Type"),
			),
			before,
		)
		for doctype, name in (
			("Cit Email Type", "Home"),
			("Cit Phone Type", "Mobile"),
			("Cit Address Type", "Other"),
		):
			self.assertTrue(frappe.db.exists(doctype, name))


class TestPhoneDigits(RollbackEachTest):
	def test_each_phone_keeps_its_digits(self):
		person = make_person("_Test Digits", "Kept", phones=[{"phone_number": "+1 (217) 555-0210"}])
		self.assertEqual(person.phones[0].digits, "12175550210")

		person.phones[0].phone_number = "217.555.0211"
		person.save()
		self.assertEqual(
			frappe.db.get_value("Cit Phone Number", person.phones[0].name, "digits"), "2175550211"
		)


class TestPhoneFormat(RollbackEachTest):
	"""Phone numbers saved in the standard format of their country."""

	def setUp(self):
		super().setUp()
		self.addCleanup(frappe.db.set_default, "country", frappe.db.get_default("country"))
		frappe.db.set_default("country", "United States")

	def test_a_number_in_the_site_country_takes_the_national_format(self):
		for typed in ("2175550215", "217.555.0215", "(217)-555-0215"):
			self.assertEqual(format_phone_number(typed), "(217) 555-0215")

	def test_the_digits_never_change(self):
		self.assertEqual(format_phone_number("+1 217 555 0215"), "+1 217-555-0215")
		self.assertEqual(format_phone_number("12175550215"), "+1 217-555-0215")
		self.assertEqual(format_phone_number("+44 20 7946 0958"), "+44 20 7946 0958")
		self.assertEqual(format_phone_number("217 555 0215 x12"), "(217) 555-0215 ext. 12")

	def test_a_number_that_is_not_valid_stays_as_typed(self):
		for typed in ("1112221234", "555-0199", "020 7946 0958", "", None):
			self.assertEqual(format_phone_number(typed), typed)

	def test_a_saved_number_is_formatted(self):
		person = make_person("_Test Format", "Saved", phones=[{"phone_number": "2175550216"}])
		self.assertEqual(person.phones[0].phone_number, "(217) 555-0216")
		self.assertEqual(person.phones[0].digits, "2175550216")
		self.assertEqual(person.primary_phone, "(217) 555-0216")


class TestReceivesTexts(RollbackEachTest):
	"""Which phone numbers get texts."""

	def setUp(self):
		super().setUp()
		frappe.db.set_value("Cit Phone Type", "Home", "receives_texts", 0)
		frappe.db.set_value("Cit Phone Type", "Mobile", "receives_texts", 1)
		frappe.db.set_value("Cit Phone Type", "Work", "receives_texts", 1)

	def _person(self, *phones):
		return make_person("_Test Texts", "Person", phones=list(phones))

	def test_a_new_number_takes_its_types_default(self):
		person = self._person(
			{"phone_number": "555 010 0301", "phone_type": "Mobile"},
			{"phone_number": "555 010 0302", "phone_type": "Home"},
		)
		self.assertEqual([row.receives_texts for row in person.phones], [1, 0])

	def test_a_changed_tick_stays_until_the_type_changes(self):
		person = self._person({"phone_number": "555 010 0303", "phone_type": "Mobile"})
		person.phones[0].receives_texts = 0
		person.save()
		self.assertEqual(person.phones[0].receives_texts, 0)

		person.phones[0].phone_type = "Work"
		person.save()
		self.assertEqual(person.phones[0].receives_texts, 1)

	def test_a_tick_set_with_its_type_is_kept_on_a_new_number(self):
		person = self._person(
			{
				"phone_number": "555 010 0304",
				"phone_type": "Mobile",
				"receives_texts": 0,
				"texts_from_type": "Mobile",
			}
		)
		self.assertEqual(person.phones[0].receives_texts, 0)

	def test_texts_go_to_another_number_only_when_asked(self):
		person = self._person(
			{"phone_number": "555 010 0305", "phone_type": "Home", "is_primary": 1},
			{"phone_number": "555 010 0306", "phone_type": "Mobile"},
		)
		self.assertEqual(get_text_numbers("Cit Person", [person.name]), {})
		self.assertEqual(
			get_text_numbers("Cit Person", [person.name], use_other_numbers=True),
			{person.name: "555 010 0306"},
		)

		person.phones[0].receives_texts = 1
		person.save()
		self.assertEqual(get_text_numbers("Cit Person", [person.name]), {person.name: "555 010 0305"})
