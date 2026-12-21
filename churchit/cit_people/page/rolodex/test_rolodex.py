# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

import frappe
from frappe.handler import execute_cmd
from frappe.tests.utils import FrappeTestCase

from churchit.cit_people.page.rolodex.rolodex import get_directory, get_settings, save_settings
from churchit.tests.helpers import (
	ensure,
	ensure_root_church,
	ensure_user,
	force_single_church,
	make_address,
	make_person,
	make_two_churches,
	set_private_people,
)


def card_for(directory, name):
	return next(person for person in directory["people"] if person.name == name)


class TestRolodexCards(FrappeTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		ensure("Cit Life Event Type", {"type": "Birth"})
		cls.elder = ensure("Cit Position Type", {"position": "_Test Rolodex Elder"})
		usher = ensure("Cit Position Type", {"position": "_Test Rolodex Usher"})
		cls.family = frappe.get_doc({"doctype": "Cit Family", "family_name": "_Test Rolodex - Household"})
		cls.family.append("phones", {"phone_number": "(202) 555-0190"})
		cls.family.insert(ignore_permissions=True)
		address = make_address(
			"_Test Rolodex Home", address_line1="12 Elm St", state="IL", pincode="62701"
		).name
		person = frappe.get_doc(
			{
				"doctype": "Cit Person",
				"first_name": "_Test Rolodex",
				"last_name": "Card",
				"family": cls.family.name,
			}
		)
		person.append("emails", {"email_address": "_test_rolodex_card@example.com"})
		person.append("phones", {"phone_number": "(202) 555-0191"})
		person.append("addresses", {"address": address})
		person.append("life_events", {"event_type": "Birth", "date": "1980-03-14"})
		person.append("positions", {"position": cls.elder, "start_date": "2020-01-01"})
		person.append("positions", {"position": usher, "start_date": "2019-01-01", "end_date": "2020-01-01"})
		cls.person = person.insert(ignore_permissions=True)
		cls.group = frappe.get_doc(
			{
				"doctype": "Cit Group",
				"group_name": "_Test Rolodex Choir",
				"members": [{"person": cls.person.name}],
			}
		).insert(ignore_permissions=True)

	def test_a_card_carries_contact_details_and_what_its_back_shows(self):
		card = card_for(get_directory(), self.person.name)

		self.assertEqual((card.phone, card.email), ("(202) 555-0191", "_test_rolodex_card@example.com"))
		self.assertEqual(card.address, "12 Elm St, Springfield, Illinois 62701")
		self.assertIn("openstreetmap.org", card.map_url)
		self.assertEqual(str(card.birth_date), "1980-03-14")
		self.assertEqual(card.groups, [self.group.name])

	def test_a_birthday_with_no_year_gives_the_card_a_month_and_day_but_no_age(self):
		yearless = make_person(
			"_Test Rolodex",
			"Yearless",
			life_events=[{"event_type": "Birth", "date": "1900-07-04", "year_unknown": 1}],
		)

		card = card_for(get_directory(), yearless.name)

		self.assertEqual((card.birth_month, card.birth_day, card.birth_date, card.age), (7, 4, None, 0))

	def test_people_who_have_died_get_no_card(self):
		ensure("Cit Life Event Type", {"type": "Death"})
		departed = make_person(
			"_Test Rolodex", "Departed", life_events=[{"event_type": "Death", "date": "2024-01-01"}]
		)

		names = [person.name for person in get_directory()["people"]]

		self.assertIn(self.person.name, names)
		self.assertNotIn(departed.name, names)

	def test_only_positions_held_today_are_listed(self):
		self.assertEqual(card_for(get_directory(), self.person.name).positions, [self.elder])

	def test_a_household_carries_its_own_contact_details(self):
		family = next(family for family in get_directory()["families"] if family.name == self.family.name)
		self.assertEqual(family.phone, "(202) 555-0190")

	def test_a_person_with_no_address_of_their_own_shows_their_households(self):
		home = make_address("_Test Rolodex Shared", address_line1="7 Pine St", state="IL", pincode="62701")
		own = make_address("_Test Rolodex Own", address_line1="3 Dorm Hall", state="IL", pincode="62702")
		family = frappe.get_doc(
			{
				"doctype": "Cit Family",
				"family_name": "_Test Rolodex - Shared Home",
				"addresses": [{"address": home.name}],
			}
		).insert(ignore_permissions=True)
		member = make_person("_Test Rolodex", "Member", family=family.name)
		student = make_person(
			"_Test Rolodex", "Student", family=family.name, addresses=[{"address": own.name}]
		)

		directory = get_directory()

		self.assertEqual(card_for(directory, member.name).address, "7 Pine St, Springfield, Illinois 62701")
		self.assertIn("openstreetmap.org", card_for(directory, member.name).map_url)
		self.assertEqual(
			card_for(directory, student.name).address, "3 Dorm Hall, Springfield, Illinois 62702"
		)

	def test_filter_choices_list_groups_and_positions(self):
		choices = get_directory()["choices"]
		self.assertIn([self.group.name, "_Test Rolodex Choir"], choices["group"])
		self.assertIn(self.elder, choices["position"])


class TestRolodexSettings(FrappeTestCase):
	def test_saved_cards_survive_a_cache_clear(self):
		"""Frappe's own user settings wait in the cache for an hourly sync, and a clear loses them."""
		save_settings(frappe.as_json(["_Test Saved Person"]), "households", "false")
		frappe.clear_cache()

		self.assertEqual(
			get_directory()["settings"],
			{"saved": ["_Test Saved Person"], "view": "households", "filters_open": False},
		)

	def test_a_get_request_saves_nothing(self):
		"""Frappe checks the CSRF token only on POST, and the session cookie rides on a GET another site starts."""
		before = get_settings()
		frappe.local.request = frappe._dict(method="GET")
		frappe.local.form_dict = frappe._dict(
			saved=frappe.as_json(["_Test Get Person"]), view="households", filters_open="false"
		)
		try:
			with self.assertRaises(frappe.PermissionError):
				execute_cmd("churchit.cit_people.page.rolodex.rolodex.save_settings")
		finally:
			del frappe.local.request
			frappe.local.form_dict = frappe._dict()

		self.assertEqual(get_settings(), before)


class TestRolodexSingleChurch(FrappeTestCase):
	def setUp(self):
		ensure_root_church()
		force_single_church()

	def test_a_single_church_site_offers_no_church_filter(self):
		self.assertEqual(get_directory()["choices"]["church"], [])


class TestRolodexBranches(FrappeTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.root, cls.branch_a, cls.branch_b = make_two_churches()
		cls.manager_a = ensure_user("_test_rolodex_a@example.com", "RolodexA", roles=("Church Manager",))
		make_person("RolodexA", "Manager", church=cls.branch_a, user=cls.manager_a)
		cls.person_b = make_person("_Test Rolodex", "Branch", church=cls.branch_b).name
		cls.group_b = (
			frappe.get_doc(
				{
					"doctype": "Cit Group",
					"group_name": "_Test Rolodex Branch Group",
					"church": cls.branch_b,
					"members": [{"person": cls.person_b}],
				}
			)
			.insert(ignore_permissions=True)
			.name
		)
		cls.addClassCleanup(frappe.clear_cache)

	def tearDown(self):
		frappe.set_user("Administrator")

	def directory_for_manager_a(self):
		frappe.set_user(self.manager_a)
		return get_directory()

	def test_another_churchs_group_stays_out_of_view(self):
		"""The directory is shared, but a branch's groups are its own."""
		set_private_people(False)
		directory = self.directory_for_manager_a()

		self.assertEqual(card_for(directory, self.person_b).groups, [])
		self.assertNotIn(self.group_b, [name for name, _title in directory["choices"]["group"]])

	def test_a_shared_directory_offers_every_churchs_filter_and_starts_on_the_readers_own(self):
		set_private_people(False)
		directory = self.directory_for_manager_a()

		churches = [name for name, _title in directory["choices"]["church"]]
		self.assertTrue({self.branch_a, self.branch_b} <= set(churches), churches)
		self.assertEqual(directory["own_churches"], [self.branch_a])

	def test_a_private_directory_leaves_out_another_churchs_people(self):
		set_private_people(True)
		self.addCleanup(set_private_people, False)

		directory = self.directory_for_manager_a()
		self.assertNotIn(self.person_b, [person.name for person in directory["people"]])
		self.assertEqual(directory["choices"]["church"], [[self.branch_a, "_Test Scope A"]])
		self.assertEqual(directory["own_churches"], [])
