# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""A position's Role Profile follows the people who hold it, and only a System Manager gives it out."""

import json
from unittest.mock import patch

import frappe
from frappe.utils import add_days, today
from frappe.website.doctype.web_form.web_form import accept

from churchit.cit_people.accounts import link_portal_user
from churchit.cit_people.member_access import is_portal_member
from churchit.cit_people.merge import merge_people
from churchit.cit_people.position_profiles import STARTER_PROFILES, sync_all_role_profiles
from churchit.patches.v2_0 import add_church_discipline, move_position_role_profiles
from churchit.tests.helpers import RollbackEachTest, ensure, ensure_user, force_single_church, make_person

PROFILE = "Church Discipline"
CHECK_IN = "Church Check-In Volunteer"
LEADER = "_Test Profile Elder"
USHER = "_Test Profile Usher"
GREETER = "_Test Profile Greeter"


def make_login(email, role_profiles=()):
	"""A login with roles by hand (a member who signed up), or with *role_profiles*."""
	if not role_profiles:
		return ensure_user(email, "Login")
	user = frappe.get_doc(
		{
			"doctype": "User",
			"email": email,
			"first_name": "Login",
			"role_profiles": [{"role_profile": profile} for profile in role_profiles],
		}
	)
	user.flags.no_welcome_mail = True
	return user.insert(ignore_permissions=True).name


def profiles_of(user):
	return {row.role_profile for row in frappe.get_doc("User", user).role_profiles}


def set_profiles(position_type, *profiles):
	doc = frappe.get_doc("Cit Position Type", position_type)
	doc.set("role_profiles", [{"role_profile": profile} for profile in profiles])
	doc.save()


def get_profiles(position_type):
	return {row.role_profile for row in frappe.get_doc("Cit Position Type", position_type).role_profiles}


def position(position_type, start_date=None, end_date=None):
	return {"position": position_type, "start_date": start_date, "end_date": end_date}


class PositionProfilesTestCase(RollbackEachTest):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		force_single_church()
		ensure(
			"Cit Position Type",
			{"position": LEADER},
			{"position": LEADER, "role_profiles": [{"role_profile": PROFILE}]},
		)
		ensure("Cit Position Type", {"position": USHER})
		cls.office = ensure_user(
			"_test_profile_office@example.com", "Office", roles=("Church Staff", "Church People Editor")
		)

	def end_positions(self, person, user=None):
		doc = frappe.get_doc("Cit Person", person)
		for row in doc.positions:
			row.end_date = today()
		if user:
			frappe.set_user(user)
		doc.save()
		frappe.set_user("Administrator")


class TestHoldersGetTheProfile(PositionProfilesTestCase):
	def test_a_member_holds_the_role_while_the_position_is_open(self):
		"""A member's roles are given by hand, so they get the profile's roles and keep their own."""
		member = make_login("_test_profile_member@example.com")
		person = make_person(
			"_Test Profile", "Member", user=member, positions=[position(LEADER, add_days(today(), -30))]
		).name

		self.assertTrue({PROFILE, "Church User"} <= set(frappe.get_roles(member)))
		self.assertEqual(frappe.db.get_value("User", member, "user_type"), "System User")
		self.assertTrue(is_portal_member(member))

		self.end_positions(person)
		self.assertNotIn(PROFILE, frappe.get_roles(member))
		self.assertEqual(frappe.db.get_value("User", member, "user_type"), "Website User")

	def test_a_login_with_profiles_gets_the_profile_and_keeps_its_others(self):
		staff = make_login("_test_profile_staff@example.com", ("Church Staff",))
		person = make_person("_Test Profile", "Staff", user=staff, positions=[position(LEADER)]).name
		self.assertEqual(profiles_of(staff), {"Church Staff", PROFILE})

		self.end_positions(person)
		self.assertEqual(profiles_of(staff), {"Church Staff"})

	def test_the_last_profile_takes_its_roles_along(self):
		"""Frappe keeps the roles of a user left with no profile."""
		leader = make_login("_test_profile_leader@example.com", (PROFILE,))
		person = make_person("_Test Profile", "Leader", user=leader, positions=[position(LEADER)]).name

		self.end_positions(person)
		self.assertEqual(profiles_of(leader), set())
		self.assertNotIn(PROFILE, frappe.get_roles(leader))

	def test_a_position_that_starts_later_gives_the_profile_on_its_day(self):
		member = make_login("_test_profile_later@example.com")
		tomorrow = add_days(today(), 1)
		person = make_person("_Test Profile", "Later", user=member, positions=[position(LEADER, tomorrow)])
		self.assertNotIn(PROFILE, frappe.get_roles(member))

		frappe.db.set_value("Cit Position", person.positions[0].name, "start_date", today())
		sync_all_role_profiles()
		self.assertIn(PROFILE, frappe.get_roles(member))

	def test_a_profile_that_no_position_gave_stays(self):
		clerk = make_login("_test_profile_clerk@example.com", ("Church Staff", PROFILE))
		make_person("_Test Profile", "Clerk", user=clerk, positions=[position(USHER)])

		sync_all_role_profiles()
		self.assertEqual(profiles_of(clerk), {"Church Staff", PROFILE})

	def test_unlinking_or_deleting_the_person_takes_the_profile(self):
		for way in ("unlink", "delete"):
			with self.subTest(way):
				member = make_login(f"_test_profile_{way}@example.com")
				person = make_person("_Test Profile", way, user=member, positions=[position(LEADER)])
				if way == "unlink":
					person.user = None
					person.save()
				else:
					person.delete()
				self.assertNotIn(PROFILE, frappe.get_roles(member))

	def test_a_change_to_the_position_types_profiles_reaches_its_holders(self):
		member = make_login("_test_profile_type@example.com")
		make_person("_Test Profile", "Type", user=member, positions=[position(LEADER)])

		set_profiles(LEADER)
		self.assertNotIn(PROFILE, frappe.get_roles(member))

		set_profiles(LEADER, PROFILE)
		self.assertIn(PROFILE, frappe.get_roles(member))

	def test_a_merge_of_position_types_takes_the_profiles_of_the_one_that_goes(self):
		ensure("Cit Position Type", {"position": GREETER})
		member = make_login("_test_profile_moved@example.com")
		make_person("_Test Profile", "Moved", user=member, positions=[position(LEADER)])

		frappe.rename_doc("Cit Position Type", LEADER, GREETER, merge=True)
		self.assertNotIn(PROFILE, frappe.get_roles(member))

	def test_a_position_gives_and_takes_each_of_its_profiles(self):
		member = make_login("_test_profile_two@example.com")
		person = make_person("_Test Profile", "Two", user=member, positions=[position(LEADER)]).name
		set_profiles(LEADER, PROFILE, CHECK_IN)
		self.assertLessEqual({PROFILE, "Church Check-In"}, set(frappe.get_roles(member)))

		set_profiles(LEADER, CHECK_IN)
		self.assertNotIn(PROFILE, frappe.get_roles(member))
		self.assertIn("Church Check-In", frappe.get_roles(member))

		self.end_positions(person)
		self.assertNotIn("Church Check-In", frappe.get_roles(member))


class TestOnlyASystemManagerGivesTheProfile(PositionProfilesTestCase):
	def test_the_office_cannot_give_the_position_to_a_person_with_a_login(self):
		member = make_login("_test_profile_refused@example.com")
		name = make_person("_Test Profile", "Refused", user=member).name

		frappe.set_user(self.office)
		for position_type in (LEADER, USHER):
			person = frappe.get_doc("Cit Person", name)
			person.append("positions", position(position_type))
			if position_type == LEADER:
				with self.assertRaisesRegex(frappe.PermissionError, "give the position"):
					person.save()
			else:
				person.save()
		self.assertNotIn(PROFILE, frappe.get_roles(member))

	def test_the_office_records_the_position_for_a_person_without_a_login_but_cannot_link_one(self):
		login = make_login("_test_profile_unlinked@example.com")
		name = make_person("_Test Profile", "Unlinked").name

		frappe.set_user(self.office)
		person = frappe.get_doc("Cit Person", name)
		person.append("positions", position(LEADER))
		person.save()

		person.user = login
		with self.assertRaisesRegex(frappe.PermissionError, "link a login"):
			person.save()

	def test_a_web_form_does_not_give_the_position_or_the_login_either(self):
		"""A web form saves past the permissions of the person who fills it in."""
		self.addCleanup(frappe.flags.pop, "in_web_form", None)
		member = make_login("_test_profile_web_form@example.com")
		fields = (("first_name", "Data"), ("user", "Link"), ("positions", "Table"))
		form = frappe.get_doc(
			{
				"doctype": "Web Form",
				"title": "_Test Profile Form",
				"doc_type": "Cit Person",
				"published": 1,
				"login_required": 1,
				"web_form_fields": [{"fieldname": name, "fieldtype": kind} for name, kind in fields],
			}
		).insert()
		answers = {"first_name": "_Test Profile Web", "user": member, "positions": [position(LEADER)]}

		frappe.set_user(member)
		with self.assertRaisesRegex(frappe.PermissionError, "link a login"):
			accept(form.name, json.dumps(answers))
		frappe.set_user("Administrator")
		self.assertNotIn(PROFILE, frappe.get_roles(member))

	def test_the_office_cannot_give_the_position_for_longer(self):
		"""A System Manager gave it from a later day, or up to one."""
		next_week, next_month = add_days(today(), 7), add_days(today(), 30)
		for dates, longer in (
			((next_month, None), ({"start_date": today()}, {"start_date": next_week}, {"start_date": None})),
			(("2024-01-01", next_week), ({"end_date": None}, {"end_date": next_month})),
		):
			member = make_login(f"_test_profile_{len(longer)}@example.com")
			rows = [position(LEADER, *dates)]
			name = make_person("_Test Profile", "Limited", user=member, positions=rows).name
			frappe.set_user(self.office)
			for values in longer:
				person = frappe.get_doc("Cit Person", name)
				person.positions[0].update(values)
				with self.assertRaisesRegex(frappe.PermissionError, "give the position", msg=values):
					person.save()
			frappe.set_user("Administrator")

	def test_the_office_corrects_the_dates_of_the_position(self):
		member = make_login("_test_profile_dates@example.com")
		rows = [position(LEADER, "2024-01-01", add_days(today(), 30))]
		name = make_person("_Test Profile", "Dates", user=member, positions=rows).name

		frappe.set_user(self.office)
		person = frappe.get_doc("Cit Person", name)
		for values in (
			{"start_date": "2023-06-01"},
			{"start_date": None},
			{"end_date": add_days(today(), 7)},
			{"start_date": add_days(today(), 1)},
		):
			person.positions[0].update(values)
			person.save()

	def test_the_office_can_end_the_position(self):
		member = make_login("_test_profile_ended@example.com")
		person = make_person("_Test Profile", "Ended", user=member, positions=[position(LEADER)]).name

		self.end_positions(person, user=self.office)
		self.assertNotIn(PROFILE, frappe.get_roles(member))

	def test_the_office_cannot_invite_a_holder_to_the_portal(self):
		email = "_test_profile_invited@example.com"
		name = make_person(
			"_Test Profile", "Invited", emails=[{"email_address": email}], positions=[position(LEADER)]
		).name

		frappe.set_user(self.office)
		with (
			patch("churchit.cit_people.doctype.cit_person.cit_person.get_email_problem", return_value=None),
			self.assertRaisesRegex(frappe.PermissionError, "link a login"),
		):
			frappe.get_doc("Cit Person", name).invite_to_portal()
		self.assertFalse(frappe.db.exists("User", email))

	def test_a_church_manager_cannot_merge_a_holder_with_a_person_who_has_a_login(self):
		manager = ensure_user("_test_profile_manager@example.com", "Manager", roles=("Church Manager",))
		member = make_login("_test_profile_merged@example.com")
		kept = make_person("_Test Profile", "Merged", user=member).name
		removed = make_person("_Test Profile", "Merged", positions=[position(LEADER)]).name

		frappe.set_user(manager)
		with self.assertRaisesRegex(frappe.PermissionError, "link a login"):
			merge_people(kept, removed)
		frappe.set_user("Administrator")
		self.assertNotIn(PROFILE, frappe.get_roles(member))

	def test_only_a_system_manager_merges_a_position_type_into_one_that_gives_a_profile(self):
		"""The merge moves the holders in SQL, past the checks on the Person."""
		ensure("Cit Position Type", {"position": GREETER})
		manager = ensure_user("_test_profile_manager@example.com", "Manager", roles=("Church Manager",))

		frappe.set_user(manager)
		with self.assertRaisesRegex(frappe.PermissionError, "merge a position"):
			frappe.rename_doc("Cit Position Type", GREETER, LEADER, merge=True)
		frappe.set_user("Administrator")

		self.assertTrue(frappe.db.exists("Cit Position Type", GREETER))

	def test_a_sign_in_leaves_a_holder_for_a_system_manager_to_link(self):
		member = make_login("_test_profile_signed_in@example.com")
		person = make_person(
			"_Test Profile", "Signed In", emails=[{"email_address": member}], positions=[position(LEADER)]
		)

		frappe.set_user(member)
		link_portal_user()
		frappe.set_user("Administrator")

		self.assertFalse(frappe.db.get_value("Cit Person", person.name, "user"))
		self.assertFalse(frappe.db.exists("Cit Person", {"user": member}))


class TestStarterProfiles(RollbackEachTest):
	def test_the_patch_gives_the_starter_positions_their_profile_and_keeps_a_chosen_one(self):
		ensure("Cit Position Type", {"position": "Pastor"})
		ensure("Cit Position Type", {"position": "Elder"})
		set_profiles("Pastor")
		set_profiles("Elder", "Church Staff")

		add_church_discipline.execute()

		self.assertEqual(get_profiles("Pastor"), {STARTER_PROFILES["Pastor"]})
		self.assertEqual(get_profiles("Elder"), {"Church Staff"})


class TestMoveToTheTable(RollbackEachTest):
	"""An existing site keeps the Role Profile that it chose in the old field, whose column is still there."""

	@classmethod
	def setUpClass(cls):
		if not frappe.db.has_column("Cit Position Type", "role_profile"):
			cls.change_old_column("add column `role_profile` varchar(140)")
			cls.addClassCleanup(cls.change_old_column, "drop column `role_profile`")
		super().setUpClass()

	@staticmethod
	def change_old_column(change):
		frappe.db.rollback()
		frappe.db.sql_ddl(f"alter table `tabCit Position Type` {change}")
		frappe.clear_cache(doctype="Cit Position Type")

	def choose_in_old_field(self, position_type, profile):
		PositionType = frappe.qb.DocType("Cit Position Type")
		frappe.qb.update(PositionType).set(PositionType.role_profile, profile).where(
			PositionType.name == position_type
		).run()

	def test_the_patch_moves_the_chosen_profile_and_keeps_one_that_is_there(self):
		for position_type in (USHER, GREETER):
			ensure("Cit Position Type", {"position": position_type})
		set_profiles(USHER)
		self.choose_in_old_field(USHER, CHECK_IN)
		set_profiles(GREETER, "Church Staff")
		self.choose_in_old_field(GREETER, PROFILE)

		for _run in range(2):
			move_position_role_profiles.execute()
			self.assertEqual(get_profiles(USHER), {CHECK_IN})
			self.assertEqual(get_profiles(GREETER), {"Church Staff"})
		self.assertEqual(frappe.db.count("Cit Position Role Profile", {"parent": USHER}), 1)
