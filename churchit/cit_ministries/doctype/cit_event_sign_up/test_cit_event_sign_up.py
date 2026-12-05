# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

import json

import frappe
from frappe.api.v1 import update_doc
from frappe.exceptions import ValidationError
from frappe.tests.utils import FrappeTestCase

from churchit.cit_ministries.doctype.cit_event_sign_up.cit_event_sign_up import (
	get_event_item_totals,
	get_event_items,
	get_item_status,
)
from churchit.tests.helpers import (
	RollbackEachTest,
	ensure_user,
	make_event,
	make_person,
	make_two_churches,
)

SIGN_UP = "Cit Event Sign-Up"


def _ensure(doctype, filters, values):
	name = frappe.db.exists(doctype, filters)
	if name:
		return name
	return frappe.get_doc({"doctype": doctype, **values}).insert(ignore_permissions=True).name


def _ensure_church_user(email, first_name):
	if not frappe.db.exists("User", email):
		user = frappe.new_doc("User")
		user.update({"email": email, "first_name": first_name})
		user.flags.no_welcome_mail = True
		user.append("roles", {"role": "Church User"})
		user.insert(ignore_permissions=True)
	return email


class TestEventSignUp(FrappeTestCase):
	def setUp(self):
		self.event_type = _ensure(
			"Cit Event Type", {"type": "_Test Signup Type"}, {"type": "_Test Signup Type"}
		)
		self.event = _ensure(
			"Cit Event",
			{"event_name": "_Test Signup Event"},
			{
				"event_name": "_Test Signup Event",
				"type": self.event_type,
				"start_date": "2031-05-01",
				"allow_sign_ups": 1,
			},
		)
		self.closed_event = _ensure(
			"Cit Event",
			{"event_name": "_Test Closed Event"},
			{
				"event_name": "_Test Closed Event",
				"type": self.event_type,
				"start_date": "2031-05-01",
				"allow_sign_ups": 0,
			},
		)
		self.person = _ensure("Cit Person", {"first_name": "_Test Signer"}, {"first_name": "_Test Signer"})
		self.other_person = _ensure(
			"Cit Person", {"first_name": "_Test Other"}, {"first_name": "_Test Other"}
		)

	def tearDown(self):
		# Sign-ups outlive the per-test rollback, and the duplicate guard would then
		# trip on rows left behind by earlier tests in the same run.
		frappe.set_user("Administrator")
		for name in frappe.get_all(
			"Cit Event Sign-Up",
			filters={"event": ["in", [self.event, self.closed_event]]},
			pluck="name",
		):
			frappe.delete_doc("Cit Event Sign-Up", name, force=True, ignore_permissions=True)

	def _sign_up(self, person=None, event=None, **values):
		return frappe.get_doc(
			{
				"doctype": "Cit Event Sign-Up",
				"event": event or self.event,
				"person": person or self.person,
				**values,
			}
		).insert(ignore_permissions=True)

	def _attendance_for(self, person):
		event_doc = frappe.get_doc("Cit Event", self.event)
		return [row.attendance_type for row in event_doc.attendance if row.person == person]

	def test_sign_up_blocked_when_event_disallows_it(self):
		with self.assertRaises(ValidationError):
			self._sign_up(event=self.closed_event)

	def test_duplicate_sign_up_for_same_person_is_rejected(self):
		self._sign_up()
		with self.assertRaises(ValidationError):
			self._sign_up()

	def test_manager_can_sign_up_on_behalf_of_another_person(self):
		self.assertEqual(self._sign_up(person=self.other_person).person, self.other_person)

	def test_non_manager_cannot_sign_up_as_someone_else(self):
		email = _ensure_church_user("_test_signup_user@example.com", "_Test Signup User")
		frappe.db.set_value("Cit Person", self.person, "user", email)
		frappe.set_user(email)
		# Submitting someone else's Person must be overridden with the caller's own.
		self.assertEqual(self._sign_up(person=self.other_person).person, self.person)

	def test_member_cannot_sign_up_twice_from_the_portal(self):
		email = _ensure_church_user("_test_signup_user@example.com", "_Test Signup User")
		frappe.db.set_value("Cit Person", self.person, "user", email)
		frappe.set_user(email)
		# The portal form sends no person, so the check has to use the member's own.
		frappe.get_doc({"doctype": "Cit Event Sign-Up", "event": self.event}).insert(ignore_permissions=True)
		with self.assertRaises(ValidationError):
			frappe.get_doc({"doctype": "Cit Event Sign-Up", "event": self.event}).insert(
				ignore_permissions=True
			)

	def test_non_manager_without_a_person_record_is_rejected(self):
		frappe.set_user(_ensure_church_user("_test_orphan_user@example.com", "_Test Orphan"))
		with self.assertRaises(ValidationError):
			self._sign_up()

	def test_attending_adds_a_signed_up_attendance_row(self):
		self._sign_up(attending=1)
		self.assertEqual(self._attendance_for(self.person), ["Signed-Up"])

	def test_saving_a_sign_up_keeps_a_recorded_attendance(self):
		"""Editing a sign-up after the event must not turn a check-in back into a sign-up."""
		sign_up = self._sign_up(attending=1)
		event_doc = frappe.get_doc("Cit Event", self.event)
		row = next(row for row in event_doc.attendance if row.person == self.person)
		row.attendance_type = "Checked-In"
		event_doc.save(ignore_permissions=True)

		sign_up.notes = "Running late"
		sign_up.save(ignore_permissions=True)

		self.assertEqual(self._attendance_for(self.person), ["Checked-In"])

	def test_not_attending_adds_no_attendance_row(self):
		self._sign_up(attending=0)
		self.assertEqual(self._attendance_for(self.person), [])

	def test_clearing_attending_removes_the_attendance_row(self):
		sign_up = self._sign_up(attending=1)
		sign_up.attending = 0
		sign_up.save(ignore_permissions=True)
		self.assertEqual(self._attendance_for(self.person), [])

	def test_deleting_sign_up_removes_the_attendance_row(self):
		self._sign_up(attending=1).delete()
		self.assertEqual(self._attendance_for(self.person), [])

	def test_title_is_built_from_event_and_person(self):
		self.assertIn("_Test Signup Event", self._sign_up().title)


class TestEventSignUpItems(FrappeTestCase):
	"""Sign-up item totals across the sign-ups for one event."""

	def setUp(self):
		self.item = _ensure("Cit Sign-Up Item", {"item": "_Test Dish"}, {"item": "_Test Dish"})
		self.other_item = _ensure("Cit Sign-Up Item", {"item": "_Test Drink"}, {"item": "_Test Drink"})
		self.event = make_event("_Test Potluck", allow_sign_ups=1)
		self.event.append("table_cxhh", {"item": self.item, "quantity_needed": 5})
		self.event.append("table_cxhh", {"item": self.other_item, "quantity_needed": 2})
		self.event.save(ignore_permissions=True)

	def tearDown(self):
		frappe.set_user("Administrator")
		for name in frappe.get_all("Cit Event Sign-Up", filters={"event": self.event.name}, pluck="name"):
			frappe.delete_doc("Cit Event Sign-Up", name, force=True, ignore_permissions=True)

	def _sign_up(self, first_name, quantity):
		person = _ensure("Cit Person", {"first_name": first_name}, {"first_name": first_name})
		sign_up = frappe.get_doc({"doctype": "Cit Event Sign-Up", "event": self.event.name, "person": person})
		sign_up.append("table_iprj", {"item": self.item, "my_quantity": quantity})
		return sign_up.insert(ignore_permissions=True)

	def test_item_row_mirrors_the_quantity_needed_from_the_event(self):
		sign_up = self._sign_up("_Test Bringer One", 2)
		self.assertEqual(sign_up.table_iprj[0].quantity_needed, 5)

	def test_item_status_sums_quantities_across_sign_ups(self):
		first = self._sign_up("_Test Bringer One", 2)
		self._sign_up("_Test Bringer Two", 3)

		self.assertEqual(
			get_item_status(self.event.name, self.item),
			{"quantity_needed": 5, "quantity_signed_up": 5},
		)
		# Excluding one sign-up shows what everyone else brings.
		self.assertEqual(
			get_item_status(self.event.name, self.item, exclude_sign_up=first.name)["quantity_signed_up"],
			3,
		)

	def test_item_totals_cover_every_configured_item(self):
		self._sign_up("_Test Bringer One", 4)
		self.assertEqual(
			get_event_item_totals(self.event.name),
			{
				self.item: {"quantity_needed": 5, "quantity_signed_up": 4},
				self.other_item: {"quantity_needed": 2, "quantity_signed_up": 0},
			},
		)

	def test_event_items_search_is_scoped_to_the_event(self):
		rows = get_event_items("Cit Sign-Up Item", "Dish", "name", 0, 20, {"event": self.event.name})
		self.assertEqual([row[0] for row in rows], [self.item])
		self.assertEqual(get_event_items("Cit Sign-Up Item", "", "name", 0, 20, {}), [])


class TestEventSignUpChurches(RollbackEachTest):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		_root, cls.branch_a, cls.branch_b = make_two_churches()
		cls.editor_a = ensure_user("_test_signup_a@example.com", "Editor", roles=("Church People Editor",))
		make_person("_Test Signup", "Editor", church=cls.branch_a, user=cls.editor_a)
		cls.event_a, cls.event_b = (
			make_event(f"_Test Signup {key}", church=church, allow_sign_ups=1).name
			for key, church in (("A", cls.branch_a), ("B", cls.branch_b))
		)
		# Both in A, so the editor may read them whether or not the directory is private.
		cls.first, cls.second = (
			make_person("_Test Signup", name, church=cls.branch_a).name for name in ("First", "Second")
		)

	def tearDown(self):
		frappe.local.form_dict = frappe._dict()
		super().tearDown()

	def test_only_the_events_church_signs_people_up_or_moves_a_sign_up(self):
		"""Frappe checks the church the caller sends, before the sign-up takes the event's church."""
		theirs = frappe.new_doc(SIGN_UP, event=self.event_b, person=self.second).insert().name
		frappe.set_user(self.editor_a)

		with self.assertRaises(frappe.PermissionError):
			frappe.new_doc(SIGN_UP, event=self.event_b, person=self.first).insert()
		self.assertEqual(
			frappe.new_doc(SIGN_UP, event=self.event_a, person=self.first).insert().church,
			self.branch_a,
		)

		frappe.local.form_dict = frappe._dict(
			data=json.dumps({"event": self.event_a, "church": self.branch_a})
		)
		with self.assertRaises(frappe.PermissionError):
			update_doc(SIGN_UP, theirs)
		self.assertEqual(frappe.db.get_value(SIGN_UP, theirs, "event"), self.event_b)


class TestSignUpAfterDeath(RollbackEachTest):
	def test_a_sign_up_for_someone_who_died_saves_with_a_warning(self):
		person = make_person("_Test Signup", "Departed")
		frappe.db.set_value("Cit Person", person.name, {"is_deceased": 1, "deceased_date": "2020-01-01"})
		event = make_event("_Test Signup After Death", allow_sign_ups=1)
		frappe.local.message_log = []

		sign_up = frappe.get_doc({"doctype": SIGN_UP, "event": event.name, "person": person.name}).insert(
			ignore_permissions=True
		)

		self.assertTrue(frappe.db.exists(SIGN_UP, sign_up.name))
		self.assertIn("died on", frappe.local.message_log[-1]["message"])
