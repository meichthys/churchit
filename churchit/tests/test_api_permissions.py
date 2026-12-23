# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""A REST caller meets the refusals the desk shows, on the doctypes whose permission hooks decide access.

Each test signs in as the user a caller would be and makes the calls `/api/resource` makes in
`frappe.api.v1`: `read_doc` (GET one, `get_doc` and `check_permission`), `document_list` (GET a
list, `frappe.client.get_list`) and `update_doc` (PUT). An update loads the record with no check,
applies whatever the caller sent and saves it, so the hooks see the caller's values; a refused
update must not save, and a saved one returns the whole record.
"""

import json
from typing import ClassVar
from unittest.mock import patch

import frappe
from frappe.api import API_URL_MAP
from frappe.api.v1 import document_list, read_doc, update_doc
from frappe.auth import LoginManager
from frappe.desk.form.save import savedocs
from frappe.handler import run_doc_method
from frappe.utils import set_request

from churchit.ai.switch import MCP_PATH
from churchit.cit_finances.doctype.cit_budget import cit_budget as church_budget
from churchit.cit_foundations.church_access import set_user_church
from churchit.cit_people.doctype.cit_follow_up_card.test_cit_follow_up_card import make_workflow
from churchit.cit_people.followup import CARD, add_card
from churchit.cit_people.test_household import link_user, make_household, set_adult_age
from churchit.client import get as client_get
from churchit.client import refuse_filters_as_names
from churchit.tests.helpers import (
	RollbackEachTest,
	ensure,
	ensure_user,
	force_single_church,
	make_person,
	make_two_churches,
)

PRAYER = "Cit Prayer Request"
PERSON = "Cit Person"
FAMILY = "Cit Family"
RAZORPAY = "payments.payment_gateways.doctype.razorpay_settings.razorpay_settings"


class RestTestCase(RollbackEachTest):
	def tearDown(self):
		frappe.local.form_dict = frappe._dict()
		super().tearDown()

	def rest_read(self, doctype, name):
		frappe.local.form_dict = frappe._dict()
		return read_doc(doctype, name)

	def rest_list(self, doctype, names) -> set[str]:
		frappe.local.form_dict = frappe._dict(filters=json.dumps([["name", "in", names]]), limit=100)
		return {row.name for row in document_list(doctype)}

	def assert_cannot_open(self, doctype, name):
		for read in (self.rest_read, client_get):
			with self.assertRaises(frappe.PermissionError, msg=f"{read.__name__} {doctype} {name}"):
				read(doctype, name)

	def run_on_copy(self, user, method, copy):
		"""Run the whitelisted *method* as `frm.call` does, on the document *copy* the browser sends."""
		frappe.local.request = frappe._dict(method="POST")
		frappe.local.response = frappe._dict(docs=[])
		frappe.set_user(user)
		try:
			return run_doc_method(method, docs=frappe.as_json(copy))
		finally:
			del frappe.local.request
			frappe.set_user("Administrator")

	def saves(self, user, doctype, name, data) -> bool:
		"""True when *user* saved *data* over `name` through the REST update; undone either way."""
		frappe.db.savepoint("rest_update")
		frappe.set_user(user)
		frappe.local.form_dict = frappe._dict(data=json.dumps(data))
		try:
			update_doc(doctype, name)
			return True
		except (frappe.PermissionError, frappe.CannotChangeConstantError):
			return False
		finally:
			frappe.set_user("Administrator")
			frappe.db.rollback(save_point="rest_update")


class TestPrayerRequestOverRest(RestTestCase):
	"""Church Prayer Team reads every request but another person's Private one (prayer_access.py).

	Its own DocPerm reads every request and writes none. Church Staff and Church User write their
	own requests only, so they are not readers in the hook's sense.
	"""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		force_single_church()
		request_type = ensure("Cit Prayer Request Type", {"type": "Health"})
		cls.private, cls.team = (
			frappe.get_doc(
				{
					"doctype": PRAYER,
					"title": f"_Test REST {visibility}",
					"type": request_type,
					"visibility": visibility,
					"request": "_Test REST request",
				}
			)
			.insert(ignore_permissions=True)
			.name
			for visibility in ("Private", "Prayer Team")
		)
		cls.praying = [
			ensure_user(f"_test_rest_prayer_{key}@example.com", key, roles=(*roles, "Church Prayer Team"))
			for key, roles in (("team", ()), ("staff", ("Church Staff",)), ("member", ("Church User",)))
		]

	def test_the_prayer_team_cannot_open_another_persons_private_request(self):
		for user in self.praying:
			frappe.set_user(user)
			self.assertEqual(self.rest_read(PRAYER, self.team).name, self.team)
			self.assert_cannot_open(PRAYER, self.private)

	def test_the_prayer_team_does_not_list_another_persons_private_request(self):
		for user in self.praying:
			frappe.set_user(user)
			self.assertEqual(self.rest_list(PRAYER, [self.private, self.team]), {self.team}, user)

	def test_the_prayer_team_cannot_update_another_persons_private_request(self):
		"""Not even by sending itself as the owner, which the hook and Frappe's if_owner rights both read.

		Frappe refuses a changed owner in `validate_set_only_once`, after the permission check passed.
		"""
		saved = [
			(user, field)
			for user in self.praying
			for field, value in (
				("request", "_Test changed"),
				("visibility", "Whole Church"),
				("owner", user),
			)
			if self.saves(user, PRAYER, self.private, {field: value})
		]
		self.assertEqual(saved, [], "Prayer team members who saved another person's Private request")
		stored = frappe.db.get_value(PRAYER, self.private, ["owner", "visibility"], as_dict=True)
		self.assertEqual((stored.owner, stored.visibility), ("Administrator", "Private"))


class TestFollowupCardOverRest(RestTestCase):
	"""The follow-up role reaches only the cards assigned to it, by the stored `_assign` (followup.py)."""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		force_single_church()
		cls.caller = ensure_user("_test_rest_caller@example.com", "Caller", roles=("Church Follow-up",))
		other = ensure_user("_test_rest_other_caller@example.com", "Other", roles=("Church Follow-up",))
		workflow = make_workflow("_Test REST Cards", [("Call", None, 1)]).name
		cls.mine = add_card(make_person("_Test REST", "Mine").name, workflow, assignee=cls.caller)
		cls.unassigned = add_card(make_person("_Test REST", "Unassigned").name, workflow)
		cls.theirs = add_card(make_person("_Test REST", "Theirs").name, workflow, assignee=other)

	def test_the_follow_up_role_opens_only_its_own_cards(self):
		frappe.set_user(self.caller)

		self.assertEqual(self.rest_read(CARD, self.mine).name, self.mine)
		for card in (self.unassigned, self.theirs):
			self.assert_cannot_open(CARD, card)

	def test_the_follow_up_role_lists_only_its_own_cards(self):
		frappe.set_user(self.caller)

		self.assertEqual(self.rest_list(CARD, [self.mine, self.unassigned, self.theirs]), {self.mine})

	def test_a_forged_assignment_opens_no_card(self):
		forged = {"_assign": json.dumps([self.caller]), "outcome": "_Test claimed"}
		saved = [
			card for card in (self.unassigned, self.theirs) if self.saves(self.caller, CARD, card, forged)
		]

		self.assertEqual(saved, [], "Cards the follow-up role claimed by sending itself as the assignee")
		self.assertIsNone(frappe.db.get_value(CARD, self.unassigned, "_assign"))


class TestPortalMemberOverRest(RestTestCase):
	"""A portal member reaches their own Person and Children and their own Family (member_access.py)."""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		force_single_church()
		set_adult_age(18)
		cls.family, cls.father, _mother, cls.son, _gran = make_household("_Test REST Household")
		cls.member = link_user(cls.father, "_test_rest_father@example.com")
		cls.other_family, cls.other_father, _mother, cls.other_son, _gran = make_household(
			"_Test REST Neighbours", last_name="Jones"
		)

	def test_a_member_opens_no_other_households_person_or_family(self):
		frappe.set_user(self.member)

		self.assertEqual(self.rest_read(PERSON, self.father).name, self.father)
		for doctype, name in (
			(PERSON, self.other_father),
			(PERSON, self.other_son),
			(FAMILY, self.other_family),
		):
			self.assert_cannot_open(doctype, name)

	def test_a_member_lists_only_their_own_household(self):
		frappe.set_user(self.member)
		people = [self.father, self.son, self.other_father, self.other_son]

		self.assertEqual(self.rest_list(PERSON, people), {self.father, self.son})
		self.assertEqual(self.rest_list(FAMILY, [self.family, self.other_family]), {self.family})

	def test_a_member_cannot_update_another_household(self):
		"""Not even by naming themselves as the person's portal user, which the Person hook reads."""
		attempts = [
			(PERSON, self.other_father, {"alergies": "_Test REST"}),
			(PERSON, self.other_father, {"alergies": "_Test REST", "user": self.member}),
			(PERSON, self.other_son, {"alergies": "_Test REST", "user": self.member}),
			(FAMILY, self.other_family, {"photo": "/files/_test_rest.png"}),
		]
		saved = [attempt for attempt in attempts if self.saves(self.member, *attempt)]

		self.assertEqual(saved, [], "Updates a member made to another household")

	def test_a_member_cannot_change_who_they_are_to_the_church(self):
		changes = {
			"user": ensure_user("_test_rest_someone@example.com", "Someone"),
			"membership": ensure("Cit Membership Type", {"type": "_Test REST Member"}),
			"membership_status": ensure("Cit Member Status", {"status": "_Test REST Status"}),
			"inactive_reason": ensure("Cit Inactive Reason", {"reason": "_Test REST Moved"}),
			"family": self.other_family,
			"is_deceased": 1,
		}
		saved = [
			field
			for field, value in changes.items()
			if self.saves(self.member, PERSON, self.father, {field: value})
		]

		self.assertEqual(saved, [], "Fields a member changed on their own Person")
		self.assertTrue(self.saves(self.member, PERSON, self.father, {"alergies": "_Test REST Pollen"}))

	def test_a_member_cannot_run_a_person_method_on_a_forged_copy(self):
		"""`run_doc_method` checks read on the copy the browser sends, where the member named themselves."""
		forged = frappe.get_doc(PERSON, self.other_father).as_dict()
		forged.update(
			user=self.member, emails=[{"email_address": "_test_rest_forged@example.com", "is_primary": 1}]
		)
		ensure(
			"Email Account",
			{"enable_outgoing": 1, "default_outgoing": 1},
			{
				"email_account_name": "_Test REST Outgoing",
				"email_id": "_test_rest_outgoing@example.com",
				"service": "GMail",
				"enable_outgoing": 1,
				"default_outgoing": 1,
				"no_smtp_authentication": 1,
			},
		)
		for method in ("invite_to_portal", "new_family_from_person"):
			with self.assertRaises(frappe.PermissionError, msg=method):
				self.run_on_copy(self.member, method, forged)


class TestPortalMemberChurchOverRest(RestTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		_root, cls.branch_a, cls.branch_b = make_two_churches()
		cls.member = ensure_user("_test_rest_branch_member@example.com", "Branch")
		cls.person = make_person("_Test REST", "Branch Member", church=cls.branch_a, user=cls.member).name

	def test_a_member_cannot_move_themselves_to_another_church(self):
		self.assertFalse(self.saves(self.member, PERSON, self.person, {"church": self.branch_b}))
		self.assertEqual(frappe.db.get_value(PERSON, self.person, "church"), self.branch_a)
		self.assertTrue(self.saves(self.member, PERSON, self.person, {"alergies": "_Test REST Dust"}))


class TestBudgetProgressOverRest(RestTestCase):
	"""`ChurchBudget.get_progress` totals the spending of the budget's own church, as the budget is stored.

	The form calls it with `frm.call`, which sends the form as `docs=`, and Frappe checks read on
	that copy, where an empty church passes every User Permission.
	"""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		_root, cls.branch_a, _branch_b = make_two_churches()
		cls.finance = ensure_user("_test_rest_finance@example.com", "Finance", roles=("Church Finance",))
		make_person("_Test REST", "Finance", church=cls.branch_a, user=cls.finance)
		cls.budget = frappe.get_doc(
			{
				"doctype": "Cit Budget",
				"start_date": "2031-01-01",
				"end_date": "2031-12-31",
				"church": cls.branch_a,
			}
		).insert(ignore_permissions=True)

	def test_a_forged_church_totals_no_other_churchs_spending(self):
		copy = self.budget.as_dict()
		copy.update(church="", include_branches=1)
		with patch.object(
			church_budget, "get_expense_totals", wraps=church_budget.get_expense_totals
		) as totals:
			try:
				self.run_on_copy(self.finance, "get_progress", copy)
			except frappe.PermissionError:
				pass

		totalled = {
			(call.kwargs.get("church"), call.kwargs.get("include_branches")) for call in totals.call_args_list
		}
		self.assertLessEqual(
			totalled, {(self.branch_a, False)}, "Spending totalled for a church the caller sent"
		)


class TestRecordFoundByFilters(RestTestCase):
	"""`frappe.client.get` with filters in place of a name finds only what the caller may read (churchit/client.py)."""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		force_single_church()
		cls.member = ensure_user("_test_filters_member@example.com", "Member")
		cls.staff = ensure_user("_test_filters_staff@example.com", "Staff", roles=("Church Staff",))
		cls.category = ensure("Cit Care Request Type", {"type": "_Test Filters Care"})
		cls.person = make_person("_Test Filters", "Person", middle_name="Barnabas", user=cls.member)

	def ask_for_care(self, user, description) -> str:
		frappe.set_user(user)
		request = frappe.new_doc(
			"Cit Care Request", person=self.person.name, category=self.category, description=description
		)
		return request.insert(ignore_permissions=True).name

	def get_answer(self, doctype, filters, **values):
		"""What Frappe's own name answers a request: the record, or the kind of the refusal."""
		get = frappe.get_attr(frappe.override_whitelisted_method("frappe.client.get"))
		try:
			return get(doctype, filters=json.dumps(filters), **values).name
		except (frappe.PermissionError, frappe.DoesNotExistError) as refusal:
			return type(refusal)

	def test_a_filter_tells_nothing_about_a_record_that_the_caller_cannot_open(self):
		self.ask_for_care("Administrator", "_Test lost her job")
		own = self.ask_for_care(self.member, "_Test lost his house")

		for word, answer in (
			("job", frappe.DoesNotExistError),
			("ship", frappe.DoesNotExistError),
			("house", own),
			("lost", own),
		):
			with self.subTest(word=word):
				filters = {"description": ["like", f"_Test%{word}%"]}
				self.assertEqual(self.get_answer("Cit Care Request", filters), answer)
				as_list = [["Cit Care Request", "description", "like", f"_Test%{word}%"]]
				self.assertEqual(self.get_answer("Cit Care Request", as_list), answer)

	def test_a_filter_tells_nothing_about_a_doctype_or_a_field_that_the_caller_cannot_read(self):
		"""Church Staff read every person, but not whether they give."""
		self.person.db_set("is_lapsed_giver", 1, update_modified=False)
		for user, doctype, field, true, untrue in (
			(self.member, "Cit Weekly Metrics", "name", ["is", "set"], "_Test"),
			(self.staff, "Cit Person", "is_lapsed_giver", 1, 7),
		):
			frappe.set_user(user)
			for value in (true, untrue):
				with self.subTest(doctype=doctype, value=value):
					self.assertEqual(self.get_answer(doctype, {field: value}), frappe.PermissionError)

	def test_the_first_match_is_the_newest_record(self):
		for description in ("_Test first", "_Test second"):
			newest = self.ask_for_care("Administrator", description)

		self.assertEqual(self.get_answer("Cit Care Request", {"description": ["like", "_Test%"]}), newest)
		self.assertEqual(self.get_answer("Cit Person", {"middle_name": "Barnabas"}), self.person.name)

	def test_a_row_of_a_table_is_found_with_the_doctype_of_its_record(self):
		usher = ensure("Cit Position Type", {"position": "_Test Filters Usher"})
		self.person.append("positions", {"position": usher})
		self.person.save()
		filters = {"parent": self.person.name, "position": usher}

		frappe.set_user(self.staff)
		self.assertEqual(
			self.get_answer("Cit Position", filters, parent="Cit Person"), self.person.positions[0].name
		)
		self.assertEqual(self.get_answer("Cit Position", filters), frappe.PermissionError)

	def test_a_record_with_a_name_and_settings_need_no_filters(self):
		self.assertEqual(client_get("Cit Person", self.person.name).name, self.person.name)
		for filters in (None, "{}"):
			self.assertEqual(client_get("Website Settings", filters=filters).name, "Website Settings")


class TestFilterInPlaceOfAName(RestTestCase):
	"""Frappe and Payments also search with a filter where they take a name, before any check (churchit/client.py)."""

	FILTER: ClassVar = {"request": ["like", "_Test%"]}
	FLAT_FILTER: ClassVar = ["request", "like", "_Test%"]

	def is_refused(self, path, body="", **arguments) -> bool:
		"""True when a request to *path*, or to a method, stops before Frappe reads its arguments."""
		set_request(path=path if path.startswith("/") else f"/api/method/{path}", data=body)
		frappe.local.form_dict = frappe._dict(arguments)
		try:
			refuse_filters_as_names()
			return False
		except frappe.ValidationError:
			return True
		finally:
			del frappe.local.request

	def test_a_request_with_a_filter_in_the_place_of_a_name_is_refused(self):
		record = {"doctype": PRAYER, "name": self.FILTER}
		assign = "frappe.desk.form.assign_to.add_multiple"
		for path, arguments in (
			(assign, {"name": self.FILTER}),
			(assign, {"name": json.dumps([self.FILTER])}),
			(assign, {"name": self.FLAT_FILTER}),
			(assign, {"name": ["request", None, "LIKE", "_Test%"]}),
			(f"/api/v2/method/{assign}", {"name": self.FILTER}),
			("/", {"cmd": assign, "name": self.FILTER}),
			(
				"frappe.automation.doctype.assignment_rule.assignment_rule.bulk_apply",
				{"docnames": [self.FILTER]},
			),
			("frappe.model.workflow.get_transitions", {"doc": json.dumps(record)}),
			("frappe.client.bulk_update", {"docs": json.dumps([{"docname": self.FILTER}])}),
			("frappe.desk.doctype.tag.tag.add_tags", {"tags": "[]", "docs": json.dumps([self.FILTER])}),
			(
				"frappe.desk.reportview.delete_items",
				{"doctype": PRAYER, "items": json.dumps([[self.FILTER]])},
			),
			("frappe.desk.form.utils.remove_attach", {"fid": [self.FILTER]}),
			# The same method under the name of a module that imports it.
			("churchit.tests.test_api_permissions.savedocs", {"doc": json.dumps(record)}),
			# These hand the call on to a method, whose arguments have other names.
			(
				"frappe.model.mapper.make_mapped_doc",
				{"method": "frappe.client.delete", "source_name": PRAYER},
			),
			("frappe.desk.treeview.get_all_nodes", {"tree_method": "frappe.client.delete"}),
			(MCP_PATH, {"params": {"arguments": {"method": assign, "args": {"name": self.FILTER}}}}),
			("/api/resource/Cit Prayer Request/x", {"name": self.FILTER}),
			("/api/resource/Cit Prayer Request/x", {"data": json.dumps({"name": self.FILTER})}),
			("/printview", {"name": self.FILTER}),
			# A visitor can send the rest.
			("/api/resource/Personal Data Download Request", {"user": self.FILTER}),
			(
				"frappe.website.doctype.web_form.web_form.accept",
				{"web_form": "request-data", "data": json.dumps({"user": self.FILTER})},
			),
			(f"{RAZORPAY}.get_order", {"doctype": PRAYER, "docname": self.FILTER}),
			(f"{RAZORPAY}.order_payment_failure", {"integration_request": self.FILTER, "params": "{}"}),
			("/razorpay_checkout", {"token": self.FILTER}),
			# A number finds each payment whose secret name starts with it, and 0 the names that start with a letter.
			("/razorpay_checkout", {"token": 7}),
			("/razorpay_checkout", {"token": 0}),
			("/payment-cancel", {"token": [7]}),
		):
			with self.subTest(path=path, arguments=arguments):
				self.assertTrue(self.is_refused(path, **arguments))

	def test_a_method_is_known_by_each_address_that_frappe_takes(self):
		"""More can follow its name, and in /api/v2 it can stand by its short name after a doctype."""
		method = f"{RAZORPAY}.order_payment_failure"
		addresses = {
			"<path:method>": f"{method}/x",
			"<doctype>/<method>": "Razorpay Settings/order_payment_failure/",
			"<method>": f"{method}/",
		}
		rules = [
			rule.rule for rule in API_URL_MAP.iter_rules() if rule.endpoint.__name__ == "handle_rpc_call"
		]
		self.assertTrue(rules)
		for path in rules:
			for part, address in addresses.items():
				path = path.replace(part, address)
			with self.subTest(path=path):
				self.assertFalse(self.is_refused(path, integration_request="7ab3"))
				for name in (self.FILTER, 7):
					self.assertTrue(self.is_refused(path, integration_request=name))

	def test_a_record_that_is_not_sent_as_json_is_read_too(self):
		"""/api/resource takes it from the body of the request itself (frappe.api.v1.get_request_form_data)."""
		path = "/api/resource/Cit Prayer Request/x"
		self.assertTrue(self.is_refused(path, json.dumps({"parent": self.FILTER}), title="x"))
		for body in (json.dumps({"parent": "x"}), "parent=x"):
			self.assertFalse(self.is_refused(path, body))

	def test_a_request_with_names_filters_and_rows_is_not_refused(self):
		rows = [{"name": "x"}, {"label": "y"}]
		for path, arguments in (
			("/about", {}),
			# The browser writes the filters of a list into the address of the desk.
			("/desk/cit-person/view/list", {"name": json.dumps(["in", ["x", "y"]])}),
			("/app/user-permission", {"user": json.dumps(["not in", ["x"]])}),
			("frappe.client.get_list", {"doctype": PRAYER, "filters": {"name": ["in", ["x", "y"]]}}),
			("frappe.desk.form.assign_to.add_multiple", {"name": json.dumps(["x", "y", "z"])}),
			("frappe.desk.form.load.getdoc", {"name": "[x], {y}"}),
			("frappe.desk.form.load.getdoc", {"name": 7}),
			(f"{RAZORPAY}.get_order", {"doctype": PRAYER, "docname": "x"}),
			("/razorpay_checkout", {"token": "7ab3", "order_id": None}),
			("frappe.model.workflow.get_common_transition_actions", {"docs": json.dumps(rows)}),
			("frappe.desk.doctype.dock.dock.save_user_dock", {"items": json.dumps(rows)}),
			("frappe.desk.treeview.get_all_nodes", {"tree_method": "frappe.desk.treeview.get_children"}),
			("frappe.model.mapper.make_mapped_doc", {"method": "churchit.client.get", "source_name": "x"}),
			# A record of another app can have tables and numbers with these names.
			("/api/resource/Cit Prayer Request", {"contacts": [{"phone": "1"}], "items": [{"quantity": 1}]}),
			("/api/resource/Cit Prayer Request", {"order_id": 1234, "token": {"scope": "all"}}),
			("frappe.client.insert", {"doc": {"doctype": PRAYER, "order_id": [{"quantity": 1}]}}),
			# Another app's own method says itself what it takes.
			("churchit.client.get", {"name": self.FILTER}),
		):
			with self.subTest(path=path, arguments=arguments):
				self.assertFalse(self.is_refused(path, **arguments))

	def test_the_login_finds_nobody_by_a_filter(self):
		for usr, text in ((["like", "a%"], "['like', 'a%']"), ("a@example.com", "a@example.com"), (None, "")):
			with self.subTest(usr=usr):
				frappe.local.form_dict = frappe._dict(usr=usr)
				LoginManager.run_trigger(None, "before_login")
				self.assertEqual(frappe.form_dict.usr, text)

	def test_no_record_is_saved_with_a_filter_as_its_name(self):
		"""Frappe looks for the stored record under the name that was sent, before it compares anything else."""
		force_single_church()
		member = ensure_user("_test_filter_name@example.com", "Member")
		person = make_person("_Test Filter", "Name", user=member)
		values = {
			"doctype": PRAYER,
			"type": ensure("Cit Prayer Request Type", {"type": "Health"}),
			"visibility": "Private",
			"request": "_Test debt",
		}
		frappe.get_doc({**values, "title": "_Test hidden"}).insert(ignore_permissions=True)
		frappe.set_user(member)
		own = frappe.get_doc({**values, "title": "_Test own", "requestor": person.name, "request": "_Test"})
		own.insert(ignore_permissions=True)

		self.assertTrue(self.saves(member, PRAYER, own.name, {"title": "_Test changed"}))
		for word in ("debt", "ship"):
			for name in ({"request": ["like", f"%{word}"]}, ["request", "like", f"%{word}"]):
				with self.subTest(name=name):
					self.assertFalse(self.saves(member, PRAYER, own.name, {"name": name}))


class TestStoredChurch(RestTestCase):
	"""User Permissions count the church a record is stored in, not the one the caller sends."""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		_root, cls.branch_a, cls.branch_b = make_two_churches()
		cls.addClassCleanup(frappe.clear_cache)
		cls.manager_b = ensure_user(
			"_test_rest_stored_church@example.com", "Stored Church", roles=("Church Manager",)
		)
		set_user_church(cls.manager_b, cls.branch_b)

	def location(self, church, **values):
		return (
			frappe.get_doc(
				{
					"doctype": "Cit Location",
					"location_name": f"_Test Stored {church}",
					"church": church,
					**values,
				}
			)
			.insert(ignore_permissions=True)
			.name
		)

	def collection(self, church):
		fund_name = f"_Test Stored Fund {church}"
		fund = ensure("Cit Fund", {"fund": fund_name}, {"fund": fund_name, "church": church})
		payment_type = ensure("Cit Payment Type", {"type": "_Test Stored Cash"})
		collection = frappe.get_doc(
			{"doctype": "Cit Collection", "date": "2031-02-02", "expected_total": 5, "church": church}
		)
		collection.append("donations", {"amount": 5, "fund": fund, "payment_type": payment_type})
		collection.insert(ignore_permissions=True)
		collection.submit()
		return collection.name

	def test_another_churchs_record_cannot_be_moved_by_naming_my_church(self):
		name = self.location(self.branch_a)

		self.assertFalse(self.saves(self.manager_b, "Cit Location", name, {"church": self.branch_b}))
		self.assertEqual(frappe.db.get_value("Cit Location", name, "church"), self.branch_a)

	def test_my_churchs_and_shared_records_still_save(self):
		mine = self.location(self.branch_b)
		shared = self.location(self.branch_a, is_shared=1)

		self.assertTrue(
			self.saves(self.manager_b, "Cit Location", mine, {"location_name": "_Test Renamed B"})
		)
		self.assertTrue(
			self.saves(self.manager_b, "Cit Location", shared, {"location_name": "_Test Renamed Shared"})
		)

	def test_another_churchs_record_cannot_be_cancelled_through_a_copy(self):
		"""The desk's Cancel sends the whole document, so Frappe checks cancel on the church in that copy."""
		name = self.collection(self.branch_a)
		copy = frappe.get_doc("Cit Collection", name).as_dict()
		copy["church"] = self.branch_b
		frappe.local.response = frappe._dict(docs=[])
		frappe.set_user(self.manager_b)
		try:
			with self.assertRaises(frappe.PermissionError):
				savedocs(frappe.as_json(copy), "Cancel")
		finally:
			frappe.set_user("Administrator")

		self.assertEqual(frappe.db.get_value("Cit Collection", name, "docstatus"), 1)
