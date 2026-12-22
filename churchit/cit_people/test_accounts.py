# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

from unittest import mock

import frappe
from frappe.permissions import add_user_permission
from frappe.utils import add_days, nowdate

from churchit.cit_foundations.church_access import set_user_church, user_church_permissions
from churchit.cit_people.accounts import PORTAL, link_portal_user
from churchit.cit_people.doctype.cit_people_settings.cit_people_settings import SHARE_DEFAULTS
from churchit.cit_people.matching import is_paired
from churchit.cit_people.membership import VISITOR
from churchit.contacts import EMAIL_DOCTYPE
from churchit.tests.helpers import (
	RollbackEachTest,
	ensure,
	ensure_user,
	make_person,
	make_restriction,
	make_two_churches,
	pop_logs,
)

MEMBER = "_test_accounts_member@example.com"


def share_in_the_directory_by_default(case):
	"""Turn on every People Settings default for what a new person shares in the member directory."""
	settings = frappe.get_single("Cit People Settings")
	settings.update(dict.fromkeys(SHARE_DEFAULTS.values(), 1))
	settings.save()
	# The rollback removes the Property Setters, not the Person meta cached with them.
	case.addCleanup(frappe.clear_cache, doctype="Cit Person")
	case.assertEqual(frappe.new_doc("Cit Person").share_email, 1)


def give_erpnext_party_role(user, role):
	"""Give *user* the portal role ERPNext gives the contacts of a customer or supplier."""
	ensure("Role", {"role_name": role}, {"role_name": role, "desk_access": 0})
	frappe.get_doc("User", user).add_roles(role)


class TestPortalAccounts(RollbackEachTest):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.root, cls.branch_a, cls.branch_b = make_two_churches()
		cls.addClassCleanup(frappe.clear_cache)
		ensure("Cit Membership Type", {"type": VISITOR})

	def setUp(self):
		super().setUp()
		frappe.db.set_single_value("Cit People Settings", "match_threshold", 80)
		self.member = ensure_user(MEMBER, "Accounts")
		frappe.db.set_value("User", self.member, "last_name", "_Test Member")
		# The member signed up on branch A's page.
		set_user_church(self.member, self.branch_a)

	def sign_in(self, user=MEMBER):
		frappe.set_user(user)
		try:
			link_portal_user()
		finally:
			frappe.set_user("Administrator")

	def pop_link_errors(self):
		return pop_logs("Error Log", {"method": ("like", f"%{MEMBER}%")})

	def holder(self, first_name, church, email=MEMBER, last_name="_Test Accounts", **values):
		return make_person(first_name, last_name, church=church, emails=[{"email_address": email}], **values)

	def person_of(self, user=MEMBER):
		return frappe.db.get_value("Cit Person", {"user": user}, "name")

	def test_the_one_person_holding_the_address_is_linked(self):
		person = self.holder("Holder", self.branch_a)

		self.sign_in()

		self.assertEqual(self.person_of(), person.name)
		self.assertEqual(frappe.db.count("Cit Person", {"user": MEMBER}), 1)

	def test_a_linked_login_follows_the_persons_church(self):
		"""Linking keeps the church permission rule: the user sees the church of their person."""
		frappe.db.delete("User Permission", {"user": MEMBER, "allow": "Cit Church"})
		add_user_permission(
			"Cit Church", self.root, MEMBER, ignore_permissions=True, is_default=1, hide_descendants=0
		)
		person = self.holder("Branch", self.branch_a)

		self.sign_in()

		self.assertEqual(self.person_of(), person.name)
		self.assertEqual([row.for_value for row in user_church_permissions(MEMBER)], [self.branch_a])

	def test_a_person_with_a_login_or_outside_the_users_churches_is_not_linked(self):
		other = ensure_user("_test_accounts_other@example.com", "Other")
		self.holder("Taken", self.branch_a, user=other)
		elsewhere = self.holder("Elsewhere", self.branch_b, email="_test_accounts_elsewhere@example.com")
		frappe.db.set_value("Cit Email Address", {"parent": elsewhere.name}, "email_address", MEMBER)

		self.sign_in()

		self.assertFalse(frappe.db.get_value("Cit Person", elsewhere.name, "user"))
		self.assertEqual(frappe.db.get_value("Cit Person", {"user": other}, "first_name"), "Taken")

	def test_a_new_login_gets_a_visitor_with_their_names_and_address(self):
		self.sign_in()

		person = frappe.get_doc("Cit Person", self.person_of())
		self.assertEqual(
			(person.first_name, person.last_name, person.membership, person.source, person.church),
			("Accounts", "_Test Member", VISITOR, PORTAL, self.branch_a),
		)
		self.assertEqual([row.email_address for row in person.emails], [MEMBER])

	def test_a_new_login_shares_nothing_in_the_directory(self):
		"""They never saw the choice, whatever People Settings gives a new person."""
		share_in_the_directory_by_default(self)

		self.sign_in()

		shared = frappe.db.get_value("Cit Person", self.person_of(), list(SHARE_DEFAULTS), as_dict=True)
		self.assertEqual(shared, dict.fromkeys(SHARE_DEFAULTS, 0))

	def test_a_new_visitor_shares_an_address_held_elsewhere_and_is_paired_with_its_holder(self):
		"""Only a primary address links; one held as a second address is someone the office should check."""
		namesake = make_person(
			"Accounts",
			"_Test Member",
			church=self.branch_a,
			emails=[
				{"email_address": "_test_accounts_namesake@example.com", "is_primary": 1},
				{"email_address": MEMBER},
			],
		)

		self.sign_in()

		person = frappe.get_doc("Cit Person", self.person_of())
		self.assertNotEqual(person.name, namesake.name)
		self.assertEqual(person.emails[0].shared_from, namesake.name)
		self.assertTrue(is_paired(person.name, namesake.name))

	def test_a_child_with_a_pickup_restriction_is_not_linked_until_it_ends(self):
		"""The address on a child is often a parent's, and that parent may be the restricted person."""
		child = self.holder("Child", self.branch_a).name
		restriction = make_restriction(child, None, restricted_name="_Test Stranger")

		self.sign_in()
		visitor = self.person_of()
		self.assertNotEqual(visitor, child)
		self.assertEqual(frappe.db.get_value("Cit Person", visitor, "membership"), VISITOR)

		frappe.delete_doc("Cit Person", visitor, force=True)
		restriction.db_set("valid_until", add_days(nowdate(), -1))
		self.sign_in()
		self.assertEqual(self.person_of(), child)

	def test_a_restriction_on_one_of_several_holders_links_no_other(self):
		first = self.holder("First", self.branch_a).name
		second = self.holder("Second", self.branch_a, email="_test_accounts_second@example.com")
		# Data from before one address could have one owner.
		frappe.db.set_value(EMAIL_DOCTYPE, second.emails[0].name, "email_address", MEMBER)
		make_restriction(first, None, restricted_name="_Test Stranger")

		self.sign_in()
		self.assertIsNone(self.person_of())

	def test_an_erpnext_customer_or_supplier_login_gets_no_visitor(self):
		give_erpnext_party_role(MEMBER, "Customer")

		self.sign_in()

		self.assertIsNone(self.person_of())

	def test_an_erpnext_customer_or_supplier_login_is_linked_to_the_person_holding_the_address(self):
		person = self.holder("Supplier", self.branch_a)
		give_erpnext_party_role(MEMBER, "Supplier")

		self.sign_in()

		self.assertEqual(self.person_of(), person.name)

	def test_several_people_holding_the_address_are_paired_and_none_is_linked(self):
		first = self.holder("Twice", self.branch_a)
		second = make_person("Twice", "_Test Accounts", church=self.branch_a)
		# Saved before an address could sit on one person only.
		frappe.get_doc(
			{
				"doctype": "Cit Email Address",
				"parent": second.name,
				"parenttype": "Cit Person",
				"parentfield": "emails",
				"email_address": MEMBER,
				"is_primary": 1,
			}
		).db_insert()

		self.sign_in()

		self.assertIsNone(self.person_of())
		self.assertTrue(is_paired(first.name, second.name))

	def test_staff_administrator_and_guests_are_left_alone(self):
		staff = ensure_user("_test_accounts_staff@example.com", "Staff", roles=("Church Manager",))
		before = frappe.db.count("Cit Person")
		for user in (staff, "Administrator", "Guest"):
			self.sign_in(user)
		self.assertEqual(frappe.db.count("Cit Person"), before)

	def test_a_linked_login_costs_one_query(self):
		self.holder("Linked", self.branch_a, user=self.member)
		frappe.get_cached_value("User", MEMBER, "user_type")
		frappe.set_user(self.member)
		with self.assertQueryCount(1):
			link_portal_user()

	def test_a_link_that_fails_leaves_the_sign_in_alone(self):
		self.pop_link_errors()
		with mock.patch(
			"churchit.cit_people.accounts.find_or_add_person", side_effect=frappe.ValidationError
		):
			self.sign_in()
		self.assertIsNone(self.person_of())
		self.assertEqual(len(self.pop_link_errors()), 1)

	def test_any_failure_undoes_the_half_made_link_and_leaves_the_sign_in_alone(self):
		holder = self.holder("Half Linked", self.branch_a).name
		self.pop_link_errors()

		def link_then_clash(user):
			frappe.db.set_value("Cit Person", holder, "user", user)
			raise frappe.DuplicateEntryError

		with mock.patch("churchit.cit_people.accounts.find_or_add_person", side_effect=link_then_clash):
			self.sign_in()

		self.assertIsNone(self.person_of())
		self.assertEqual(len(self.pop_link_errors()), 1)

	def test_a_deadlock_rolls_back_the_transaction_the_database_already_undid(self):
		"""A deadlock takes the savepoint with it, so rolling back to it would fail the sign-in."""
		self.pop_link_errors()
		with (
			mock.patch(
				"churchit.cit_people.accounts.find_or_add_person", side_effect=frappe.QueryDeadlockError
			),
			mock.patch.object(frappe.db, "rollback") as rollback,
		):
			self.sign_in()

		rollback.assert_called_once_with()
		self.assertEqual(len(self.pop_link_errors()), 1)
