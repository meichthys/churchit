# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""One row of a table can't be saved or deleted past the checks of the record it belongs to, or taken from it."""

import frappe
from frappe.client import save, set_value
from frappe.utils import today

from churchit.cit_people.household import ADULT, CHILD
from churchit.tests.helpers import RollbackEachTest, ensure, ensure_user, make_person

USHER = "_Test Row Usher"
ELDER = "_Test Row Elder"


class TestTableRows(RollbackEachTest):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		for position in (USHER, ELDER):
			ensure("Cit Position Type", {"position": position})
		cls.member = ensure_user("_test_row_member@example.com", "Row")
		cls.person = make_person("_Test Row", "Member", user=cls.member, positions=[{"position": USHER}])
		cls.family = cls.make_family("_Test Row Family", (cls.person, ADULT), (cls.make_child("Own"), CHILD))
		cls.stranger = cls.make_child("Stranger")
		cls.strangers = cls.make_family("_Test Row Strangers", (cls.stranger, CHILD))

	@staticmethod
	def make_child(last_name):
		return make_person("_Test Row", last_name)

	@staticmethod
	def make_family(name, *members):
		rows = [{"member": person.name, "household_role": role} for person, role in members]
		return frappe.get_doc({"doctype": "Cit Family", "family_name": name, "members": rows}).insert()

	@staticmethod
	def make_collection(giver):
		gift = {
			"person": giver.name,
			"fund": ensure("Cit Fund", {"fund": "_Test Row Fund"}),
			"payment_type": ensure("Cit Payment Type", {"type": "_Test Row Cash"}),
			"amount": 10,
		}
		return frappe.get_doc(
			{"doctype": "Cit Collection", "date": today(), "expected_total": 10, "donations": [gift]}
		).insert()

	@staticmethod
	def make_missionary_address():
		"""An Address that a Missionary's Related Documents name in a row of Frappe's own Dynamic Link table."""
		address = {"address_title": "_Test Row", "address_type": "Personal", "address_line1": "1 Main St"}
		address = frappe.get_doc(
			{"doctype": "Address", **address, "city": "Antioch", "country": "United States"}
		).insert()
		missionary = frappe.get_doc(
			{
				"doctype": "Cit Missionary",
				"title": "_Test Row Missionary",
				"related_documents": [{"link_doctype": "Address", "link_name": address.name}],
			}
		).insert()
		return missionary, address

	def assert_refused(self, change, message="not one row of it"):
		with self.assertRaisesRegex(frappe.PermissionError, message):
			change()

	def test_a_member_cannot_put_another_familys_child_on_their_roster(self):
		"""An adult of the family opens and changes its children, so the roster decides whose record they reach."""
		row = {**self.family.members[1].as_dict(convert_dates_to_str=True), "member": self.stranger.name}

		frappe.set_user(self.member)
		self.assert_refused(lambda: save(row))
		self.assertFalse(frappe.has_permission("Cit Person", "read", doc=self.stranger.name))

	def test_nobody_changes_or_deletes_a_position_past_the_person(self):
		row = self.person.positions[0]
		office = ensure_user("_test_row_office@example.com", "Office", roles=("Church People Editor",))
		for user in (self.member, office, "Administrator"):
			with self.subTest(user=user):
				frappe.set_user(user)
				self.assert_refused(
					lambda: save({**row.as_dict(convert_dates_to_str=True), "position": ELDER})
				)
		self.assert_refused(lambda: frappe.delete_doc("Cit Position", row.name))
		self.assertEqual(frappe.db.get_value("Cit Position", row.name, "position"), USHER)

	def test_a_submitted_gift_is_neither_changed_nor_canceled_alone(self):
		collection = self.make_collection(self.person)
		collection.submit()
		gift = collection.donations[0].as_dict(convert_dates_to_str=True)

		self.assert_refused(lambda: save({**gift, "amount": 999}))
		self.assert_refused(lambda: save({**gift, "docstatus": 2}))
		self.assertEqual(frappe.db.get_value("Cit Donation", gift.name, ["amount", "docstatus"]), (10, 1))

	def test_a_row_is_not_sent_as_the_row_of_another_record(self):
		"""Frappe's own tables hold rows of its records too, which are open to more people."""
		missionary, address = self.make_missionary_address()
		row = missionary.related_documents[0].as_dict(convert_dates_to_str=True)
		theirs = {"parent": address.name, "parenttype": "Address", "parentfield": "links"}

		self.assert_refused(lambda: save({**row, **theirs}))

	def test_a_record_takes_no_row_from_another_record(self):
		"""Frappe finds a row by its name alone, so the save would move it."""
		message = "belongs to another record"
		family = frappe.get_doc("Cit Family", self.family.name).as_dict(convert_dates_to_str=True)
		family.members[1].name = self.strangers.members[0].name
		draft, submitted = (self.make_collection(self.person) for _collection in range(2))
		submitted.submit()
		draft = frappe.get_doc("Cit Collection", draft.name).as_dict(convert_dates_to_str=True)
		draft.donations[0].name = submitted.donations[0].name
		missionary, address = self.make_missionary_address()
		link = {"link_doctype": "Cit Person", "link_name": self.person.name}
		address = {
			**frappe.get_doc("Address", address.name).as_dict(convert_dates_to_str=True),
			"links": [{**link, "doctype": "Dynamic Link", "name": missionary.related_documents[0].name}],
		}

		for record in (draft, address):
			with self.subTest(record=record["doctype"]):
				self.assert_refused(lambda: save(record), message)
		frappe.set_user(self.member)
		self.assert_refused(lambda: save(family), message)

		self.assertEqual(
			frappe.get_all("Cit Family Members", {"parent": self.strangers.name}, pluck="member"),
			[self.stranger.name],
		)

	def test_a_submitted_record_takes_no_row_from_another_record(self):
		first, second = (self.make_collection(self.person) for _collection in range(2))
		for collection in (first, second):
			collection.submit()
		for docstatus in (1, 2):
			changed = frappe.get_doc("Cit Collection", first.name).as_dict(convert_dates_to_str=True)
			changed.donations[0].name = second.donations[0].name
			with self.subTest(docstatus=docstatus):
				self.assert_refused(
					lambda: save({**changed, "docstatus": docstatus}), "belongs to another record"
				)

	def test_a_change_through_the_record_still_works(self):
		"""Frappe saves the record itself for a value of one of its rows."""
		row = self.person.positions[0].name
		set_value("Cit Position", row, "position", ELDER)
		self.assertEqual(frappe.db.get_value("Cit Position", row, "position"), ELDER)

		person = frappe.get_doc("Cit Person", self.person.name)
		person.positions = []
		person.save()
		self.assertFalse(frappe.db.exists("Cit Position", row))

	def test_only_the_apps_own_code_saves_a_row_alone(self):
		"""A web form saves with ignore_permissions too, but its maker picks the fields."""
		row = self.person.positions[0]
		row.reload()
		row.position = ELDER
		row.save(ignore_permissions=True)
		self.assertEqual(frappe.db.get_value("Cit Position", row.name, "position"), ELDER)

		frappe.flags.in_web_form = True
		self.addCleanup(setattr, frappe.flags, "in_web_form", False)
		row.position = USHER
		self.assert_refused(lambda: row.save(ignore_permissions=True))

	def test_a_web_form_still_changes_a_users_time_zone(self):
		"""Frappe keeps it in a row of its own, whose parent is no doctype."""
		frappe.flags.in_web_form = True
		self.addCleanup(setattr, frappe.flags, "in_web_form", False)
		user = frappe.get_doc("User", self.member)
		user.time_zone = "Asia/Jerusalem"
		user.save(ignore_permissions=True)
		self.assertEqual(frappe.defaults.get_defaults(self.member).time_zone, "Asia/Jerusalem")
