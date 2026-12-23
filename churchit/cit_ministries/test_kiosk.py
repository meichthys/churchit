# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

import json
from unittest.mock import Mock, patch

import frappe
from frappe.api.v1 import document_list, read_doc
from frappe.permissions import add_user_permission
from frappe.utils import get_datetime

from churchit.cit_foundations.church_access import set_user_church
from churchit.cit_ministries.check_in_limits import RoomFullError, is_check_in_open
from churchit.cit_ministries.doctype.cit_event_check_in.cit_event_check_in import add_check_ins
from churchit.cit_ministries.kiosk import KIOSK_ROLE, check_in, find_household, get_household_title
from churchit.cit_ministries.page.check_in.check_in import check_in as station_check_in
from churchit.cit_people.accounts import link_portal_user
from churchit.tests.helpers import (
	RollbackEachTest,
	ensure,
	ensure_user,
	force_single_church,
	make_event,
	make_person,
	make_restriction,
	make_two_churches,
	set_private_people,
)
from churchit.www import check_in_kiosk

DAY = "2031-05-01"
PHONE = "(555) 019-4321"


class TestKiosk(RollbackEachTest):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		_root, cls.branch_a, cls.branch_b = make_two_churches()
		cls.addClassCleanup(frappe.clear_cache)
		cls.kiosk = ensure_user("_test_kiosk_a@example.com", "Kiosk", roles=(KIOSK_ROLE,))
		set_user_church(cls.kiosk, cls.branch_a)
		cls.volunteer = ensure_user("_test_kiosk_volunteer@example.com", "Kiosk", roles=("Church Check-In",))
		set_user_church(cls.volunteer, cls.branch_a)

		cls.self_type = ensure("Cit Event Type", {"type": "_Test Kiosk Type"})
		frappe.db.set_value("Cit Event Type", cls.self_type, "allow_self_check_in", 1)
		cls.event = cls.make_class("_Test Kiosk Class")
		cls.family = frappe.get_doc(
			{"doctype": "Cit Family", "family_name": "_Test Kiosk Family", "church": cls.branch_a}
		).insert(ignore_permissions=True)
		cls.parent = cls.make_member("Kim", phones=[{"phone_number": PHONE, "is_primary": 1}]).name
		cls.child = cls.make_member("Kit", photo="/files/kit.jpg", graduation_year=2036).name
		cls.sibling = cls.make_member("Kai").name
		cls.loner = make_person("Lone", "_Test Kiosk", church=cls.branch_a).name

		frappe.get_single("Cit Check-In Settings").save(ignore_permissions=True)
		frappe.db.set_single_value(
			"Cit Check-In Settings", {"check_in_opens_minutes": 60, "capacity_mode": "Warn"}
		)

	@classmethod
	def make_class(cls, name, **values):
		return make_event(
			name,
			type=cls.self_type,
			church=cls.branch_a,
			start_date=DAY,
			start_time="10:00:00",
			end_time="11:00:00",
			**values,
		).name

	@classmethod
	def make_member(cls, first_name, **values):
		return make_person(first_name, "_Test Kiosk", family=cls.family.name, church=cls.branch_a, **values)

	def setUp(self):
		super().setUp()
		self.at("09:30")
		self.enterContext(patch.object(frappe.db, "commit"))
		self.addCleanup(setattr, frappe.local, "form_dict", frappe._dict())

	def at(self, time):
		"""Run the rest of the test at *time* on DAY."""
		moment = get_datetime(f"{DAY} {time}")
		self.enterContext(patch("churchit.cit_ministries.check_in_limits.now_datetime", return_value=moment))
		self.enterContext(patch("churchit.cit_ministries.kiosk.today", return_value=DAY))

	def find(self, phone=PHONE):
		frappe.set_user(self.kiosk)
		try:
			return find_household(phone)
		finally:
			frappe.set_user("Administrator")

	def check_in(self, choices, phone=PHONE):
		frappe.set_user(self.kiosk)
		try:
			return check_in(phone, json.dumps(choices))
		finally:
			frappe.set_user("Administrator")

	def members(self, found):
		return {
			member["name"]: member["events"] for group in found["households"] for member in group["members"]
		}

	def test_a_kiosk_session_cannot_read_people_over_rest(self):
		self.assertEqual(frappe.db.get_value("User", self.kiosk, "user_type"), "Website User")
		frappe.set_user(self.kiosk)
		frappe.local.form_dict = frappe._dict()
		self.assertRaises(frappe.PermissionError, document_list, "Cit Person")
		self.assertRaises(frappe.PermissionError, read_doc, "Cit Person", self.child)

	def test_a_kiosk_sign_in_adds_no_person(self):
		frappe.set_user(self.kiosk)
		link_portal_user()
		frappe.set_user("Administrator")
		self.assertFalse(frappe.db.exists("Cit Person", {"user": self.kiosk}))

	def test_a_check_in_locks_the_event_then_the_code_then_the_check_ins(self):
		locks = Mock()
		for method in ("get_value", "get_single_value", "get_values"):
			locks.attach_mock(
				self.enterContext(patch.object(frappe.db, method, wraps=getattr(frappe.db, method))), method
			)

		self.check_in({self.child: self.event})

		locked = [call.args[0] for call in locks.mock_calls if call.kwargs.get("for_update")]
		self.assertEqual(
			list(dict.fromkeys(locked)), ["Cit Event", "Cit Check-In Settings", "Cit Event Check-In"]
		)

	def test_a_whole_phone_number_finds_the_household_with_names_photos_and_grades_only(self):
		found = self.find()

		self.assertEqual([{"name", "event_name", "start_time"}], [set(row) for row in found["events"]])
		(household,) = found["households"]
		kit = next(member for member in household["members"] if member["name"] == self.child)
		self.assertEqual(set(kit), {"name", "full_name", "photo", "grade", "events", "checked_in"})
		self.assertEqual(kit["photo"], "/files/kit.jpg")
		self.assertEqual(kit["grade"], frappe.db.get_value("Cit Person", self.child, "grade"))
		self.assertEqual(
			self.members(found),
			{person: [self.event] for person in (self.parent, self.child, self.sibling)},
		)

	def test_a_household_is_headed_by_its_adults_or_its_last_name(self):
		def set_roles(adult_role):
			for person, role in ((self.parent, adult_role), (self.child, "Child"), (self.sibling, "Child")):
				frappe.db.set_value(
					"Cit Family Members",
					{"parent": self.family.name, "member": person},
					"household_role",
					role,
				)

		set_roles("Adult")
		self.assertEqual(self.find()["households"][0]["family_name"], "Kim _Test Kiosk")

		set_roles("Child")
		self.assertEqual(self.find()["households"][0]["family_name"], "_Test Kiosk household")

	def test_a_household_is_not_headed_by_adults_the_kiosk_does_not_offer(self):
		for person, role in ((self.parent, "Adult"), (self.child, "Child"), (self.sibling, "Child")):
			frappe.db.set_value(
				"Cit Family Members", {"parent": self.family.name, "member": person}, "household_role", role
			)
		group = {
			"family": self.family.name,
			"family_name": self.family.name,
			"members": [frappe.get_doc("Cit Person", self.parent)],
		}

		self.assertEqual(get_household_title(group, [{"name": self.parent}]), "Kim _Test Kiosk")
		self.assertEqual(get_household_title(group, [{"name": self.child}]), "_Test Kiosk household")

	def test_someone_checked_in_already_comes_marked(self):
		self.check_in({self.child: self.event})

		(household,) = self.find()["households"]

		self.assertEqual(
			{member["name"]: member["checked_in"] for member in household["members"]},
			{self.parent: False, self.child: True, self.sibling: False},
		)

	def test_someone_checked_in_to_one_event_is_still_offered_the_others(self):
		later = self.make_class("_Test Kiosk Later Class")
		self.check_in({self.child: self.event})

		kit = next(
			member for member in self.find()["households"][0]["members"] if member["name"] == self.child
		)

		self.assertEqual((kit["checked_in"], kit["events"]), (False, [later]))

	def test_a_whole_national_number_finds_the_number_stored_with_its_country_code(self):
		frappe.db.set_value(
			"Cit Phone Number",
			{"parent": self.parent},
			{"phone_number": "+1 (555) 019-4321", "digits": "15550194321"},
		)

		self.assertEqual(set(self.members(self.find())), {self.parent, self.child, self.sibling})
		self.assertEqual(
			set(self.members(self.find("1 555 019 4321"))), {self.parent, self.child, self.sibling}
		)
		for partial in ("0194321", "550194321"):
			self.assertEqual(self.find(partial)["households"], [], partial)

	def test_a_private_photo_is_not_sent(self):
		frappe.db.set_value("Cit Person", self.child, "photo", "/private/files/kit.jpg")
		kit = next(
			member
			for household in self.find()["households"]
			for member in household["members"]
			if member["name"] == self.child
		)
		self.assertIsNone(kit["photo"])

	def test_a_familys_phone_finds_its_members(self):
		frappe.db.set_value(
			"Cit Phone Number",
			{"parent": self.parent},
			{"parenttype": "Cit Family", "parent": self.family.name},
		)
		self.assertEqual(set(self.members(self.find())), {self.parent, self.child, self.sibling})

	def test_a_partial_phone_number_or_a_person_id_finds_nobody(self):
		for lookup in ("0194321", "5550194", "555 019 43210", self.child, ""):
			found = self.find(lookup)
			self.assertEqual(found["households"], [], lookup)
			self.assertEqual([row["name"] for row in found["events"]], [self.event], lookup)

	def test_an_event_whose_type_does_not_allow_self_check_in_is_refused(self):
		staffed = make_event("_Test Kiosk Staffed", church=self.branch_a, start_date=DAY, start_time="10:00")
		self.assertNotIn(staffed.name, {row["name"] for row in self.find()["events"]})
		self.assertRaises(frappe.PermissionError, self.check_in, {self.child: staffed.name})
		self.assertFalse(frappe.db.exists("Cit Event Check-In", {"event": staffed.name}))

	def test_an_event_outside_its_window_is_refused(self):
		for time in ("08:59", "11:01"):
			self.at(time)
			self.assertEqual(self.find(), {"events": [], "households": []}, time)
			self.assertRaises(frappe.PermissionError, self.check_in, {self.child: self.event})

	def test_check_in_opens_the_set_minutes_before_the_start_and_closes_at_the_end(self):
		frappe.db.set_single_value("Cit Check-In Settings", "check_in_opens_minutes", 15)
		for time, is_open in (("09:44", False), ("09:45", True), ("11:00", True), ("11:01", False)):
			self.at(time)
			self.assertEqual(is_check_in_open(self.event), is_open, time)

		all_day = self.make_class("_Test Kiosk All Day", all_day=1)
		self.at("06:00")
		self.assertTrue(is_check_in_open(all_day))

	def test_a_check_in_is_regular_and_prints_through_the_churchs_printer(self):
		settings = frappe.get_single("Cit Check-In Settings")
		settings.append(
			"printers",
			{
				"church": self.branch_a,
				"name_tag_printing": "Zebra Browser Print",
				"printer_name": "_Test Kiosk Zebra",
			},
		)
		settings.save(ignore_permissions=True)

		result = self.check_in({self.child: self.event})

		check_in = frappe.get_doc("Cit Event Check-In", {"event": self.event, "person": self.child})
		self.assertEqual(check_in.check_in_kind, "Regular")
		self.assertEqual(result["count"], 1)
		self.assertEqual(result["print"]["method"], "Zebra Browser Print")
		self.assertEqual(result["print"]["printer_name"], "_Test Kiosk Zebra")
		self.assertIn("^XA", result["print"]["content"])

	def test_a_second_check_in_prints_nothing(self):
		self.check_in({self.child: self.event})
		result = self.check_in({self.child: self.event, self.sibling: self.event})
		self.assertEqual(result["print"]["count"], 1)
		self.assertIsNone(self.check_in({self.child: self.event})["print"])

	def test_a_kiosk_prints_a_new_code_but_never_one_the_household_already_holds(self):
		frappe.db.set_single_value("Cit Check-In Settings", "security_codes", 1)
		result = self.check_in({self.sibling: self.event})
		code = frappe.db.get_value(
			"Cit Event Check-In", {"event": self.event, "person": self.sibling}, "security_code"
		)
		self.assertIn(code, result["print"]["content"])
		self.assertFalse(result["has_earlier_code"])

		staffed = make_event("_Test Kiosk Staffed", church=self.branch_a, start_date=DAY, start_time="10:00")
		(earlier,) = add_check_ins(staffed.name, [self.child])
		self.assertEqual(frappe.db.get_value("Cit Event Check-In", earlier, "security_code"), code)
		result = self.check_in({self.parent: self.event})

		self.assertNotIn(code, result["print"]["content"])
		self.assertTrue(result["has_earlier_code"])
		self.assertEqual(
			frappe.db.get_value(
				"Cit Event Check-In", {"event": self.event, "person": self.parent}, "security_code"
			),
			code,
		)

	def test_an_adult_alone_gets_a_name_tag_with_no_code(self):
		frappe.db.set_single_value("Cit Check-In Settings", "security_codes", 1)
		frappe.db.set_value("Cit Person", self.parent, "life_stage", "Adult")

		result = self.check_in({self.parent: self.event})
		self.assertEqual((result["print"]["count"], result["has_earlier_code"]), (1, False))
		self.assertNotIn("pickup-title", result["print"]["content"].split("</style>")[-1])

		result = self.check_in({self.child: self.event})
		self.assertFalse(result["has_earlier_code"], "the child's pickup tag prints")
		self.assertIn("pickup-title", result["print"]["content"].split("</style>")[-1])

	def test_a_parent_and_a_child_at_two_events_print_one_pickup_tag(self):
		frappe.db.set_single_value("Cit Check-In Settings", "security_codes", 1)
		frappe.db.set_value("Cit Person", self.parent, "life_stage", "Adult")
		later = self.make_class("_Test Kiosk Later Class")

		result = self.check_in({self.parent: self.event, self.child: later})

		codes = dict(
			frappe.get_all(
				"Cit Event Check-In",
				{"event": ("in", [self.event, later])},
				["person", "security_code"],
				as_list=True,
			)
		)
		self.assertIsNone(codes[self.parent])
		self.assertTrue(codes[self.child])
		self.assertEqual(result["print"]["content"].count('<div class="pickup-title">'), 1)

	def test_the_station_warns_when_a_kiosk_gave_out_the_code(self):
		frappe.db.set_single_value("Cit Check-In Settings", "security_codes", 1)
		self.assertNotIn("code_warning", station_check_in(self.event, [self.loner]))

		later = self.make_class("_Test Kiosk Later Class")
		self.check_in({self.child: self.event})
		self.assertIn("kiosk", station_check_in(later, [self.sibling])["code_warning"])

	def test_a_restricted_child_with_no_family_is_an_unknown_number(self):
		frappe.db.set_value("Cit Phone Number", {"parent": self.parent}, "parent", self.loner)
		self.assertIn(self.loner, self.members(self.find()))

		make_restriction(self.loner, None, restricted_name="_Test Stranger")
		self.assertEqual(self.find()["households"], [])

	def test_a_restricted_childs_household_is_an_unknown_number(self):
		unknown = self.find("555 010 0000")
		restriction = make_restriction(self.child, None, restricted_name="_Test Stranger")

		self.assertEqual(self.find(), unknown)
		for person in (self.child, self.sibling, self.parent):
			self.assertRaises(frappe.PermissionError, self.check_in, {person: self.event})

		restriction.db_set("valid_until", "2001-01-01")
		self.assertIn(self.child, self.members(self.find()))

	def test_a_restricted_child_whom_the_kiosk_may_not_show_hides_the_household_too(self):
		make_restriction(self.child, None, restricted_name="_Test Stranger")
		set_private_people(True)
		self.addCleanup(set_private_people, False)
		frappe.db.set_value("Cit Person", self.child, "church", self.branch_b)

		self.assertEqual(self.find()["households"], [])

	def test_another_household_with_the_same_number_is_still_found(self):
		make_restriction(self.child, None, restricted_name="_Test Stranger")
		neighbor = make_person(
			"Ned",
			"_Test Neighbor",
			church=self.branch_a,
			phones=[
				{
					"phone_number": PHONE,
					"is_primary": 1,
					"shared_from_type": "Cit Person",
					"shared_from": self.parent,
				}
			],
		).name

		self.assertEqual(self.members(self.find()), {neighbor: [self.event]})

	def test_a_kiosk_without_exactly_one_church_is_refused(self):
		self.addCleanup(frappe.clear_cache, user=self.kiosk)
		frappe.local.form_dict = frappe._dict(church=self.branch_b)
		add_user_permission("Cit Church", self.branch_b, self.kiosk, ignore_permissions=True)
		frappe.db.set_value("User Permission", {"user": self.kiosk, "allow": "Cit Church"}, "is_default", 0)
		frappe.clear_cache(user=self.kiosk)
		self.assertRaises(frappe.PermissionError, self.find)
		self.assertRaises(frappe.PermissionError, self.check_in, {self.child: self.event})

		frappe.db.delete("User Permission", {"user": self.kiosk, "allow": "Cit Church"})
		frappe.clear_cache(user=self.kiosk)
		self.assertRaises(frappe.PermissionError, self.find)

	def test_a_person_the_phone_did_not_find_is_refused(self):
		self.assertRaises(frappe.PermissionError, self.check_in, {self.loner: self.event})
		for choices in ({}, [self.child], {self.child: [self.event]}):
			self.assertRaises(frappe.PermissionError, self.check_in, choices)

	def test_block_mode_refuses_a_full_room(self):
		frappe.db.set_single_value("Cit Check-In Settings", "capacity_mode", "Block")
		room = ensure(
			"Cit Room",
			{"room_name": "_Test Kiosk Room"},
			{"room_name": "_Test Kiosk Room", "capacity": 1, "is_bookable": 1},
		)
		frappe.get_doc(
			{
				"doctype": "Cit Room Booking",
				"room": room,
				"requester": self.parent,
				"purpose": "_Test kiosk",
				"start_datetime": f"{DAY} 10:00:00",
				"end_datetime": f"{DAY} 11:00:00",
				"event": self.event,
				"status": "Approved",
			}
		).insert(ignore_permissions=True)

		self.check_in({self.child: self.event})
		self.assertRaises(RoomFullError, self.check_in, {self.sibling: self.event})

	def test_a_child_outside_the_bounds_is_not_offered_that_event(self):
		bounded = self.make_class("_Test Kiosk Toddlers", max_age=3)
		offered = self.members(self.find())
		self.assertEqual(offered[self.child], [self.event])
		self.assertRaises(frappe.PermissionError, self.check_in, {self.child: bounded})

	def test_with_private_people_another_churchs_household_comes_only_to_a_shared_event(self):
		set_private_people(True)
		self.addCleanup(set_private_people, False)
		frappe.db.set_value("Cit Person", {"family": self.family.name}, "church", self.branch_b)
		self.assertEqual(self.find()["households"], [])

		joint = self.make_class("_Test Kiosk Joint", is_shared=1)
		self.assertEqual(self.members(self.find())[self.child], [joint])
		self.assertRaises(frappe.PermissionError, self.check_in, {self.child: self.event})

	def test_single_church_mode_still_finds_the_household(self):
		force_single_church()
		self.assertEqual(self.members(self.find())[self.child], [self.event])

	def test_only_a_kiosk_may_call(self):
		frappe.set_user(self.volunteer)
		self.assertRaises(frappe.PermissionError, find_household, PHONE)
		self.assertRaises(frappe.PermissionError, check_in, PHONE, json.dumps({self.child: self.event}))

	def test_the_page_sends_guests_to_sign_in_and_refuses_everyone_but_a_kiosk(self):
		frappe.set_user("Guest")
		self.assertRaises(frappe.Redirect, check_in_kiosk.get_context, frappe._dict())
		frappe.set_user(self.volunteer)
		self.assertRaises(frappe.PermissionError, check_in_kiosk.get_context, frappe._dict())

		frappe.set_user(self.kiosk)
		context = frappe._dict()
		check_in_kiosk.get_context(context)
		self.assertEqual(context.church_name, "_Test Scope A")
