# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

import frappe
from frappe.utils import CallbackManager, getdate, today

from churchit.ai.switch import SETTINGS
from churchit.cit_people.doctype.cit_discipline_case.cit_discipline_case import (
	REMOVED_FROM_MEMBERSHIP,
	setup_wizard_complete,
)
from churchit.cit_people.doctype.cit_inactive_reason.cit_inactive_reason import REMOVED
from churchit.cit_people.membership import ACTIVE, CONTACT, INACTIVE, MEMBER
from churchit.patches.v2_0 import add_church_discipline
from churchit.tests.helpers import (
	RollbackEachTest,
	ensure,
	ensure_user,
	force_single_church,
	make_person,
	make_two_churches,
)

CASE = "Cit Discipline Case"
LEADER_ROLE = "Church Discipline"
# Frappe skips Version rows while it runs tests, unless a save asks for them.
SAVE_WITH_HISTORY = {"ignore_permissions": True, "ignore_version": False}


def open_case(person, **values):
	return frappe.new_doc(CASE, person=person, **values).insert(ignore_permissions=True)


def mention(user):
	return f'<p><span class="mention" data-id="{user}" data-value="{user}" data-denotation-char="@">@{user}</span></p>'


class TestDisciplineCaseAccess(RollbackEachTest):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.leader = ensure_user("_test_discipline_leader@example.com", "Leader", roles=(LEADER_ROLE,))
		cls.case = open_case(make_person("_Test Discipline", "Access").name).name

	def test_only_the_church_discipline_role_opens_a_case(self):
		"""Not the church office, the care team or a System Manager: only the leaders given the role."""
		for role in (
			"Church Manager",
			"Church Pastoral Care",
			"Church People Editor",
			"Church Staff",
			"System Manager",
		):
			user = ensure_user(
				f"_test_discipline_{role.lower().replace(' ', '_')}@example.com", role, (role,)
			)
			frappe.set_user(user)
			self.assertFalse(frappe.has_permission(CASE, "read", doc=self.case), role)
			self.assertFalse(frappe.has_permission(CASE, "create"), role)

		frappe.set_user(self.leader)
		self.assertIn(self.case, frappe.get_list(CASE, pluck="name"))
		self.assertTrue(frappe.has_permission(CASE, "create"))
		self.assertFalse(frappe.has_permission(CASE, "share", doc=self.case), "a share hands the case on")

	def test_a_leader_neither_opens_nor_lists_a_case_about_themselves(self):
		"""The notes of the other leaders stay with them when an elder is under discipline."""
		elder = ensure_user("_test_discipline_subject@example.com", "Subject", roles=(LEADER_ROLE,))
		own = open_case(make_person("_Test Discipline", "Subject", user=elder).name).name

		frappe.set_user(elder)
		self.assertFalse(frappe.has_permission(CASE, "read", doc=own))
		cases = frappe.get_list(CASE, pluck="name")
		self.assertNotIn(own, cases)
		self.assertIn(self.case, cases)

	def test_a_comment_mentions_only_users_who_open_the_case(self):
		"""Frappe emails a mention with no permission check."""
		manager = ensure_user("_test_discipline_mentioned@example.com", "Mentioned", ("Church Manager",))
		other_leader = ensure_user("_test_discipline_witness@example.com", "Witness", roles=(LEADER_ROLE,))
		case = frappe.get_doc(CASE, self.case)

		frappe.set_user(self.leader)
		with self.assertRaisesRegex(frappe.PermissionError, "can be mentioned"):
			case.add_comment("Comment", mention(manager))
		case.add_comment("Comment", mention(other_leader))

	def test_a_case_keeps_no_history(self):
		"""Every System Manager reads Version rows, so none keeps a copy of a case."""
		case = frappe.get_doc(CASE, self.case)
		case.summary = "Unrepentant after two private meetings"
		case.save(**SAVE_WITH_HISTORY)

		self.assertFalse(frappe.db.exists("Version", {"ref_doctype": CASE, "docname": case.name}))

	def test_a_deleted_case_leaves_no_copy_in_deleted_documents(self):
		"""Every System Manager reads and restores Deleted Documents."""
		case = open_case(make_person("_Test Discipline", "Deleted").name).name
		pending, frappe.db.before_commit = frappe.db.before_commit, CallbackManager()
		try:
			frappe.delete_doc(CASE, case, ignore_permissions=True)
			frappe.db.before_commit.run()
		finally:
			frappe.db.before_commit = pending

		self.assertFalse(
			frappe.db.exists("Deleted Document", {"deleted_doctype": CASE, "deleted_name": case})
		)

	def test_the_first_user_of_the_setup_wizard_loses_the_role(self):
		"""Frappe gives that user every role. A leader with the role profile keeps it."""
		first_user = ensure_user("_test_discipline_wizard@example.com", "Wizard")
		frappe.get_doc("User", first_user).add_roles(LEADER_ROLE, "System Manager")
		setup_wizard_complete({"email": first_user})
		self.assertNotIn(LEADER_ROLE, frappe.get_roles(first_user))
		self.assertIn("System Manager", frappe.get_roles(first_user))

		leader = frappe.get_doc("User", self.leader)
		leader.append("role_profiles", {"role_profile": LEADER_ROLE})
		leader.save(ignore_permissions=True)
		setup_wizard_complete({"email": self.leader})
		self.assertIn(LEADER_ROLE, frappe.get_roles(self.leader))

		setup_wizard_complete(None)


class TestDisciplinePatch(RollbackEachTest):
	def test_only_an_ai_list_with_rows_gains_the_discipline_doctypes(self):
		"""A church that emptied a list on purpose keeps it empty, and a second run adds nothing."""
		settings = frappe.get_single(SETTINGS)
		settings.private_model_doctypes = []
		settings.blocked_knowledge_doctypes = []
		settings.append("blocked_knowledge_doctypes", {"document_type": "Cit Care Request"})
		settings.save()
		settings.append("blocked_knowledge_doctypes", {"document_type": "_Test Gone DocType"}).db_insert()

		add_church_discipline.execute()
		add_church_discipline.execute()

		settings = frappe.get_single(SETTINGS)
		self.assertEqual(
			[row.document_type for row in settings.blocked_knowledge_doctypes],
			["Cit Care Request", "Cit Discipline Case", "Cit Discipline Step"],
		)
		self.assertEqual(settings.private_model_doctypes, [])
		self.assertTrue(frappe.db.exists("Cit Inactive Reason", REMOVED))


class TestDisciplineCaseSteps(RollbackEachTest):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.person = make_person("_Test Discipline", "Steps").name

	def test_the_case_takes_the_stage_of_its_latest_step(self):
		case = open_case(
			self.person,
			steps=[
				{"step_date": "2026-03-01", "stage": "With Witnesses"},
				{"step_date": "2026-01-10", "stage": "Private Conversation"},
			],
		)
		self.assertEqual(case.stage, "With Witnesses")

		case.append("steps", {"step_date": "2026-03-01", "stage": "Before the Church"})
		case.save(ignore_permissions=True)
		self.assertEqual(case.stage, "Before the Church", "of two steps on one day, the lower row is later")

		case.steps = []
		case.save(ignore_permissions=True)
		self.assertFalse(case.stage)

	def test_an_end_before_the_start_is_refused_only_when_a_date_changes(self):
		case = open_case(self.person, start_date="2026-05-01")
		case.end_date = "2026-04-01"
		with self.assertRaisesRegex(frappe.ValidationError, "cannot be before"):
			case.save(ignore_permissions=True)

		frappe.db.set_value(CASE, case.name, "end_date", "2026-04-01")
		case.reload()
		case.summary = "A stored bad date does not block other changes."
		case.save(ignore_permissions=True)


class TestRemovalFromMembership(RollbackEachTest):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		force_single_church()
		ensure("Cit Inactive Reason", {"reason": REMOVED})
		cls.leader = ensure_user("_test_discipline_remover@example.com", "Remover", roles=(LEADER_ROLE,))

	def remove(self, case_name):
		case = frappe.get_doc(CASE, case_name)
		case.status = REMOVED_FROM_MEMBERSHIP
		case.save()

	def test_removal_makes_the_person_an_inactive_contact(self):
		"""The leader may not change people, and the change still reaches the membership history."""
		person = make_person("_Test Discipline", "Removed", membership=MEMBER).name
		case = open_case(person).name

		frappe.set_user(self.leader)
		self.assertFalse(frappe.has_permission("Cit Person", "write", doc=person))
		self.remove(case)
		frappe.set_user("Administrator")

		self.assertEqual(
			frappe.db.get_value("Cit Person", person, ["membership", "membership_status", "inactive_reason"]),
			(CONTACT, INACTIVE, REMOVED),
		)
		milestone = {"reference_type": "Cit Person", "reference_name": person, "value": INACTIVE}
		self.assertTrue(frappe.db.exists("Milestone", milestone))

	def test_removal_ends_the_positions_that_give_the_role(self):
		"""A removed elder opens no more cases. Positions that give no role profile stay."""
		elder_type = ensure(
			"Cit Position Type",
			{"position": "_Test Discipline Elder"},
			{"position": "_Test Discipline Elder", "role_profile": LEADER_ROLE},
		)
		usher_type = ensure("Cit Position Type", {"position": "_Test Discipline Usher"})
		elder = ensure_user("_test_discipline_removed_elder@example.com", "Removed Elder")
		person = make_person(
			"_Test Discipline",
			"Removed Elder",
			membership=MEMBER,
			user=elder,
			positions=[{"position": elder_type}, {"position": usher_type}],
		).name
		self.assertIn(LEADER_ROLE, frappe.get_roles(elder))

		self.remove(open_case(person).name)

		ends = frappe.get_all(
			"Cit Position", filters={"parent": person}, fields=["position", "end_date"], as_list=True
		)
		self.assertEqual(dict(ends), {elder_type: getdate(today()), usher_type: None})
		self.assertNotIn(LEADER_ROLE, frappe.get_roles(elder))

	def test_only_the_change_to_removed_touches_the_person(self):
		"""A later save of the case leaves alone a person whom the church has received back."""
		person = make_person("_Test Discipline", "Received", membership=MEMBER).name
		case = open_case(person).name
		self.remove(case)
		frappe.db.set_value("Cit Person", person, {"membership_status": ACTIVE, "inactive_reason": None})

		case = frappe.get_doc(CASE, case)
		case.summary = "Restored to membership by a vote of the church."
		case.save()

		self.assertEqual(frappe.db.get_value("Cit Person", person, "membership_status"), ACTIVE)


class TestDisciplineCaseChurches(RollbackEachTest):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		_root, cls.branch_a, cls.branch_b = make_two_churches()
		ensure("Cit Inactive Reason", {"reason": REMOVED})
		cls.leader_a = ensure_user("_test_discipline_a@example.com", "ElderA", roles=(LEADER_ROLE,))
		make_person("_Test Discipline", "ElderA", church=cls.branch_a, user=cls.leader_a)
		cls.person_a = make_person("_Test Discipline", "Mine", church=cls.branch_a).name
		cls.person_b = make_person("_Test Discipline", "Theirs", church=cls.branch_b).name

	def test_only_the_persons_church_opens_a_case(self):
		frappe.set_user(self.leader_a)

		with self.assertRaisesRegex(frappe.PermissionError, "belongs to another church"):
			frappe.new_doc(CASE, person=self.person_b).insert()
		self.assertEqual(frappe.new_doc(CASE, person=self.person_a).insert().church, self.branch_a)

	def test_removal_is_refused_once_the_person_moved_to_another_church(self):
		case = open_case(self.person_a).name
		frappe.db.set_value("Cit Person", self.person_a, "church", self.branch_b)

		frappe.set_user(self.leader_a)
		case = frappe.get_doc(CASE, case)
		case.status = REMOVED_FROM_MEMBERSHIP
		with self.assertRaisesRegex(frappe.PermissionError, "now belongs to another church"):
			case.save()
		frappe.set_user("Administrator")

		self.assertEqual(frappe.db.get_value("Cit Person", self.person_a, "membership_status"), ACTIVE)
