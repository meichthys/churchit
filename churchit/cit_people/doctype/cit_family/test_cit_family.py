# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

import frappe
from frappe.permissions import add_user_permission
from frappe.tests.utils import FrappeTestCase

from churchit.cit_foundations.church_access import set_user_church
from churchit.cit_people.household import ADULT, CHILD, OTHER_ADULT, get_relationships
from churchit.cit_people.merge import merge_families
from churchit.cit_people.test_household import born, label, make_household, set_adult_age
from churchit.tests.helpers import (
	RollbackEachTest,
	ensure_user,
	make_person,
	make_primary_contact,
	make_two_churches,
)


class TestFamily(FrappeTestCase):
	def _make_person(self, first_name, **values):
		return frappe.get_doc({"doctype": "Cit Person", "first_name": first_name, **values}).insert(
			ignore_permissions=True
		)

	def _labels(self, family_name):
		return {
			member.member: member.relationship_to_primary_contact
			for member in frappe.get_doc("Cit Family", family_name).members
		}

	def test_primary_contact_and_spouse_are_labelled_in_members(self):
		family = frappe.get_doc({"doctype": "Cit Family", "family_name": "Labelled Household"}).insert(
			ignore_permissions=True
		)
		head = make_primary_contact(self._make_person("Head", gender="Male", family=family.name))
		wife = self._make_person("Wife", gender="Female", family=family.name)
		head.reload()
		head.spouse = wife.name
		head.marital_status = "Married"
		head.save(ignore_permissions=True)

		self.assertEqual(self._labels(family.name), {head.name: None, wife.name: "Wife"})

	def test_primary_contact_must_be_a_member(self):
		outsider = self._make_person("Outsider")
		family = frappe.get_doc(
			{"doctype": "Cit Family", "family_name": "Closed Household", "primary_contact": outsider.name}
		)

		self.assertRaises(frappe.ValidationError, family.insert, ignore_permissions=True)

	def test_adding_member_sets_person_family(self):
		person = self._make_person("Linked")
		family = frappe.get_doc({"doctype": "Cit Family", "family_name": "Linked Household"})
		family.append("members", {"member": person.name})
		family.insert(ignore_permissions=True)

		# Family.before_save back-links the Person to this family.
		self.assertEqual(frappe.db.get_value("Cit Person", person.name, "family"), family.name)

	def test_removing_member_clears_person_family(self):
		person = self._make_person("Unlinked")
		family = frappe.get_doc({"doctype": "Cit Family", "family_name": "Unlinked Household"})
		family.append("members", {"member": person.name})
		family.insert(ignore_permissions=True)
		self.assertEqual(frappe.db.get_value("Cit Person", person.name, "family"), family.name)

		family.members = []
		family.save(ignore_permissions=True)
		self.assertIsNone(frappe.db.get_value("Cit Person", person.name, "family"))

	def _make_household(self, family_name):
		"""A father as primary contact, his linked wife, his mother and two sons labelled on the Family."""
		family = frappe.get_doc({"doctype": "Cit Family", "family_name": family_name}).insert(
			ignore_permissions=True
		)
		dad = make_primary_contact(self._make_person("Dad", gender="Male", family=family.name))
		mom = self._make_person(
			"Mom", gender="Female", family=family.name, marital_status="Married", spouse=dad.name
		)
		gran = self._make_person("Gran", gender="Female", family=family.name)
		bob = self._make_person("Bob", gender="Male", family=family.name)
		bill = self._make_person("Bill", gender="Male", family=family.name)
		family.reload()
		labels = {gran.name: "Mother", bob.name: "Son", bill.name: "Son"}
		for member in family.members:
			member.relationship_to_primary_contact = labels.get(
				member.member, member.relationship_to_primary_contact
			)
		family.save(ignore_permissions=True)
		return family, dad, mom, gran, bob, bill

	def test_changing_primary_contact_relates_members_to_them_and_renames_the_family(self):
		family, dad, mom, gran, bob, bill = self._make_household("Doe - Dad")
		family.reload()
		family.primary_contact = mom.name
		frappe.local.message_log = []
		family.save(ignore_permissions=True)

		self.assertEqual(
			self._labels(family.name),
			{
				dad.name: "Husband",
				mom.name: None,
				gran.name: "Mother-in-law",
				bob.name: "Son",
				bill.name: "Son",
			},
		)
		self.assertEqual(family.family_name, "Doe - Mom")
		self.assertIn("Doe - Mom", str(frappe.local.message_log))

	def _set_labels(self, family, labels):
		for member in family.members:
			if member.member in labels:
				member.relationship_to_primary_contact = labels[member.member]

	def test_a_linked_spouse_stays_husband_or_wife_and_the_save_says_why(self):
		family, dad, mom, _gran, _bob, _bill = self._make_household("Spouse - Dad")
		family.reload()
		family.primary_contact = mom.name
		family.save(ignore_permissions=True)

		family.reload()
		self._set_labels(family, {dad.name: "Brother"})
		frappe.local.message_log = []
		family.save(ignore_permissions=True)

		self.assertEqual(self._labels(family.name)[dad.name], "Husband")
		self.assertIn("Dad", str(frappe.local.message_log))
		self.assertIn("clear Spouse on the Person form", str(frappe.local.message_log))

	def test_husband_or_wife_on_someone_not_linked_is_cleared_and_the_save_says_why(self):
		family, _dad, _mom, _gran, bob, _bill = self._make_household("Not Spouse - Dad")
		family.reload()
		self._set_labels(family, {bob.name: "Husband"})
		frappe.local.message_log = []
		family.save(ignore_permissions=True)

		self.assertIsNone(self._labels(family.name)[bob.name])
		self.assertIn("was cleared as Husband", str(frappe.local.message_log))

	def test_the_primary_contact_keeps_no_relationship_to_themselves(self):
		family, dad, _mom, _gran, _bob, _bill = self._make_household("Self - Dad")
		family.reload()
		self._set_labels(family, {dad.name: "Husband"})
		frappe.local.message_log = []
		family.save(ignore_permissions=True)

		self.assertIsNone(self._labels(family.name)[dad.name])
		self.assertIn(
			"is the Primary Contact, so their relationship stays blank", str(frappe.local.message_log)
		)

	def test_a_brother_in_law_as_primary_contact_relates_the_couple_and_their_son(self):
		family, dad, mom, _gran, bob, _bill = self._make_household("In-law - Dad")
		sam = self._make_person("Sam", gender="Male", family=family.name)
		family.reload()
		self._set_labels(family, {sam.name: "Brother-in-law"})
		family.save(ignore_permissions=True)

		family.reload()
		family.primary_contact = sam.name
		family.save(ignore_permissions=True)

		labels = self._labels(family.name)
		self.assertEqual(
			(labels[sam.name], labels[dad.name], labels[mom.name], labels[bob.name]),
			(None, "Brother-in-law", "Sister", "Nephew"),
		)

		family.reload()
		family.primary_contact = mom.name
		family.save(ignore_permissions=True)
		self.assertEqual(self._labels(family.name)[sam.name], "Brother")

	def test_each_person_sees_the_household_from_their_own_side(self):
		family, dad, mom, gran, bob, bill = self._make_household("Sides - Dad")

		def seen_by(person):
			rows = get_relationships(family.name, person.name)["members"]
			return {row["person"]: row["relationship"] for row in rows}

		self.assertEqual(
			seen_by(bob),
			{dad.name: "Father", mom.name: "Mother", gran.name: "Grandmother", bill.name: "Brother"},
		)
		self.assertEqual(
			seen_by(mom),
			{dad.name: "Husband", gran.name: "Mother-in-law", bob.name: "Son", bill.name: "Son"},
		)
		self.assertEqual(
			seen_by(dad), {mom.name: "Wife", gran.name: "Mother", bob.name: "Son", bill.name: "Son"}
		)
		self.assertEqual(seen_by(gran)[bob.name], "Grandson")

	def test_a_relationship_that_stays_brings_no_message(self):
		family, _dad, _mom, gran, _bob, _bill = self._make_household("Quiet - Dad")
		family.reload()
		self._set_labels(family, {gran.name: "Grandmother"})
		frappe.local.message_log = []
		family.save(ignore_permissions=True)

		self.assertEqual(self._labels(family.name)[gran.name], "Grandmother")
		self.assertNotIn("Relationship Not Changed", str(frappe.local.message_log))

	def test_a_dash_inside_a_name_stays_when_the_family_is_renamed(self):
		for family_name, renamed in (("Doe - Mary-Jane", "Doe - Mom"), ("Smith-Jones", "Smith-Jones - Mom")):
			family, _dad, mom, *_others = self._make_household(family_name)
			family.reload()
			family.primary_contact = mom.name
			family.save(ignore_permissions=True)

			self.assertEqual(family.family_name, renamed)

	def test_a_son_as_primary_contact_relates_his_parents_grandmother_and_brother(self):
		family, dad, mom, gran, bob, bill = self._make_household("Son - Dad")
		family.reload()
		family.primary_contact = bob.name
		family.save(ignore_permissions=True)

		self.assertEqual(
			self._labels(family.name),
			{
				dad.name: "Father",
				mom.name: "Mother",
				gran.name: "Grandmother",
				bob.name: None,
				bill.name: "Brother",
			},
		)

	def test_a_relationship_that_cannot_be_worked_out_is_cleared_and_named(self):
		family, _dad, mom, _gran, _bob, _bill = self._make_household("Cousin - Dad")
		cal = self._make_person("Cal", gender="Male", family=family.name)
		family.reload()
		for member in family.members:
			if member.member == cal.name:
				member.relationship_to_primary_contact = "Cousin"
		family.primary_contact = mom.name
		frappe.local.message_log = []
		family.save(ignore_permissions=True)

		self.assertIsNone(self._labels(family.name)[cal.name])
		self.assertIn("Set the relationship by hand for: Cal.", str(frappe.local.message_log))

	def test_sons_wife_is_labelled_as_an_in_law(self):
		family, _dad, _mom, _gran, bob, _bill = self._make_household("In-law Household")
		jane = self._make_person("Jane", gender="Female")
		bob = frappe.get_doc("Cit Person", bob.name)
		bob.marital_status = "Married"
		bob.spouse = jane.name
		bob.save(ignore_permissions=True)

		self.assertEqual(self._labels(family.name)[jane.name], "Daughter-in-law")

	def test_married_son_starts_his_own_family_with_his_wife(self):
		family, _dad, _mom, _gran, bob, _bill = self._make_household("Parents Household")
		jane = self._make_person("Jane", gender="Female")
		bob = frappe.get_doc("Cit Person", bob.name)
		bob.last_name = "Parents"
		bob.marital_status = "Married"
		bob.spouse = jane.name
		bob.save(ignore_permissions=True)

		bob.new_family_from_person()

		self.assertNotEqual(bob.family, family.name)
		self.assertEqual(frappe.db.get_value("Cit Family", bob.family, "primary_contact"), bob.name)
		self.assertEqual(self._labels(bob.family), {bob.name: None, jane.name: "Wife"})
		self.assertNotIn(bob.name, self._labels(family.name))
		self.assertNotIn(jane.name, self._labels(family.name))
		self.assertEqual(frappe.db.get_value("Cit Person", jane.name, "family"), bob.family)


class TestHouseholdRoles(RollbackEachTest):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		set_adult_age(18)

	def setUp(self):
		super().setUp()
		family = frappe.get_doc({"doctype": "Cit Family", "family_name": "_Test Roles"}).insert(
			ignore_permissions=True
		)
		self.family = family.name
		self.father = make_primary_contact(make_person("Father", gender="Male", family=family.name)).name
		self.mother = make_person(
			"Mother", gender="Female", family=family.name, marital_status="Married", spouse=self.father
		).name
		self.boy = make_person("Boy", family=family.name, life_events=[born(10)]).name
		self.grown_son = make_person("Grown", family=family.name, life_events=[born(25)]).name
		self.nephew = make_person("Nephew", family=family.name, life_events=[born(8)]).name
		self.lodger = make_person("Lodger", family=family.name).name
		label(self.family, {self.boy: "Son", self.grown_son: "Son", self.nephew: "Nephew"})

	def roles(self):
		return {
			member.member: member.household_role
			for member in frappe.get_doc("Cit Family", self.family).members
		}

	def set_role(self, person, role):
		family = frappe.get_doc("Cit Family", self.family)
		for member in family.members:
			if member.member == person:
				member.household_role = role
		family.save(ignore_permissions=True)

	def test_a_blank_role_is_filled_from_the_relationship_and_age(self):
		self.assertEqual(
			self.roles(),
			{
				self.father: ADULT,
				self.mother: ADULT,
				self.boy: CHILD,
				self.grown_son: OTHER_ADULT,
				self.nephew: None,
				self.lodger: None,
			},
		)

	def test_a_role_someone_set_is_kept(self):
		self.set_role(self.boy, OTHER_ADULT)
		self.set_role(self.lodger, OTHER_ADULT)
		label(self.family, {self.boy: "Grandson"})

		self.assertEqual(self.roles()[self.boy], OTHER_ADULT)
		self.assertEqual(self.roles()[self.lodger], OTHER_ADULT)

	def test_a_changed_role_sets_the_life_stage(self):
		self.assertEqual(frappe.db.get_value("Cit Person", self.boy, "life_stage"), CHILD)

		self.set_role(self.boy, ADULT)
		self.assertEqual(frappe.db.get_value("Cit Person", self.boy, "life_stage"), ADULT)

		self.set_role(self.lodger, OTHER_ADULT)
		self.assertEqual(frappe.db.get_value("Cit Person", self.lodger, "life_stage"), ADULT)

	def test_a_cleared_role_is_filled_again(self):
		self.set_role(self.boy, ADULT)
		self.set_role(self.boy, None)

		self.assertEqual(self.roles()[self.boy], CHILD)
		self.assertEqual(frappe.db.get_value("Cit Person", self.boy, "life_stage"), CHILD)


class TestAuthorizedPickups(RollbackEachTest):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		set_adult_age(18)

	def setUp(self):
		super().setUp()
		self.family, _father, self.mother, self.son, self.grandmother = make_household(
			"_Test Pickups", "Pickup"
		)
		self.neighbour = make_person("Nina", "_Test Neighbour").name

	def set_pickups(self, family, *people):
		for person in people:
			frappe.get_doc({"doctype": "Cit Authorized Pickup", "family": family, "person": person}).insert()
		return pickups_of(family)

	def test_someone_outside_the_household_or_another_adult_at_home_may_collect(self):
		self.assertEqual(
			self.set_pickups(self.family, self.neighbour, self.grandmother),
			[self.neighbour, self.grandmother],
		)

	def test_an_adult_of_the_household_is_refused(self):
		with self.assertRaisesRegex(frappe.ValidationError, "may always collect its children"):
			self.set_pickups(self.family, self.mother)

	def test_a_child_of_the_family_is_refused(self):
		with self.assertRaisesRegex(frappe.ValidationError, "is a child of this family"):
			self.set_pickups(self.family, self.son)

	def test_a_merge_keeps_the_pickups_of_both_families_once(self):
		aunt = make_person("Ada", "_Test Aunt").name
		copy = frappe.get_doc({"doctype": "Cit Family", "family_name": "_Test Pickups Copy"}).insert(
			ignore_permissions=True
		)
		self.set_pickups(self.family, self.neighbour)
		self.set_pickups(copy.name, aunt, self.neighbour)

		merge_families(self.family, copy.name)

		self.assertEqual(sorted(pickups_of(self.family)), sorted([self.neighbour, aunt]))

	def test_a_person_is_listed_once_for_a_family(self):
		self.set_pickups(self.family, self.neighbour)
		with self.assertRaisesRegex(frappe.ValidationError, "may already collect"):
			self.set_pickups(self.family, self.neighbour)

	def test_the_pickups_follow_the_family(self):
		self.set_pickups(self.family, self.neighbour)
		church = frappe.db.get_value("Cit Family", self.family, "church")
		self.assertEqual(
			frappe.db.get_value("Cit Authorized Pickup", {"family": self.family}, "church"), church
		)

		frappe.delete_doc("Cit Family", self.family, ignore_permissions=True, force=True)
		self.assertFalse(frappe.db.exists("Cit Authorized Pickup", {"family": self.family}))


class TestMemberCount(RollbackEachTest):
	"""The stored count that the Family list and preview show."""

	def setUp(self):
		super().setUp()
		self.family, *members = make_household("_Test Counted", "Counted")
		self.household_size = len(members)

	def count_of(self, family):
		return frappe.db.get_value("Cit Family", family, "member_count")

	def test_the_count_is_every_member_of_the_household(self):
		self.assertEqual(self.count_of(self.family), self.household_size)

	def test_the_count_follows_a_person_who_joins_or_leaves(self):
		visitor = make_person("Vic", "Counted")

		visitor.family = self.family
		visitor.save(ignore_permissions=True)
		self.assertEqual(self.count_of(self.family), self.household_size + 1)

		visitor.family = None
		visitor.save(ignore_permissions=True)
		self.assertEqual(self.count_of(self.family), self.household_size)

	def test_the_count_drops_with_a_deleted_person(self):
		visitor = make_person("Vic", "Counted", family=self.family)
		frappe.delete_doc("Cit Person", visitor.name, ignore_permissions=True, force=True)

		self.assertEqual(self.count_of(self.family), self.household_size)

	def test_a_merge_counts_the_members_of_both_families(self):
		copy = frappe.get_doc({"doctype": "Cit Family", "family_name": "_Test Counted Copy"}).insert(
			ignore_permissions=True
		)
		make_person("Cora", "Counted", family=copy.name)

		merge_families(self.family, copy.name)

		self.assertEqual(self.count_of(self.family), self.household_size + 1)


class TestFamilyAcrossChurches(RollbackEachTest):
	"""A family takes its primary contact's church, so only that church makes someone the primary contact."""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		_root, cls.branch_a, cls.branch_b = make_two_churches()
		cls.addClassCleanup(frappe.clear_cache)
		cls.editor_a = ensure_user(
			"_test_family_editor_a@example.com", "Editor A", roles=("Church Staff", "Church People Editor")
		)
		set_user_church(cls.editor_a, cls.branch_a)

	def test_another_churchs_person_is_not_made_the_primary_contact(self):
		"""Frappe checks the family before it takes the contact's church, so the family moved to theirs."""
		mine = make_person("_Test Across", "Mine", church=self.branch_a).name
		theirs = make_person("_Test Across", "Theirs", church=self.branch_b).name
		household = make_household_of(mine, theirs, primary_contact=mine)
		new = frappe.get_doc(
			{
				"doctype": "Cit Family",
				"family_name": "_Test Across New",
				"members": [{"member": theirs}],
				"primary_contact": theirs,
			}
		)

		frappe.set_user(self.editor_a)
		try:
			with self.assertRaises(frappe.PermissionError):
				new.insert()
			family = frappe.get_doc("Cit Family", household)
			family.primary_contact = theirs
			with self.assertRaises(frappe.PermissionError):
				family.save()
		finally:
			frappe.set_user("Administrator")

		self.assertFalse(frappe.db.exists("Cit Family", {"family_name": "_Test Across New"}))
		self.assertEqual(
			frappe.db.get_value("Cit Family", household, ["primary_contact", "church"]), (mine, self.branch_a)
		)

	def test_another_churchs_person_cannot_be_added(self):
		mine = make_person("_Test Across", "Head", church=self.branch_a).name
		theirs = make_person("_Test Across", "Newcomer", church=self.branch_b).name
		household = make_household_of(mine, primary_contact=mine)

		frappe.set_user(self.editor_a)
		try:
			family = frappe.get_doc("Cit Family", household)
			family.append("members", {"member": theirs})
			with self.assertRaises(frappe.PermissionError):
				family.save()
		finally:
			frappe.set_user("Administrator")
		self.assertEqual([row.member for row in frappe.get_doc("Cit Family", household).members], [mine])
		self.assertIsNone(frappe.db.get_value("Cit Person", theirs, "family"))

		both = self.user("_test_family_both@example.com", "Church People Editor", self.branch_a)
		add_user_permission("Cit Church", self.branch_b, both, ignore_permissions=True, hide_descendants=1)
		frappe.set_user(both)
		try:
			family = frappe.get_doc("Cit Family", household)
			family.append("members", {"member": theirs})
			family.save()
		finally:
			frappe.set_user("Administrator")
		self.assertEqual(frappe.db.get_value("Cit Person", theirs, "family"), household)

	def test_the_refusal_never_names_another_churchs_household(self):
		mine = make_person("_Test Across", "Head", church=self.branch_a).name
		theirs = make_person("_Test Across", "Housed", church=self.branch_b).name
		make_household_of(theirs, family_name="_Test Across Their Household")
		household = make_household_of(mine, primary_contact=mine)

		frappe.set_user(self.editor_a)
		try:
			family = frappe.get_doc("Cit Family", household)
			family.append("members", {"member": theirs})
			with self.assertRaises(frappe.PermissionError) as caught:
				family.save()
		finally:
			frappe.set_user("Administrator")
		self.assertNotIn("_Test Across Their Household", str(caught.exception))

	def user(self, email, role, church):
		ensure_user(email, email.split("@")[0], roles=(role,))
		set_user_church(email, church)
		return email


def make_household_of(*people, **values):
	return (
		frappe.get_doc(
			{
				"doctype": "Cit Family",
				"family_name": "_Test Across Household",
				"members": [{"member": person} for person in people],
				**values,
			}
		)
		.insert(ignore_permissions=True)
		.name
	)


def pickups_of(family):
	return frappe.get_all(
		"Cit Authorized Pickup", filters={"family": family}, pluck="person", order_by="creation"
	)


class TestFamilyMembership(RollbackEachTest):
	def household(self, name, *people):
		return frappe.get_doc(
			{
				"doctype": "Cit Family",
				"family_name": name,
				"members": [{"member": person} for person in people],
			}
		).insert()

	def test_a_person_of_another_household_is_refused_for_a_new_one(self):
		sarah = make_person("_Test Move", "Sarah").name
		old = self.household("_Test Old Household", sarah)

		with self.assertRaises(frappe.ValidationError) as caught:
			self.household("_Test New Household", sarah)

		self.assertIn("_Test Old Household", str(caught.exception))
		self.assertEqual([row.member for row in frappe.get_doc("Cit Family", old.name).members], [sarah])

	def test_a_person_of_another_household_is_refused_when_added_to_a_saved_one(self):
		sarah = make_person("_Test Move", "Sarah").name
		self.household("_Test Old Household", sarah)
		other = self.household("_Test Other Household", make_person("_Test Move", "Tom").name)

		other.append("members", {"member": sarah})

		self.assertRaises(frappe.ValidationError, other.save)

	def test_moving_through_the_person_still_works(self):
		sarah = make_person("_Test Move", "Sarah")
		old = self.household("_Test Old Household", sarah.name)
		new = self.household("_Test New Household", make_person("_Test Move", "Tom").name)

		sarah.reload()
		sarah.family = new.name
		sarah.save()

		self.assertEqual(frappe.get_doc("Cit Family", old.name).member_names, [])
		self.assertIn(sarah.name, frappe.get_doc("Cit Family", new.name).member_names)

	def test_a_person_on_two_rows_is_refused(self):
		martha = make_person("_Test Twice", "Martha").name

		with self.assertRaises(frappe.ValidationError) as caught:
			self.household("_Test Twice Household", martha, martha)

		self.assertIn("Row 2", str(caught.exception))
		self.assertIn("already in row 1", str(caught.exception))

	def test_a_repeat_stored_earlier_does_not_block_another_save(self):
		martha = make_person("_Test Twice", "Martha").name
		family = self.household("_Test Twice Household", martha)
		family.append("members", {"member": martha})
		family.flags.ignore_validate = True
		family.save()
		family = frappe.get_doc("Cit Family", family.name)
		self.assertEqual(len(family.members), 2)

		family.family_name = "_Test Twice Renamed"
		family.save()

		self.assertEqual(frappe.db.get_value("Cit Family", family.name, "family_name"), "_Test Twice Renamed")

	def test_a_merge_keeps_working(self):
		sarah = make_person("_Test Move", "Sarah").name
		old = self.household("_Test Old Household", sarah)
		kept = self.household("_Test Kept Household", make_person("_Test Move", "Tom").name)

		merge_families(kept.name, old.name)

		self.assertIn(sarah, frappe.get_doc("Cit Family", kept.name).member_names)
