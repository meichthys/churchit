# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

import frappe
from frappe.api.v1 import document_list, read_doc

from churchit.cit_foundations.church_access import set_user_church
from churchit.cit_people.test_household import make_household
from churchit.patches.v2_0 import link_typed_restricted_names
from churchit.tests.helpers import (
	RollbackEachTest,
	assert_scoped,
	ensure_user,
	make_person,
	make_restriction,
	make_two_churches,
)


class TestPickupRestriction(RollbackEachTest):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		_root, cls.branch_a, cls.branch_b = make_two_churches()
		cls.addClassCleanup(frappe.clear_cache)

	def setUp(self):
		super().setUp()
		self.child = make_person("Kim", "_Test Restricted", church=self.branch_a).name
		self.stranger = make_person("Rex", "_Test Restricted", church=self.branch_a).name
		self.restriction = make_restriction(self.child, self.stranger, reason="_Test Court order").name
		self.addCleanup(setattr, frappe.local, "form_dict", frappe._dict())

	def user(self, email, role, church):
		ensure_user(email, "Restriction", roles=(role,))
		set_user_church(email, church)
		return email

	def test_a_check_in_volunteer_cannot_open_a_restriction(self):
		frappe.set_user(
			self.user("_test_restriction_check_in_a@example.com", "Church Check-In", self.branch_a)
		)
		try:
			with self.assertRaises(frappe.PermissionError):
				read_doc("Cit Pickup Restriction", self.restriction)
			frappe.local.form_dict = frappe._dict(fields='["reason"]')
			with self.assertRaises(frappe.PermissionError):
				document_list("Cit Pickup Restriction")
		finally:
			frappe.set_user("Administrator")

	def test_a_people_editor_sees_only_their_churchs_restrictions(self):
		child_b = make_person("Kai", "_Test Restricted", church=self.branch_b).name
		theirs = make_restriction(child_b, None, restricted_name="_Test Someone").name
		editor_a = self.user("_test_restriction_editor_a@example.com", "Church People Editor", self.branch_a)
		editor_b = self.user("_test_restriction_editor_b@example.com", "Church People Editor", self.branch_b)

		assert_scoped(self, "Cit Pickup Restriction", editor_b, theirs, self.restriction)
		frappe.set_user(editor_b)
		try:
			with self.assertRaises(frappe.PermissionError):
				frappe.get_doc(
					{
						"doctype": "Cit Pickup Restriction",
						"child": self.child,
						"restricted_name": "_Test Someone",
						"description": "_Test",
					}
				).insert()
		finally:
			frappe.set_user("Administrator")
		assert_scoped(self, "Cit Pickup Restriction", editor_a, self.restriction, theirs)

	def test_a_court_order_is_a_private_file(self):
		for is_private in (0, 1):
			doc = frappe.get_doc("Cit Pickup Restriction", self.restriction)
			file = frappe.get_doc(
				{"doctype": "File", "file_name": "_test_order.txt", "content": "x", "is_private": is_private}
			).insert(ignore_permissions=True)
			self.addCleanup(frappe.delete_doc, "File", file.name, force=True, ignore_permissions=True)
			doc.court_order = file.file_url
			if is_private:
				doc.save(ignore_permissions=True)
			else:
				with self.assertRaisesRegex(frappe.ValidationError, "private file"):
					doc.save(ignore_permissions=True)

	def test_a_typed_name_links_the_one_person_of_the_household_who_has_it(self):
		_family, father, _mother, son, _grandmother = make_household("_Test Typed Names", "Typeton")

		restriction = make_restriction(son, None, restricted_name=" john typeton")
		self.assertEqual(
			(restriction.restricted_person, restriction.restricted_name), (father, "John Typeton")
		)

		for name in ("_Test Stranger", "John", "Tim Typeton"):
			self.assertIsNone(make_restriction(son, None, restricted_name=name).restricted_person, name)
		self.assertIsNone(make_restriction(self.child, None, restricted_name="Rex").restricted_person)

	def test_a_typed_name_that_two_of_the_household_have_asks_for_the_person(self):
		family, _father, _mother, son, _grandmother = make_household("_Test Typed Names", "Typeton")
		make_person("John", "Typeton", family=family)

		with self.assertRaisesRegex(frappe.ValidationError, "Choose the Restricted Person"):
			make_restriction(son, None, restricted_name="John Typeton")

		old = make_restriction(son, None, restricted_name="_Test Stranger")
		old.db_set("restricted_name", "John Typeton")
		link_typed_restricted_names.execute()
		old.reload().update({"valid_until": "2099-01-01"}).save(ignore_permissions=True)
		self.assertIsNone(old.restricted_person, "an edit of something else is not refused")

	def test_the_patch_links_the_names_typed_before(self):
		_family, father, _mother, son, _grandmother = make_household("_Test Typed Names", "Typeton")
		known, stranger = (make_restriction(son, None, restricted_name="_Test Stranger") for _ in range(2))
		known.db_set("restricted_name", "John Typeton")

		for _run in range(2):
			link_typed_restricted_names.execute()

		self.assertEqual(known.reload().restricted_person, father)
		self.assertIsNone(stranger.reload().restricted_person)
		(version,) = frappe.get_all("Version", {"docname": known.name}, pluck="data")
		self.assertIn('["restricted_person","","John Typeton"]', version, "the timeline tells who was linked")

	def test_a_restriction_names_someone_other_than_the_child(self):
		for values in ({}, {"restricted_person": self.child}):
			with self.subTest(values), self.assertRaises(frappe.ValidationError):
				frappe.get_doc(
					{
						"doctype": "Cit Pickup Restriction",
						"child": self.child,
						"description": "_Test",
						**values,
					}
				).insert(ignore_permissions=True)
