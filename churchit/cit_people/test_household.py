# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, add_years, nowdate

from churchit.cit_people.household import (
	ADULT,
	CHILD,
	OTHER_ADULT,
	can_edit,
	get_ages,
	get_contact_details,
	get_editable_children,
	get_household_role,
	get_relationships,
	members,
	role_of,
	salutation,
)
from churchit.tests.helpers import (
	RollbackEachTest,
	ensure,
	ensure_user,
	make_address,
	make_person,
	make_primary_contact,
	make_restriction,
	make_two_churches,
	set_private_people,
)


def set_adult_age(age):
	settings = frappe.get_single("Cit People Settings")
	settings.adult_age = age
	settings.save(ignore_permissions=True)


def born(years_ago):
	"""A Birth life event row for someone *years_ago* years old."""
	return {
		"event_type": ensure("Cit Life Event Type", {"type": "Birth"}),
		"date": add_years(nowdate(), -years_ago),
	}


def make_household(family_name, last_name="Smith"):
	"""A father as primary contact, his wife, a son of 10 and the father's mother of 70, roles filled on save."""
	family = frappe.get_doc({"doctype": "Cit Family", "family_name": family_name}).insert(
		ignore_permissions=True
	)
	father = make_primary_contact(make_person("John", last_name, gender="Male", family=family.name))
	mother = make_person(
		"Jane", last_name, gender="Female", family=family.name, marital_status="Married", spouse=father.name
	)
	son = make_person("Tim", last_name, gender="Male", family=family.name, life_events=[born(10)])
	grandmother = make_person("Gran", last_name, gender="Female", family=family.name, life_events=[born(70)])
	label(family.name, {son.name: "Son", grandmother.name: "Mother"})
	return family.name, father.name, mother.name, son.name, grandmother.name


def make_protected_household():
	"""A household whose father a Pickup Restriction on the son names, each of the three with an email and a phone.

	The addresses are _test_protected_<father, mother or son>@example.com.
	"""
	family, father, mother, son, _grandmother = make_household("_Test Protected Household", "_Test Protected")
	for index, (key, person) in enumerate({"father": father, "mother": mother, "son": son}.items(), start=1):
		doc = frappe.get_doc("Cit Person", person)
		doc.append("emails", {"email_address": f"_test_protected_{key}@example.com", "is_primary": 1})
		doc.append("phones", {"phone_number": f"555 010 093{index}", "is_primary": 1})
		doc.save(ignore_permissions=True)
	make_restriction(son, father)
	return family, father, mother, son


def label(family_name, relationships):
	"""Set each member's relationship to the primary contact from *relationships* and save the family."""
	family = frappe.get_doc("Cit Family", family_name)
	for member in family.members:
		member.relationship_to_primary_contact = relationships.get(
			member.member, member.relationship_to_primary_contact
		)
	family.save(ignore_permissions=True)


def link_user(person, email):
	user = ensure_user(email, frappe.db.get_value("Cit Person", person, "first_name"))
	frappe.db.set_value("Cit Person", person, "user", user)
	return user


class TestHouseholdRoleRule(FrappeTestCase):
	def test_the_primary_contact_and_their_spouse_are_adults(self):
		self.assertEqual(get_household_role(True, None, None, 18), ADULT)
		self.assertEqual(get_household_role(False, "Wife", 16, 18), ADULT)

	def test_a_child_step_child_or_grandchild_under_the_adult_age_is_a_child(self):
		for relationship in ("Son", "Stepdaughter", "Grandson"):
			self.assertEqual(get_household_role(False, relationship, 10, 18), CHILD, relationship)

	def test_anyone_else_at_the_adult_age_is_an_other_adult(self):
		for relationship in ("Son", "Grandmother", None):
			self.assertEqual(get_household_role(False, relationship, 18, 18), OTHER_ADULT, relationship)

	def test_a_member_it_cannot_place_is_left_blank(self):
		self.assertIsNone(get_household_role(False, None, None, 18))
		self.assertIsNone(get_household_role(False, "Son", None, 18))
		self.assertIsNone(get_household_role(False, "Nephew", 8, 18))


class TestHousehold(RollbackEachTest):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		set_adult_age(18)
		cls.family, cls.father, cls.mother, cls.son, cls.grandmother = make_household("_Test Household")

	def test_role_of_reads_the_roster(self):
		self.assertEqual(
			[role_of(person) for person in (self.father, self.mother, self.son, self.grandmother)],
			[ADULT, ADULT, CHILD, OTHER_ADULT],
		)
		self.assertIsNone(role_of(make_person("_Test Familyless").name))

	def test_members_who_join_before_the_primary_contact_wait_for_their_roles(self):
		"""Until someone is the primary contact, no one's relationship to them is known."""
		family = frappe.get_doc({"doctype": "Cit Family", "family_name": "_Test Members First"}).insert(
			ignore_permissions=True
		)
		father = make_person("Ray", "First", gender="Male", family=family.name, life_events=[born(40)])
		mother = make_person(
			"Rae",
			"First",
			gender="Female",
			family=family.name,
			marital_status="Married",
			spouse=father.name,
			life_events=[born(38)],
		)
		self.assertEqual([role_of(father.name), role_of(mother.name)], [None, None])

		make_primary_contact(father)

		self.assertEqual([role_of(father.name), role_of(mother.name)], [ADULT, ADULT])

	def test_an_age_is_known_from_a_birth_date_and_after_a_death_from_its_date(self):
		frappe.db.set_value("Cit Person", self.grandmother, {"is_deceased": 1, "deceased_date": None})
		self.assertEqual(get_ages([self.father, self.son, self.grandmother]), {self.son: 10})

		frappe.db.set_value("Cit Person", self.grandmother, "deceased_date", nowdate())
		self.assertEqual(get_ages([self.grandmother]), {self.grandmother: 70})

	def test_members_lists_the_roster_with_the_primary_contact_first(self):
		family = frappe.get_doc({"doctype": "Cit Family", "family_name": "_Test Late Contact"}).insert(
			ignore_permissions=True
		)
		child = make_person("Kid", family=family.name)
		parent = make_primary_contact(make_person("Parent", family=family.name))

		self.assertEqual(members(family.name), [parent.name, child.name])
		self.assertEqual(members(self.family), [self.father, self.mother, self.son, self.grandmother])

	def test_members_narrows_to_the_roles_asked_for(self):
		self.assertEqual(members(self.family, [ADULT]), [self.father, self.mother])
		self.assertEqual(members(self.family, [CHILD, OTHER_ADULT]), [self.son, self.grandmother])

	def test_members_leaves_out_people_who_have_died(self):
		frappe.db.set_value("Cit Person", self.grandmother, "is_deceased", 1)

		self.assertNotIn(self.grandmother, members(self.family))

	def test_a_user_may_edit_themselves(self):
		for person in (self.father, self.son, self.grandmother):
			user = link_user(person, f"_test_household_{person.lower()}@example.com")
			self.assertTrue(can_edit(user, person), person)

	def test_an_adult_may_edit_the_familys_children_only(self):
		user = link_user(self.father, "_test_household_father@example.com")

		self.assertTrue(can_edit(user, self.son))
		self.assertFalse(can_edit(user, self.mother))
		self.assertFalse(can_edit(user, self.grandmother))

	def test_an_other_adult_or_a_child_may_edit_no_one_else(self):
		grandmother = link_user(self.grandmother, "_test_household_gran@example.com")
		son = link_user(self.son, "_test_household_tim@example.com")

		self.assertFalse(can_edit(grandmother, self.son))
		self.assertFalse(can_edit(son, self.father))

	def test_an_adult_of_another_family_may_not_edit_this_ones_children(self):
		_family, other_father, *_rest = make_household("_Test Other Household", last_name="Jones")
		user = link_user(other_father, "_test_household_other@example.com")

		self.assertFalse(can_edit(user, self.son))

	def test_a_user_with_no_person_may_edit_nobody(self):
		user = ensure_user("_test_household_nobody@example.com", "Nobody")

		self.assertFalse(can_edit(user, self.son))
		self.assertFalse(can_edit("", self.son))

	def test_an_adults_editable_children_are_the_living_children_of_their_family(self):
		daughter = make_person("Amy", "Smith", family=self.family, life_events=[born(7)]).name
		label(self.family, {daughter: "Daughter"})
		father = link_user(self.father, "_test_household_father@example.com")

		self.assertEqual(get_editable_children(father), [self.son, daughter])

		frappe.db.set_value("Cit Person", daughter, "is_deceased", 1)
		self.assertEqual(get_editable_children(father), [self.son])

	def test_a_child_at_the_adult_age_is_no_longer_the_adults_to_edit(self):
		"""A Child stays one on the roster until someone changes the role, so the age decides."""
		ageless = make_person("Sam", "Smith", family=self.family).name
		frappe.db.set_value(
			"Cit Family Members", {"parent": self.family, "member": ageless}, "household_role", CHILD
		)
		father = link_user(self.father, "_test_household_father@example.com")

		frappe.db.set_single_value("Cit People Settings", "adult_age", 11)
		self.assertEqual(get_editable_children(father), [self.son, ageless])

		frappe.db.set_single_value("Cit People Settings", "adult_age", 10)
		self.assertEqual(get_editable_children(father), [ageless])
		self.assertFalse(can_edit(father, self.son))
		self.assertTrue(can_edit(father, ageless))

	def test_a_pickup_restriction_takes_the_child_from_the_adult_it_names(self):
		daughter = make_person("Amy", "Smith", family=self.family, life_events=[born(7)]).name
		label(self.family, {daughter: "Daughter"})
		father = link_user(self.father, "_test_household_father@example.com")
		mother = link_user(self.mother, "_test_household_mother@example.com")
		restriction = make_restriction(self.son, self.father, valid_until=nowdate())

		self.assertEqual(get_editable_children(father), [daughter])
		self.assertFalse(can_edit(father, self.son))
		self.assertEqual(get_editable_children(mother), [self.son, daughter])

		restriction.db_set("valid_until", add_days(nowdate(), -1))
		self.assertEqual(get_editable_children(father), [self.son, daughter], "the restriction has ended")

	def test_no_one_else_has_editable_children(self):
		grandmother = link_user(self.grandmother, "_test_household_gran@example.com")
		single = ensure_user("_test_household_single@example.com", "Single")
		make_person("_Test Familyless", user=single)

		for user in (grandmother, single, ensure_user("_test_household_nobody@example.com", "Nobody"), ""):
			self.assertEqual(get_editable_children(user), [], user)

	def test_salutation_names_the_adults_and_their_shared_last_name_once(self):
		self.assertEqual(salutation(self.family), "John & Jane Smith")

	def test_salutation_prefers_a_nickname(self):
		frappe.db.set_value("Cit Person", self.mother, "nickname", "Janie")

		self.assertEqual(salutation(self.family), "John & Janie Smith")

	def test_salutation_gives_each_adult_their_own_last_name_when_they_differ(self):
		frappe.db.set_value("Cit Person", self.mother, "last_name", "Doe")

		self.assertEqual(salutation(self.family), "John Smith & Jane Doe")

	def test_salutation_leaves_out_an_adult_who_has_died(self):
		frappe.db.set_value("Cit Person", self.mother, "is_deceased", 1)

		self.assertEqual(salutation(self.family), "John Smith")

	def test_salutation_falls_back_to_the_family_name_without_an_adult(self):
		family = frappe.get_doc({"doctype": "Cit Family", "family_name": "_Test Orphans - Kid"}).insert(
			ignore_permissions=True
		)
		make_person("Kid", family=family.name, life_events=[born(8)])

		self.assertEqual(salutation(family.name), "_Test Orphans - Kid")
		self.assertEqual(salutation(None), "")

	def relationships_to(self, person):
		return {
			row["person"]: row["relationship"] for row in get_relationships(self.family, person)["members"]
		}

	def test_a_member_sees_what_each_other_member_is_to_them(self):
		self.assertEqual(
			self.relationships_to(self.son),
			{self.father: "Father", self.mother: "Mother", self.grandmother: "Grandmother"},
		)
		self.assertEqual(
			self.relationships_to(self.mother),
			{self.father: "Husband", self.son: "Son", self.grandmother: "Mother-in-law"},
		)

	def test_the_primary_contact_sees_the_rosters_own_relationships(self):
		self.assertEqual(
			self.relationships_to(self.father),
			{self.mother: "Wife", self.son: "Son", self.grandmother: "Mother"},
		)

	def test_an_unknown_gender_gives_both_types_and_an_unknown_relationship_none(self):
		grandchild = make_person("Sam", "Smith", family=self.family)
		lodger = make_person("Lee", "Lodger", gender="Male", family=self.family)
		label(self.family, {grandchild.name: "Son"})

		relationships = self.relationships_to(self.grandmother)

		self.assertEqual(relationships[grandchild.name], "Grandson or Granddaughter")
		self.assertIsNone(relationships[lodger.name])


class TestHouseholdContactDetails(RollbackEachTest):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.root, cls.branch_a, cls.branch_b = make_two_churches()
		address = make_address(
			"_Test Household Home", address_line1="9 Birch Rd", state="IL", pincode="62701"
		)
		email_type = ensure("Cit Email Type", {"type": "Home"})
		address_type = ensure("Cit Address Type", {"type": "Home"})
		landline = ensure(
			"Cit Phone Type",
			{"type": "_Test Household Landline"},
			{"type": "_Test Household Landline", "receives_texts": 0},
		)
		cls.family = frappe.get_doc(
			{
				"doctype": "Cit Family",
				"family_name": "_Test Household - Contacts",
				"church": cls.branch_b,
				"emails": [{"email_address": "_test_household_home@example.com", "email_type": email_type}],
				"phones": [{"phone_number": "(202) 555-0170", "phone_type": landline}],
				"addresses": [
					{"address": address.name, "address_type": address_type, "is_mailing_address": 1}
				],
			}
		).insert(ignore_permissions=True)
		cls.person = make_person("_Test Household", "Contacts", church=cls.branch_b, family=cls.family.name)
		cls.manager_a = ensure_user("_test_household_a@example.com", "HouseholdA", roles=("Church Manager",))
		make_person("HouseholdA", "Manager", church=cls.branch_a, user=cls.manager_a)
		cls.addClassCleanup(frappe.clear_cache)

	def test_the_person_form_gets_the_households_own_emails_phones_and_addresses(self):
		person = frappe.get_doc("Cit Person", self.person.name)
		person.run_method("onload")
		details = person.get_onload().household_contacts

		self.assertEqual(
			(details["family"], details["family_name"]), (self.family.name, "_Test Household - Contacts")
		)
		self.assertEqual(details["emails"], ["_test_household_home@example.com · Home · Primary"])
		self.assertEqual(details["phones"], ["(202) 555-0170 · _Test Household Landline · Primary"])
		self.assertEqual(
			details["addresses"], ["9 Birch Rd, Springfield, Illinois 62701 · Home · Primary · Mailing"]
		)

	def test_a_shared_directory_shows_another_churchs_household(self):
		set_private_people(False)
		frappe.set_user(self.manager_a)

		self.assertEqual(get_contact_details(self.family.name)["family"], self.family.name)

	def test_a_reader_who_may_not_read_the_family_gets_nothing(self):
		set_private_people(True)
		self.addCleanup(set_private_people, False)
		frappe.set_user(self.manager_a)

		self.assertIsNone(get_contact_details(self.family.name))
		self.assertIsNone(get_relationships(self.family.name, self.person.name))

	def test_a_person_with_no_family_gets_no_household(self):
		person = make_person("_Test Household", "Alone", church=self.branch_b)
		person.run_method("onload")

		self.assertFalse(person.get_onload().household_contacts)

	def test_the_profile_card_leaves_out_a_household_the_reader_may_not_read(self):
		person = make_person("_Test Household", "Elsewhere", church=self.branch_a, family=self.family.name)
		set_private_people(True)
		self.addCleanup(set_private_people, False)
		frappe.set_user(self.manager_a)

		card = frappe.get_print("Cit Person", person.name, "Member Profile Card")

		self.assertIn("Elsewhere", card)
		self.assertNotIn("9 Birch Rd", card)
