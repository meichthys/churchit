# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

import json
from unittest.mock import patch

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_field
from frappe.utils import add_days, add_years, getdate, today
from frappe.website.doctype.personal_data_download_request.personal_data_download_request import (
	get_user_data,
)

from churchit.cit_communications.doctype.cit_communication_purpose.cit_communication_purpose import (
	create_communication_purposes,
)
from churchit.cit_communications.sending import Delivery, Recipient, get_people_sent
from churchit.cit_foundations.church_access import set_user_church
from churchit.cit_people.doctype.cit_follow_up_card.test_cit_follow_up_card import make_workflow
from churchit.cit_people.followup import CARD, CARD_CLOSED, CLOSED, add_card
from churchit.cit_people.privacy import ANONYMIZED, anonymize_person, remove_due_personal_data
from churchit.cit_people.smart_lists import get_people
from churchit.cit_people.test_followup_actions import queued_events
from churchit.cit_people.test_merge import email, life_event, make_family, phone
from churchit.tests.helpers import (
	RollbackEachTest,
	ensure,
	ensure_user,
	make_address,
	make_person,
	make_primary_contact,
	make_smart_list,
	make_two_churches,
)

# Customize Form names a new field after its label, with this prefix.
CHURCH_FIELD = "custom_test_shirt_size"


class TestAnonymizePerson(RollbackEachTest):
	def make_member(self, **values):
		return make_person(
			"_Test Hidden",
			"Member",
			nickname="Hid",
			medical_notes="Peanuts",
			emergency_contact_name="_Test Hidden Contact",
			emergency_contact_phone="+1 555 010 0098",
			photo="https://example.com/_test_hidden.jpg",
			emails=[email("_test.hidden@example.com")],
			phones=[phone("555-010-0099")],
			addresses=[
				{
					"address": make_address("_Test Hidden Home").name,
					"address_type": ensure("Cit Address Type", {"type": "Home"}),
				}
			],
			life_events=[
				life_event("Birth", "1980-02-03"),
				{**life_event("Baptism", "2001-04-01"), "location": "River", "notes": "With family"},
				life_event("Wedding", "2005-06-07"),
			],
			**values,
		)

	def test_the_record_stays_without_the_persons_details(self):
		person = self.make_member(user=ensure_user("_test_hidden@example.com", "Hidden"))
		address = person.addresses[0].address

		anonymize_person(person.name)

		person.reload()
		self.assertEqual(
			(person.first_name, person.full_name, person.last_name),
			(ANONYMIZED, f"{ANONYMIZED} Member", "Member"),
		)
		for fieldname in (
			"nickname",
			"medical_notes",
			"emergency_contact_name",
			"emergency_contact_phone",
			"photo",
			"user",
			"birth_date",
		):
			self.assertFalse(person.get(fieldname), fieldname)
		self.assertEqual((person.emails, person.phones, person.addresses), ([], [], []))
		self.assertEqual(
			[(row.event_type, str(row.date), row.location, row.notes) for row in person.life_events],
			[("Baptism", "2001-04-01", None, None)],
		)
		self.assertTrue(person.hide_from_directory)
		self.assertFalse(frappe.db.exists("Address", address))
		self.assertFalse(frappe.db.exists("Version", {"ref_doctype": "Cit Person", "docname": person.name}))

	def test_records_that_name_the_person_keep_the_link_and_lose_the_copies(self):
		person = self.make_member()
		check = frappe.get_doc(
			{
				"doctype": "Cit Background Check",
				"person": person.name,
				"check_type": ensure("Cit Background Check Type", {"type": "_Test Check"}),
				"status": "Requested",
				"requested_on": "2026-01-01",
			}
		).insert(ignore_permissions=True)
		care = frappe.get_doc(
			{
				"doctype": "Cit Care Request",
				"person": person.name,
				"category": ensure("Cit Care Request Type", {"type": "_Test Care"}),
				"description": "_Test Hidden Member asked for a visit; write to _TEST.hidden@example.com.",
			}
		).insert(ignore_permissions=True)

		anonymize_person(person.name)

		self.assertEqual(
			frappe.db.get_value("Cit Background Check", check.name, ["person", "person_name"]),
			(person.name, ANONYMIZED),
		)
		self.assertEqual(
			frappe.db.get_value("Cit Care Request", care.name, "description"),
			"Anonymized asked for a visit; write to .",
		)

	def test_the_login_is_disabled_so_signing_in_adds_no_one(self):
		user = ensure_user("_test_hidden@example.com", "Hidden")
		person = self.make_member(user=user)
		frappe.set_user(ensure_user("_test_privacy_manager@example.com", "Manager", ["Church Manager"]))

		anonymize_person(person.name)

		self.assertEqual(frappe.db.get_value("User", user, "enabled"), 0)

	def test_messages_to_the_person_lose_their_address_number_and_text_and_still_count(self):
		person = self.make_member()
		create_communication_purposes()
		email = frappe.get_doc(
			{"doctype": "Cit Email", "subject": "_Test Privacy", "message": "Dear {{ first_name }}"}
		).insert()
		text = frappe.get_doc(
			{"doctype": "Cit Email", "channel": "Text Message", "text_message": "Hi {{ first_name }}"}
		).insert()
		Delivery(email).record(
			Recipient(person.name, "_test.hidden@example.com"),
			frappe._dict(subject="_Test Privacy", message="Dear _Test Hidden"),
		)
		Delivery(text).record(Recipient(person.name, "555-010-0099"), frappe._dict(text="Hi _Test Hidden"))

		anonymize_person(person.name)

		self.assertEqual(
			frappe.get_all(
				"Communication",
				filters={"reference_doctype": "Cit Person", "reference_name": person.name},
				fields=["recipients", "phone_no", "content"],
			),
			[{"recipients": None, "phone_no": None, "content": ""}] * 2,
		)
		self.assertEqual(
			(get_people_sent(email.name), get_people_sent(text.name)), ({person.name}, {person.name})
		)

	def test_no_copy_of_a_comment_or_message_is_left_for_the_list_view(self):
		person = self.make_member()
		person.add_comment("Comment", "_Test Hidden asked us to pray about the peanuts.")
		frappe.get_doc(
			{
				"doctype": "Communication",
				"subject": "_Test Privacy",
				"content": "Dear _Test Hidden, how are the peanuts?",
				"reference_doctype": "Cit Person",
				"reference_name": person.name,
			}
		).insert(ignore_permissions=True)
		# Frappe keeps only each comment's name in _comments now, for the list view's comment count.
		self.assertEqual(len(json.loads(frappe.db.get_value("Cit Person", person.name, "_comments"))), 2)

		anonymize_person(person.name)

		self.assertEqual(json.loads(frappe.db.get_value("Cit Person", person.name, "_comments")), [])

	def test_attachments_of_the_person_and_of_records_about_them_are_deleted(self):
		person = self.make_member()
		other = make_person("_Test Cared For", "Member")
		check = frappe.get_doc(
			{
				"doctype": "Cit Background Check",
				"person": person.name,
				"check_type": ensure("Cit Background Check Type", {"type": "_Test Check"}),
				"status": "Requested",
				"requested_on": "2026-01-01",
			}
		).insert(ignore_permissions=True)
		# The person is only the caregiver here; the request and its files are about someone else.
		care = frappe.get_doc(
			{
				"doctype": "Cit Care Request",
				"person": other.name,
				"caregiver": person.name,
				"category": ensure("Cit Care Request Type", {"type": "_Test Care"}),
				"description": "Meals for a week.",
			}
		).insert(ignore_permissions=True)
		files = {
			"person": attach("Cit Person", person.name, "letter"),
			"report": attach("Cit Background Check", check.name, "report", field="report"),
			"care": attach("Cit Care Request", care.name, "meal_plan"),
		}

		anonymize_person(person.name)

		self.assertEqual(
			{key: bool(frappe.db.exists("File", file)) for key, file in files.items()},
			{"person": False, "report": False, "care": True},
		)

	def test_the_person_leaves_their_family_and_spouse(self):
		person = self.make_member()
		wife = make_person(
			"_Test Wife", "Member", spouse=person.name, marital_status="Married", anniversary="2005-06-01"
		)
		family = frappe.get_doc("Cit Family", wife.family)
		make_primary_contact(person.reload())

		anonymize_person(person.name)

		self.assertEqual(
			frappe.db.get_value("Cit Person", wife.name, ["spouse", "marital_status"], as_dict=True),
			{"spouse": None, "marital_status": "Married"},
		)
		# The wife's Wedding row no longer names the person, and her anniversary stays after her next save.
		wife = frappe.get_doc("Cit Person", wife.name)
		wife.save()
		self.assertEqual([(row.event_type, row.spouse) for row in wife.life_events], [("Wedding", None)])
		self.assertEqual(str(wife.anniversary), "2005-06-01")
		family.reload()
		self.assertEqual(
			([row.member for row in family.members], family.primary_contact), ([wife.name], None)
		)
		self.assertFalse(frappe.db.get_value("Cit Person", person.name, "family"))

	def test_a_family_left_empty_is_anonymized(self):
		person = self.make_member()
		family = make_family("_Test Hidden Household", person, emails=[email("_test.household@example.com")])

		anonymize_person(person.name)

		family.reload()
		self.assertEqual((family.family_name, family.emails, family.members), (ANONYMIZED, [], []))

	def test_a_family_that_keeps_members_loses_the_persons_first_name(self):
		person = self.make_member()
		family = make_family("Member - _Test Hidden", person, make_person("_Test Wife", "Member"))

		anonymize_person(person.name)

		self.assertEqual(frappe.db.get_value("Cit Family", family.name, "family_name"), "Member")

	def test_only_a_manager_may_anonymize(self):
		person = self.make_member()
		frappe.set_user(ensure_user("_test_privacy_editor@example.com", "Editor", ["Church People Editor"]))

		self.assertRaises(frappe.PermissionError, anonymize_person, person.name)

	def test_a_manager_may_not_anonymize_another_churchs_person(self):
		_root, branch_a, branch_b = make_two_churches()
		person = self.make_member(church=branch_b)
		manager = ensure_user("_test_privacy_manager@example.com", "Manager", ["Church Manager"])
		set_user_church(manager, branch_a)
		frappe.set_user(manager)

		self.assertRaises(frappe.PermissionError, anonymize_person, person.name)

	def test_skills_and_how_they_heard_are_cleared(self):
		person = self.make_member(
			how_heard="_Test A friend",
			skills=[{"skill": ensure("Cit Skill", {"skill_name": "_Test Teaching"})}],
		)

		anonymize_person(person.name)

		person.reload()
		self.assertEqual((person.how_heard, person.skills), (None, []))

	def test_the_pickup_restrictions_on_the_person_as_a_child_are_deleted(self):
		person = self.make_member()
		restriction = frappe.get_doc(
			{
				"doctype": "Cit Pickup Restriction",
				"child": person.name,
				"restricted_name": "_Test Someone",
				"description": "_Test Call the office",
			}
		).insert(ignore_permissions=True)

		anonymize_person(person.name)

		self.assertFalse(frappe.db.exists("Cit Pickup Restriction", restriction.name))

	def test_the_errors_of_follow_up_actions_for_the_person_are_cleared(self):
		person = self.make_member()
		card = add_card(person.name, make_workflow("_Test Hidden Follow-up", [("Welcome", None, 1)]).name)
		run = frappe.get_doc(
			{
				"doctype": "Cit Follow-up Action Run",
				"key": f"{card}:_test",
				"card": card,
				"status": "Failed",
				"error": "_Test 555-010-0099 refused the text",
			}
		).insert(ignore_permissions=True)

		anonymize_person(person.name)

		self.assertIsNone(frappe.db.get_value("Cit Follow-up Action Run", run.name, "error"))

	def test_open_follow_up_cards_close_without_their_actions_or_triggers(self):
		person = self.make_member()
		tag = ensure("Tag", {"name": "_Test Hidden Tag"})
		closed = {"run_on": CARD_CLOSED, "action": "Add Tag", "tag": tag}
		workflow = make_workflow("_Test Hidden Cards", [("Welcome", None, 1)], actions=[closed]).name
		make_workflow(
			"_Test Hidden Next",
			[("Welcome", None, 1)],
			triggers=[{"trigger": CARD_CLOSED, "value": workflow}],
		)
		card = add_card(person.name, workflow)

		self.assertEqual(queued_events(lambda: anonymize_person(person.name)), [])
		self.assertEqual(frappe.db.get_value(CARD, card, "status"), CLOSED)


class TestChurchFields(RollbackEachTest):
	"""A field a System Manager adds with Customize Form under the Church Fields tab."""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		# Adding a column commits, so the fields are made before any test data and dropped at the end.
		cls.addClassCleanup(remove_church_fields)
		for doctype in ("Cit Person", "Cit Family"):
			create_custom_field(
				doctype,
				{
					"fieldname": CHURCH_FIELD,
					"label": "_Test Shirt Size",
					"insert_after": "church_fields_tab",
					"reqd": doctype == "Cit Person",
				},
				is_system_generated=False,
			)

	def test_the_field_shows_in_the_church_fields_tab(self):
		fields = [field.fieldname for field in frappe.get_meta("Cit Person").fields]
		self.assertEqual(fields.index(CHURCH_FIELD), fields.index("church_fields_tab") + 1)

	def test_a_smart_list_filters_on_the_field(self):
		smart_list = make_smart_list("_Test Smart Shirts", [["Cit Person", CHURCH_FIELD, "=", "_Test Large"]])
		large = make_person("_Test Shirt", "Large", **{CHURCH_FIELD: "_Test Large"})
		make_person("_Test Shirt", "Small", **{CHURCH_FIELD: "_Test Small"})

		self.assertEqual(get_people(smart_list.name, None), [large.name])

	def test_anonymizing_clears_the_field_on_the_person_and_their_empty_family(self):
		person = make_person("_Test Shirt", "Hidden", **{CHURCH_FIELD: "_Test Large"})
		family = make_family("_Test Shirt Household", person, **{CHURCH_FIELD: "_Test Blue"})

		anonymize_person(person.name)

		self.assertIsNone(frappe.db.get_value("Cit Person", person.name, CHURCH_FIELD))
		self.assertIsNone(frappe.db.get_value("Cit Family", family.name, CHURCH_FIELD))

	def test_anonymizing_keeps_a_workflow_state_in_a_church_field(self):
		"""A blank state sends the person back to the first state, a transition the workflow does not allow."""
		states = [
			ensure("Workflow State", {"workflow_state_name": name}) for name in ("_Test New", "_Test Seen")
		]
		frappe.get_doc(
			{
				"doctype": "Workflow",
				"workflow_name": "_Test Person Review",
				"document_type": "Cit Person",
				"workflow_state_field": CHURCH_FIELD,
				"is_active": 1,
				"states": [{"state": state, "allow_edit": "System Manager"} for state in states],
				"transitions": [
					{
						"state": states[0],
						"action": ensure("Workflow Action Master", {"workflow_action_name": "_Test See"}),
						"next_state": states[1],
						"allowed": "System Manager",
					}
				],
			}
		).insert(ignore_permissions=True)
		person = make_person("_Test Shirt", "Reviewed", **{CHURCH_FIELD: states[0]})
		frappe.db.set_value("Cit Person", person.name, CHURCH_FIELD, states[1])

		anonymize_person(person.name)

		self.assertEqual(frappe.db.get_value("Cit Person", person.name, CHURCH_FIELD), states[1])
		self.assertEqual(frappe.db.get_value("Cit Person", person.name, "first_name"), ANONYMIZED)


def remove_church_fields():
	for doctype in ("Cit Person", "Cit Family"):
		frappe.delete_doc("Custom Field", f"{doctype}-{CHURCH_FIELD}", ignore_permissions=True)
		frappe.db.sql_ddl(f"alter table `tab{doctype}` drop column if exists `{CHURCH_FIELD}`")
		frappe.clear_cache(doctype=doctype)


class TestPersonalDataRequests(RollbackEachTest):
	def setUp(self):
		super().setUp()
		# Frappe redacts the login's full name wherever it appears, as a portal invitation names the login.
		self.user = ensure_user("_test_gdpr@example.com", "_Test Gdpr Member")
		self.person = make_person("_Test Gdpr", "Member", user=self.user, emails=[email(self.user)])

	@patch("frappe.sendmail")
	def delete_account(self, _sendmail):
		request = frappe.get_doc({"doctype": "Personal Data Deletion Request", "email": self.user})
		request.insert(ignore_permissions=True)
		request.status = "Pending Approval"
		request.save(ignore_permissions=True)
		request.trigger_data_deletion()

	def make_spouse_and_family_sharing_the_address(self):
		"""A spouse holding the member's address as Shared From, and a family holding it too."""
		spouse = make_person(
			"_Test Gdpr Spouse",
			"Member",
			emails=[email(self.user, shared_from_type="Cit Person", shared_from=self.person.name)],
		)
		return spouse, make_family("_Test Gdpr Household", spouse, emails=[email(self.user)])

	def test_a_data_download_holds_the_person_and_no_one_elses_rows(self):
		spouse, family = self.make_spouse_and_family_sharing_the_address()

		data = json.loads(get_user_data(self.user))

		self.assertEqual([row["name"] for row in data["Cit Person"]], [self.person.name])
		self.assertEqual(
			{row["parent"] for row in data.get("Cit Email Address", [])} & {spouse.name, family.name}, set()
		)

	def test_a_deletion_request_anonymizes_the_person(self):
		self.delete_account()

		self.person.reload()
		self.assertEqual(
			(self.person.first_name, self.person.user, self.person.emails), (ANONYMIZED, None, [])
		)

	def test_a_deletion_request_takes_the_role_that_a_position_gave(self):
		"""Taking it saves the login, which holds what Frappe wrote into it."""
		ensure("Cit Position Type", {"position": "_Test Gdpr Elder"})
		position_type = frappe.get_doc("Cit Position Type", "_Test Gdpr Elder")
		position_type.append("role_profiles", {"role_profile": "Church Discipline"})
		position_type.save(ignore_permissions=True)
		self.person.append("positions", {"position": position_type.name, "start_date": "2024-01-01"})
		self.person.save(ignore_permissions=True)
		self.assertIn("Church Discipline", frappe.get_roles(self.user))

		self.delete_account()

		self.person.reload()
		self.assertEqual((self.person.first_name, self.person.user), (ANONYMIZED, None))
		login = frappe.db.get_value("Personal Data Deletion Request", {"email": self.user})
		self.assertNotIn("Church Discipline", frappe.get_roles(login))

	def test_a_deletion_request_leaves_other_peoples_rows_of_the_address(self):
		spouse, family = self.make_spouse_and_family_sharing_the_address()

		self.delete_account()

		for doctype, name in (("Cit Person", spouse.name), ("Cit Family", family.name)):
			self.assertEqual(
				[row.email_address for row in frappe.get_doc(doctype, name).emails], [self.user], doctype
			)

	def test_a_deletion_request_clears_the_address_from_giving_records(self):
		fund = ensure("Cit Fund", {"fund": "_Test Privacy Fund"})
		collection = frappe.get_doc(
			{
				"doctype": "Cit Collection",
				"date": today(),
				"expected_total": 10,
				"donations": [
					{
						"person": self.person.name,
						"fund": fund,
						"payment_type": ensure("Cit Payment Type", {"type": "_Test Privacy Cash"}),
						"amount": 10,
					}
				],
			}
		).insert(ignore_permissions=True)
		statement = frappe.get_doc(
			{
				"doctype": "Cit Giving Statement",
				"person": self.person.name,
				"from_date": "2029-01-01",
				"to_date": "2029-12-31",
			}
		).insert(ignore_permissions=True)
		gift = frappe.get_doc(
			{"doctype": "Cit Online Donation", "amount": 25, "fund": fund, "person": self.person.name}
		).insert(ignore_permissions=True)
		copies = (
			("Cit Donation", collection.donations[0].name, "person_email"),
			("Cit Giving Statement", statement.name, "email"),
			("Cit Online Donation", gift.name, "email"),
		)
		for doctype, name, fieldname in copies:
			frappe.db.set_value(doctype, name, fieldname, self.user)

		self.delete_account()

		for doctype, name, fieldname in copies:
			self.assertFalse(frappe.db.get_value(doctype, name, fieldname), doctype)


class TestRemoveDuePersonalData(RollbackEachTest):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		for status in ("Active", "Inactive"):
			ensure("Cit Member Status", {"status": status})

	def setUp(self):
		super().setUp()
		frappe.db.set_single_value("Cit People Settings", "remove_inactive_after_years", 5)
		self.boundary = add_years(today(), -5)
		self.due = self.make_inactive("Due", self.boundary)
		self.not_yet = self.make_inactive("Not Yet", add_days(self.boundary, 1))
		self.deceased = self.make_inactive("Deceased", add_years(self.boundary, -10))
		frappe.db.set_value("Cit Person", self.deceased, "is_deceased", 1)

	def make_inactive(self, first_name, since):
		person = make_person(f"_Test Retention {first_name}", "Person", membership_status="Inactive").name
		frappe.db.set_value("Cit Person", person, "inactive_since", since)
		return person

	def run_job(self):
		with patch.object(frappe.db, "commit"):
			remove_due_personal_data()
		return {
			person: frappe.db.get_value("Cit Person", person, "first_name")
			for person in (self.due, self.not_yet, self.deceased)
		}

	def test_zero_years_removes_nothing(self):
		frappe.db.set_single_value("Cit People Settings", "remove_inactive_after_years", 0)

		self.assertNotIn(ANONYMIZED, self.run_job().values())
		self.assertEqual(due_rows({}), [])

	def test_a_person_inactive_exactly_the_years_set_is_removed_and_a_day_less_is_kept(self):
		names = self.run_job()

		self.assertEqual(names[self.due], ANONYMIZED)
		self.assertEqual(names[self.not_yet], "_Test Retention Not Yet")
		comments = frappe.get_all(
			"Comment",
			filters={"reference_doctype": "Cit Person", "reference_name": self.due},
			pluck="content",
		)
		self.assertTrue(any("Inactive since" in comment for comment in comments))

	def test_people_who_have_died_are_kept(self):
		self.assertEqual(self.run_job()[self.deceased], "_Test Retention Deceased")

	def test_the_report_lists_who_is_due_by_a_date_with_their_removal_date(self):
		rows = {row.person: row.removal_date for row in due_rows({"due_by": add_days(today(), 1)})}

		self.assertEqual(rows.get(self.due), getdate(today()))
		self.assertEqual(rows.get(self.not_yet), getdate(add_days(today(), 1)))
		self.assertNotIn(self.deceased, rows)


def attach(doctype, name, title, field=None):
	"""A File attached to the record, kept at a web address so nothing is written to disk."""
	return (
		frappe.get_doc(
			{
				"doctype": "File",
				"file_url": f"https://example.com/_test_{title}.pdf",
				"attached_to_doctype": doctype,
				"attached_to_name": name,
				"attached_to_field": field,
			}
		)
		.insert(ignore_permissions=True)
		.name
	)


def due_rows(filters):
	from churchit.cit_people.report.personal_data_due_for_removal.personal_data_due_for_removal import (
		execute,
	)

	return execute(filters)[1]
