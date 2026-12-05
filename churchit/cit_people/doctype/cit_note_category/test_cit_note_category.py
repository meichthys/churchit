# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

import frappe

from churchit.cit_people.doctype.cit_note_category.cit_note_category import (
	BENEVOLENCE,
	create_note_categories,
)
from churchit.tests.helpers import RollbackEachTest, ensure_user, make_person


class TestBenevolenceCategory(RollbackEachTest):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		create_note_categories()
		cls.staff = ensure_user("_test_benevolence_staff@example.com", "Staff", ["Church Staff"])
		cls.carer = ensure_user(
			"_test_benevolence_carer@example.com", "Carer", ["Church Staff", "Church Pastoral Care"]
		)
		cls.finance = ensure_user("_test_benevolence_finance@example.com", "Finance", ["Church Finance"])
		cls.person = make_person("_Test Benevolence", "Recipient").name

	def test_only_the_care_team_reads_a_benevolence_note(self):
		note = frappe.get_doc(
			{
				"doctype": "Cit Person Note",
				"person": self.person,
				"category": BENEVOLENCE,
				"note": "_Test rent help",
			}
		).insert(ignore_permissions=True)

		for user, can_read in ((self.carer, True), (self.staff, False), (self.finance, False)):
			with self.subTest(user=user):
				self.assertEqual(frappe.has_permission("Cit Person Note", "read", note, user=user), can_read)

		for user, can_read in ((self.carer, True), (self.staff, False)):
			frappe.set_user(user)
			listed = frappe.get_list("Cit Person Note", filters={"person": self.person}, pluck="name")
			self.assertEqual(note.name in listed, can_read, user)
