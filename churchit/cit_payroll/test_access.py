# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Turning payroll on gives pay to the people who hold the ticked positions, and to nobody else."""

import frappe
from frappe.desk.doctype.dock.dock import drop_dock_caches, resolve_app_dock
from frappe.permissions import add_user_permission
from frappe.utils import add_days, formatdate, today

from churchit.ai.switch import SETTINGS
from churchit.cit_payroll.access import (
	EDITOR,
	FEATURE,
	PROFILES,
	READER,
	STARTER_POSITIONS,
	TRUSTEE,
	get_access,
	save_access,
)
from churchit.cit_people.position_profiles import DISCIPLINE
from churchit.cit_people.test_position_profiles import get_profiles, make_login, position, set_profiles
from churchit.cit_setup.doctype.cit_features.user_dock import new_user_dock, sync_user_dock
from churchit.patches.v2_0 import add_church_payroll
from churchit.patches.v2_0.add_church_payroll import DOCK_ENTRY, PAYROLL_DOCTYPES, PAYROLL_TABLES
from churchit.tests.helpers import (
	RollbackEachTest,
	ensure,
	ensure_user,
	force_single_church,
	make_person,
	make_two_churches,
)
from churchit.tests.payroll_helpers import WAGES, make_employer, make_run, make_worker, submit_run
from churchit.utils import LONG_DATE_FORMAT

BOOKKEEPER = "_Test Bookkeeper"


def set_payroll(enabled):
	features = frappe.get_single("Cit Features")
	features.set(FEATURE, int(enabled))
	features.save()


def make_holder(key, position_type, **values):
	"""A person with a login who holds *position_type* today, as (person, user)."""
	user = make_login(f"_test_payroll_{key.lower()}@example.com")
	person = make_person("_Test Payroll", key, user=user, positions=[position(position_type)], **values)
	return person, user


def get_payroll_roles(user):
	return set(frappe.get_roles(user)) & set(PROFILES)


def has_dock_entry(user):
	"""True when *user* sees Church Payroll in the dock."""
	drop_dock_caches(user)
	frappe.set_user(user)
	entries = resolve_app_dock("churchit")
	frappe.set_user("Administrator")
	return any(entry["link_to"] == DOCK_ENTRY and not entry["hidden"] for entry in entries)


def get_position_row(position_type):
	return next(row for row in get_access()["positions"] if row["position"] == position_type)


class PayrollAccessTestCase(RollbackEachTest):
	"""A church that never turned payroll on, with the starter positions except Trustee."""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		force_single_church()
		set_payroll(False)
		for name in STARTER_POSITIONS:
			ensure("Cit Position Type", {"position": name})
			set_profiles(name, *(get_profiles(name) - set(PROFILES)))
		set_profiles("Deacon", DISCIPLINE)

	def setUp(self):
		super().setUp()
		self.addCleanup(drop_dock_caches, None)


class TestTurningPayrollOn(PayrollAccessTestCase):
	def test_a_deacon_has_discipline_and_payroll_until_the_position_ends(self):
		person, deacon = make_holder("deacon", "Deacon")
		save_access(["Deacon"])
		self.assertLessEqual({DISCIPLINE, READER}, set(frappe.get_roles(deacon)))

		person.reload()
		person.positions[0].end_date = today()
		person.save()
		self.assertTrue({DISCIPLINE, READER}.isdisjoint(frappe.get_roles(deacon)))

	def test_nothing_changes_while_payroll_is_off_even_when_a_position_names_a_payroll_profile(self):
		set_profiles("Treasurer", EDITOR)
		_person, treasurer = make_holder("off", "Treasurer")
		manager = ensure_user("_test_payroll_off_manager@example.com", "Off", roles=("Church Manager",))

		self.assertEqual(get_payroll_roles(treasurer), set())
		self.assertFalse(has_dock_entry(manager))
		self.assertFalse(has_dock_entry("Administrator"))

	def test_turning_payroll_off_takes_the_roles_and_on_again_gives_them_to_the_same_positions(self):
		_person, treasurer = make_holder("treasurer", "Treasurer")
		_person, pastor = make_holder("pastor", "Pastor")
		_person, elder = make_holder("elder", "Elder")
		save_access(["Treasurer", "Pastor"])
		run = make_run(employer := make_employer(), "2026-01-31")
		worker = make_worker(employer, "_Test Kept Worker", WAGES)
		submit_run(run)

		set_payroll(False)

		self.assertEqual([get_payroll_roles(user) for user in (treasurer, pastor, elder)], [set()] * 3)
		self.assertFalse(has_dock_entry("Administrator"))
		self.assertEqual(frappe.db.get_value("Cit Pay Run", run.name, "docstatus"), 1)
		self.assertTrue(frappe.db.exists("Cit Payroll Worker", worker.name))

		set_payroll(True)

		self.assertEqual(
			[get_payroll_roles(user) for user in (treasurer, pastor, elder)], [{EDITOR}, {READER}, set()]
		)
		self.assertTrue(has_dock_entry(treasurer))

	def test_a_position_that_is_left_out_gives_nothing_and_stays_left_out(self):
		_person, secretary = make_holder("secretary", "Secretary")
		save_access(["Treasurer", "Secretary"])
		self.assertEqual(get_payroll_roles(secretary), {READER})

		save_access(["Treasurer"])

		self.assertEqual(get_payroll_roles(secretary), set())
		self.assertFalse(get_position_row("Secretary")["is_ticked"])

	def test_a_church_that_leaves_every_position_out_finds_none_ticked_later(self):
		self.assertTrue(all(row["is_ticked"] for row in get_access()["positions"]))

		save_access([])

		self.assertFalse(any(row["is_ticked"] for row in get_access()["positions"]))

	def test_the_trustee_position_is_made_only_when_it_is_ticked(self):
		frappe.delete_doc("Cit Position Type", TRUSTEE, force=True)

		save_access(["Treasurer"])
		self.assertFalse(frappe.db.exists("Cit Position Type", TRUSTEE))

		save_access(["Treasurer", TRUSTEE])
		self.assertEqual(get_profiles(TRUSTEE), {READER})

	def test_a_position_of_the_church_that_gives_a_payroll_profile_is_offered_too(self):
		ensure("Cit Position Type", {"position": BOOKKEEPER})
		set_profiles(BOOKKEEPER, EDITOR)

		row = get_position_row(BOOKKEEPER)
		self.assertTrue(row["is_ticked"] and row["is_editor"])


class TestWhoTheWindowNames(PayrollAccessTestCase):
	def test_it_tells_who_has_no_login_and_who_uses_only_the_member_portal(self):
		"""A deacon already opens Discipline Cases, so the member portal is not all they use."""
		make_person("_Test Payroll", "Unlinked", positions=[position("Secretary")])
		_person, member = make_holder("Member", "Secretary")
		_person, deacon = make_holder("Discipline", "Deacon")

		secretaries = {row["person_name"]: row for row in get_position_row("Secretary")["holders"]}
		self.assertIsNone(secretaries["_Test Payroll Unlinked"]["user"])
		self.assertEqual(secretaries["_Test Payroll Member"]["user"], member)
		self.assertTrue(secretaries["_Test Payroll Member"]["is_member_only"])
		deacons = {row["user"]: row for row in get_position_row("Deacon")["holders"]}
		self.assertFalse(deacons[deacon]["is_member_only"])

	def test_it_names_somebody_with_a_login_whose_time_as_treasurer_starts_later(self):
		"""A Church Manager may record this while payroll is off, and the role comes on that day."""
		start = add_days(today(), 1)
		user = make_login("_test_payroll_later@example.com")
		for key, login in (("Later", user), ("Later Unlinked", None)):
			make_person("_Test Payroll", key, user=login, positions=[position("Treasurer", start)])

		holders = {row["person_name"]: row for row in get_position_row("Treasurer")["holders"]}
		self.assertEqual(holders["_Test Payroll Later"]["starts_on"], formatdate(start, LONG_DATE_FORMAT))
		self.assertNotIn("_Test Payroll Later Unlinked", holders)

	def test_it_names_the_church_of_each_holder_on_a_site_with_several(self):
		_root, branch_a, branch_b = make_two_churches()
		make_holder("InA", "Treasurer", church=branch_a)
		make_holder("InB", "Treasurer", church=branch_b)

		churches = {row["person_name"]: row["church"] for row in get_position_row("Treasurer")["holders"]}
		self.assertEqual(churches["_Test Payroll InA"], "_Test Scope A")
		self.assertEqual(churches["_Test Payroll InB"], "_Test Scope B")

	def test_a_role_given_by_hand_is_listed_and_survives_turning_payroll_off(self):
		by_hand = ensure_user("_test_payroll_by_hand@example.com", "_Test By Hand", roles=(EDITOR,))
		_person, treasurer = make_holder("by_position", "Treasurer")
		save_access(["Treasurer"])

		listed = {row["user"]: row for row in get_access()["by_hand"]}
		self.assertEqual(
			(listed[by_hand]["full_name"], listed[by_hand]["is_editor"]), ("_Test By Hand", True)
		)
		self.assertNotIn(treasurer, listed)

		set_payroll(False)
		self.assertEqual(get_payroll_roles(by_hand), {EDITOR})

	def test_an_elder_who_can_change_pay_by_hand_is_listed_as_such(self):
		_person, elder = make_holder("elder_by_hand", "Elder")
		save_access(["Elder"])
		self.assertNotIn(elder, [row["user"] for row in get_access()["by_hand"]])

		frappe.get_doc("User", elder).add_roles(EDITOR)

		listed = {row["user"]: row["is_editor"] for row in get_access()["by_hand"]}
		self.assertTrue(listed[elder])


class TestWhoTurnsPayrollOn(PayrollAccessTestCase):
	def assert_refused(self, user):
		frappe.set_user(user)
		for change in (get_access, lambda: save_access(["Treasurer"]), lambda: set_payroll(True)):
			with self.assertRaises(frappe.PermissionError):
				change()
		frappe.set_user("Administrator")

	def test_only_a_system_manager_opens_the_window_or_saves_the_box(self):
		self.assert_refused(
			ensure_user("_test_payroll_manager@example.com", "Manager", roles=("Church Manager",))
		)

		frappe.set_user(ensure_user("_test_payroll_system@example.com", "System", roles=("System Manager",)))
		save_access(["Treasurer"])
		self.assertTrue(get_position_row("Treasurer")["is_ticked"])
		set_payroll(False)

	def test_a_system_manager_of_one_branch_is_refused(self):
		"""The switch gives pay to the leaders of every church."""
		_root, branch, _other = make_two_churches()
		user = ensure_user("_test_payroll_branch@example.com", "Branch", roles=("System Manager",))
		frappe.db.delete("User Permission", {"user": user})
		add_user_permission("Cit Church", branch, user, ignore_permissions=True)

		self.assert_refused(user)

	def test_a_church_manager_gives_a_payroll_position_or_a_login_only_while_payroll_is_off(self):
		manager = ensure_user("_test_payroll_giver@example.com", "Giver", roles=("Church Manager",))
		save_access(["Treasurer"])

		for is_on in (True, False):
			set_payroll(is_on)
			login = make_login(f"_test_payroll_giver_{int(is_on)}@example.com")
			with_login = make_person("_Test Payroll", "Login", user=login).name
			holder = make_person("_Test Payroll", "Holder", positions=[position("Treasurer")]).name
			free_login = make_login(f"_test_payroll_free_{int(is_on)}@example.com")

			frappe.set_user(manager)
			for name, change in (
				(with_login, {"positions": [position("Treasurer")]}),
				(holder, {"user": free_login}),
			):
				person = frappe.get_doc("Cit Person", name)
				person.update(change)
				with self.subTest(is_on=is_on, person=person.last_name):
					if is_on:
						with self.assertRaises(frappe.PermissionError):
							person.save()
					else:
						person.save()
						self.assertEqual(get_payroll_roles(person.user), set())
			frappe.set_user("Administrator")


class TestPayrollPatch(PayrollAccessTestCase):
	"""An existing site gets ready for payroll, which stays off."""

	def get_ai_list(self, table):
		return [row.document_type for row in frappe.get_single(SETTINGS).get(table)]

	def test_only_an_ai_list_with_rows_gains_the_payroll_doctypes(self):
		"""A church that emptied a list on purpose keeps it empty, and a second run adds nothing."""
		settings = frappe.get_single(SETTINGS)
		settings.private_model_doctypes = []
		settings.blocked_knowledge_doctypes = []
		settings.append("blocked_knowledge_doctypes", {"document_type": "Cit Care Request"})
		settings.save()

		for _run in range(2):
			add_church_payroll.execute()
			self.assertEqual(self.get_ai_list("private_model_doctypes"), [])
			self.assertEqual(
				self.get_ai_list("blocked_knowledge_doctypes"),
				["Cit Care Request", *PAYROLL_DOCTYPES, *PAYROLL_TABLES],
			)

	def test_a_dock_saved_before_the_upgrade_shows_payroll_to_those_who_get_the_role(self):
		_person, treasurer = make_holder("saved_dock", "Treasurer")
		staff = ensure_user("_test_payroll_staff@example.com", "Staff", roles=("Church Staff",))
		for user in (treasurer, staff):
			frappe.db.delete("Dock", {"app": "churchit", "user": user})
			dock = new_user_dock(user)
			dock.items = [row for row in dock.items if row.link_to != DOCK_ENTRY]
			dock.insert(ignore_permissions=True)
		before = self.get_dock_entries(staff)

		add_church_payroll.execute()
		upgraded = self.get_dock_entries(staff)
		add_church_payroll.execute()

		self.assertEqual(self.get_dock_entries(staff), upgraded)
		self.assertEqual([entry for entry in upgraded if entry != DOCK_ENTRY], before)
		for user in (treasurer, staff):
			sync_user_dock(user)  # each migrate does this
			self.assertFalse(has_dock_entry(user))

		save_access(["Treasurer"])
		self.assertTrue(has_dock_entry(treasurer))
		self.assertFalse(has_dock_entry(staff))

	def get_dock_entries(self, user):
		dock = frappe.get_doc("Dock", {"app": "churchit", "standard": 0, "user": user})
		return [row.link_to for row in dock.items]
