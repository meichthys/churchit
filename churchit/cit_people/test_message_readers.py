# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

import frappe
from frappe.utils import add_days, nowdate

from churchit.cit_communications.doctype.cit_communication_consent.cit_communication_consent import EMAIL, SMS
from churchit.cit_people.household import ADULT
from churchit.cit_people.message_readers import (
	get_household_members,
	get_message_emails,
	get_message_readers,
)
from churchit.cit_people.test_household import born, make_protected_household, set_adult_age
from churchit.contacts import EMAIL_DOCTYPE, PHONE_DOCTYPE
from churchit.tests.helpers import RollbackEachTest, make_person, make_restriction


class TestMessageReaders(RollbackEachTest):
	"""Who gets the messages meant for a child whom a Pickup Restriction protects."""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		set_adult_age(18)
		cls.family, cls.father, cls.mother, cls.son = make_protected_household()
		cls.restriction = frappe.db.get_value("Cit Pickup Restriction", {"child": cls.son})

	def restrict(self, **values):
		frappe.db.set_value("Cit Pickup Restriction", self.restriction, values)

	def readers(self):
		return get_message_readers([self.son], EMAIL)[self.son]

	def test_the_unrestricted_adults_get_the_childs_messages_and_everyone_else_their_own(self):
		self.assertEqual(
			get_message_readers([self.son, self.father, self.mother], EMAIL),
			{self.son: [self.mother], self.father: [self.father], self.mother: [self.mother]},
		)

	def test_a_typed_name_closes_the_childs_own_address_too(self):
		self.restrict(restricted_person=None, restricted_name="_Test Stranger")
		self.assertEqual(self.readers(), [self.father, self.mother])

	def test_a_typed_name_of_an_adult_in_the_household_leaves_that_adult_out(self):
		father = frappe.db.get_value("Cit Person", self.father, "full_name")
		self.restrict(restricted_person=None, restricted_name=father.upper())
		self.assertEqual(self.readers(), [self.mother])

	def test_an_adult_whose_address_the_restricted_person_shares_is_no_reader_there(self):
		row = {"parent": self.mother, "parenttype": "Cit Person"}
		frappe.db.set_value(EMAIL_DOCTYPE, row, "email_address", "_Test_Protected_Father@example.com")
		self.assertEqual(self.readers(), [])
		self.assertEqual(
			get_message_readers([self.son], SMS)[self.son], [self.mother], "her number is her own"
		)

		frappe.db.set_value(PHONE_DOCTYPE, row, "phone_number", "555-010-0931")
		self.assertEqual(get_message_readers([self.son], SMS)[self.son], [])

	def test_the_household_leaves_the_restricted_person_out_only_for_the_protected_child(self):
		def adults(*people):
			return get_household_members(list(people), [ADULT], EMAIL)[self.family]

		daughter = make_person("Dora", "_Test Protected", family=self.family, life_events=[born(8)]).name
		self.assertEqual(adults(self.son, daughter), [self.mother])
		self.assertEqual(adults(daughter), [self.father, self.mother])

		row = {"parent": self.mother, "parenttype": "Cit Person"}
		frappe.db.set_value(EMAIL_DOCTYPE, row, "email_address", "_test_protected_father@example.com")
		self.assertEqual(adults(self.son), [], "her email is the restricted person's too")

		frappe.db.set_value("Cit Person", self.son, "age", 18)
		self.assertEqual(adults(self.son), [self.father, self.mother])

	def test_nobody_gets_them_when_every_adult_is_restricted(self):
		make_restriction(self.son, self.mother)
		self.assertEqual(self.readers(), [])
		self.assertEqual(get_message_emails([self.son]), {})

	def test_a_child_with_no_household_has_no_reader(self):
		frappe.db.set_value("Cit Person", self.son, "family", None)
		self.assertEqual(self.readers(), [])

	def test_a_restriction_that_ended_gives_the_child_their_messages_back(self):
		self.restrict(valid_until=nowdate())
		self.assertEqual(self.readers(), [self.mother], "it still applies on its last day")

		self.restrict(valid_until=add_days(nowdate(), -1))
		self.assertEqual(self.readers(), [self.son])

	def test_someone_at_the_adult_age_gets_their_own_and_an_unknown_age_does_not(self):
		frappe.db.set_value("Cit Person", self.son, "age", 18)
		self.assertEqual(self.readers(), [self.son])

		frappe.db.set_value("Cit Person", self.son, {"age": 0, "birth_date": None})
		self.assertEqual(self.readers(), [self.mother])

	def test_nobody_gets_the_messages_of_a_child_who_died(self):
		frappe.db.set_value("Cit Person", self.son, "is_deceased", 1)
		self.assertEqual(self.readers(), [])

	def test_an_address_two_adults_share_is_given_once_and_an_adult_without_one_left_out(self):
		self.restrict(restricted_person=None, restricted_name="_Test Stranger")
		father, mother = (f"_test_protected_{key}@example.com" for key in ("father", "mother"))
		self.assertEqual(get_message_emails([self.son]), {self.son: [father, mother]})

		row = {"parent": self.mother, "parenttype": "Cit Person"}
		frappe.db.set_value(EMAIL_DOCTYPE, row, "email_address", father)
		self.assertEqual(get_message_emails([self.son]), {self.son: [father]})

	def test_an_adult_with_no_address_is_left_out(self):
		self.restrict(restricted_person=None, restricted_name="_Test Stranger")
		father = "_test_protected_father@example.com"
		frappe.db.delete(EMAIL_DOCTYPE, {"parent": self.mother})
		self.assertEqual(get_message_emails([self.son, self.mother]), {self.son: [father]})
