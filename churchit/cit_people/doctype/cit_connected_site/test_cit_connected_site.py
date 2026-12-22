# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

import json

import frappe
from frappe.client import save
from frappe.desk.form.save import discard
from frappe.utils import now_datetime
from frappe.utils.password import get_decrypted_password

from churchit.cit_people.doctype.cit_connected_site.cit_connected_site import (
	APPROVED,
	MEMBER,
	REFUSED,
	STOPPED,
	WAITING,
)
from churchit.tests.helpers import (
	RollbackEachTest,
	ensure_root_church,
	ensure_user,
	make_branch,
	set_multi_church,
)

SITE = "Cit Connected Site"
ROW = "Cit Connected Site Church"
TEST_KEY = "test-site-key-not-secret-0123456789abcdefgh"
APPROVER = "_test_connected_approver@example.com"
BRANCH_MANAGER = "_test_connected_branch@example.com"


def make_connected_site(host: str = "_test-app.example.com", status: str = APPROVED, churches=()):
	"""A Cit Connected Site and its OAuth Client, as register_site and an approval leave them."""
	client = frappe.get_doc(
		{
			"doctype": "OAuth Client",
			"app_name": f"EvangelizeIT at {host}",
			"scopes": "ibt.member ibt.church",
			"redirect_uris": f"https://{host}/evangelize/church-connected",
			"default_redirect_uri": f"https://{host}/evangelize/church-connected",
			"grant_type": "Authorization Code",
			"response_type": "Code",
			"token_endpoint_auth_method": "None",
			"allowed_roles": [{"role": "Church User"}],
		}
	)
	client.flags.connected_site_client = True
	client.insert(ignore_permissions=True)
	return frappe.get_doc(
		{
			"doctype": SITE,
			"oauth_client": client.name,
			"app_title": "EvangelizeIT",
			"site_host": host,
			"status": status,
			"site_key": TEST_KEY,
			"approved_on": now_datetime() if status in (APPROVED, STOPPED) else None,
			"churches": [{"church": church} for church in churches],
		}
	).insert(ignore_permissions=True)


def make_member_link(site: str, user: str, member_key: str | None = None) -> str:
	return (
		frappe.get_doc(
			{
				"doctype": MEMBER,
				"connected_site": site,
				"user": user,
				"member_key": member_key or frappe.generate_hash(length=32),
				"linked_on": now_datetime(),
			}
		)
		.insert(ignore_permissions=True)
		.name
	)


def make_branch_manager() -> str:
	"""A Church Manager whose Person is in a branch, so a Church User Permission restricts them."""
	ensure_root_church()
	set_multi_church(True)
	branch = make_branch("_Test Connected Branch", "TCNB")
	ensure_user(BRANCH_MANAGER, "ConnectedBranch", roles=("Church Manager",))
	if not frappe.db.exists("User Permission", {"user": BRANCH_MANAGER, "allow": "Cit Church"}):
		frappe.get_doc(
			{"doctype": "User Permission", "user": BRANCH_MANAGER, "allow": "Cit Church", "for_value": branch}
		).insert(ignore_permissions=True)
	return BRANCH_MANAGER


def make_approver() -> str:
	return ensure_user(APPROVER, "ConnectedApprover", roles=("System Manager",))


class ConnectedSiteTestCase(RollbackEachTest):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.approver = make_approver()
		cls.branch_manager = make_branch_manager()
		cls.addClassCleanup(frappe.clear_cache)

	def put_as(self, user: str, name: str, values: dict) -> None:
		"""Save *values* into the site as a REST update does: every field the caller sends is applied."""
		frappe.set_user(user)
		try:
			frappe.get_doc(SITE, name).update(values).save()
		finally:
			frappe.set_user("Administrator")


class TestStatusButtons(ConnectedSiteTestCase):
	def press(self, user: str, name: str, button: str) -> str:
		frappe.set_user(user)
		try:
			getattr(frappe.get_doc(SITE, name), button)()
		finally:
			frappe.set_user("Administrator")
		return frappe.db.get_value(SITE, name, "status")

	def test_an_approver_approves_stops_and_starts_a_site_again(self):
		site = make_connected_site(status=WAITING)

		self.assertEqual(self.press(self.approver, site.name, "approve"), APPROVED)
		approved = frappe.db.get_value(SITE, site.name, ["approved_by", "approved_on"], as_dict=True)
		self.assertEqual(approved.approved_by, self.approver)
		self.assertTrue(approved.approved_on)
		self.assertEqual(self.press(self.approver, site.name, "stop"), STOPPED)
		self.assertEqual(self.press(self.approver, site.name, "start_again"), APPROVED)

	def test_an_approver_refuses_a_waiting_site_and_can_approve_it_later(self):
		site = make_connected_site(status=WAITING)

		self.assertEqual(self.press(self.approver, site.name, "refuse"), REFUSED)
		self.assertEqual(self.press(self.approver, site.name, "approve"), APPROVED)

	def test_a_button_works_only_from_its_statuses(self):
		site = make_connected_site(status=APPROVED)

		for button in ("approve", "refuse", "start_again"):
			with self.subTest(button):
				self.assertRaises(frappe.ValidationError, self.press, self.approver, site.name, button)
		self.assertEqual(frappe.db.get_value(SITE, site.name, "status"), APPROVED)

	def test_a_manager_of_one_church_presses_no_button(self):
		site = make_connected_site(status=WAITING)

		for button in ("approve", "refuse"):
			with self.subTest(button):
				self.assertRaises(frappe.PermissionError, self.press, self.branch_manager, site.name, button)
		self.assertEqual(frappe.db.get_value(SITE, site.name, "status"), WAITING)

	def test_the_form_knows_who_may_change_it(self):
		site = make_connected_site()
		for user, expected in ((self.approver, True), (self.branch_manager, False)):
			frappe.set_user(user)
			doc = frappe.get_doc(SITE, site.name)
			doc.run_method("onload")
			self.assertIs(doc.get_onload().get("can_loosen"), expected, user)


class TestRestWrites(ConnectedSiteTestCase):
	"""Frappe applies every field of a REST update, so the controller guards each one."""

	def test_a_manager_of_one_church_changes_nothing(self):
		site = make_connected_site(churches=[ensure_root_church()])
		changes = {
			"status": {"status": STOPPED},
			"site_key": {"site_key": "another-key"},
			"churches": {"churches": []},
			"cards_per_day": {"cards_per_day": 5},
		}
		for field, values in changes.items():
			with self.subTest(field):
				self.assertRaises(frappe.PermissionError, self.put_as, self.branch_manager, site.name, values)
		self.assertEqual(frappe.db.get_value(SITE, site.name, "cards_per_day"), 100)

	def test_a_manager_of_the_sites_churches_changes_no_church_row_by_itself(self):
		"""Frappe saves and deletes one row of a child table without the parent's checks."""
		frappe.set_user(self.branch_manager)
		branch = frappe.get_list("Cit Church", pluck="name", limit=1)[0]
		frappe.set_user("Administrator")
		site = make_connected_site(churches=[branch])
		row = site.churches[0].name

		frappe.set_user(self.branch_manager)
		self.assertRaises(frappe.PermissionError, save, frappe.get_doc(ROW, row).as_dict())
		self.assertRaises(frappe.PermissionError, frappe.delete_doc, ROW, row)
		added = {
			"doctype": ROW,
			"parent": site.name,
			"parenttype": SITE,
			"parentfield": "churches",
			"church": branch,
		}
		self.assertRaises(frappe.PermissionError, frappe.get_doc(added).insert)
		frappe.set_user("Administrator")
		self.assertEqual([row.church for row in frappe.get_doc(SITE, site.name).churches], [branch])

	def test_nobody_discards_or_renames_a_site(self):
		"""Frappe offers both over REST for every record: a discarded site could never be stopped, and the
		app signs with the name."""
		site = make_connected_site()

		for user in (self.approver, self.branch_manager, "Administrator"):
			with self.subTest(user):
				frappe.set_user(user)
				self.assertRaises(frappe.PermissionError, discard, SITE, site.name)
				self.assertRaises(
					frappe.PermissionError,
					frappe.get_doc(SITE, site.name).rename,
					"_test-renamed",
					force=True,
				)
		self.assertEqual(frappe.db.get_value(SITE, site.name, "docstatus"), 0)

	def test_an_approver_changes_only_churches_and_cards_a_day(self):
		site = make_connected_site(churches=[ensure_root_church()])

		for values in (
			{"status": STOPPED},
			{"site_key": "another-key"},
			{"site_key": ""},
			{"app_title": "X"},
		):
			with self.subTest(values):
				self.assertRaises(frappe.PermissionError, self.put_as, self.approver, site.name, values)
		self.put_as(self.approver, site.name, {"churches": [], "cards_per_day": 5})

		saved = frappe.get_doc(SITE, site.name)
		self.assertEqual((saved.status, saved.cards_per_day, saved.churches), (APPROVED, 5, []))
		self.assertEqual(get_decrypted_password(SITE, site.name, "site_key"), TEST_KEY)

	def test_the_form_saves_every_field_as_text(self):
		"""The desk sends the whole record back, dates as text, so an unchanged field must read as unchanged."""
		site = make_connected_site(status=WAITING)
		frappe.get_doc(SITE, site.name).approve()
		sent = json.loads(frappe.as_json(frappe.get_doc(SITE, site.name).as_dict()))
		sent["cards_per_day"] = 7

		frappe.set_user(self.approver)
		frappe.get_doc(sent).save()

		self.assertEqual(frappe.db.get_value(SITE, site.name, "cards_per_day"), 7)

	def test_no_code_replaces_or_removes_the_site_key(self):
		site = make_connected_site()

		for key in ("another-key", ""):
			with self.subTest(key=key):
				doc = frappe.get_doc(SITE, site.name)
				doc.site_key = key
				self.assertRaises(frappe.PermissionError, doc.save, ignore_permissions=True)
		self.assertEqual(get_decrypted_password(SITE, site.name, "site_key"), TEST_KEY)


class TestDelete(ConnectedSiteTestCase):
	def test_a_manager_of_one_church_cannot_delete_a_site(self):
		site = make_connected_site()
		frappe.set_user(self.branch_manager)

		self.assertRaises(frappe.PermissionError, frappe.delete_doc, SITE, site.name)
		frappe.set_user("Administrator")
		self.assertTrue(frappe.db.exists(SITE, site.name))

	def test_deleting_a_site_deletes_its_members_and_sign_in_client(self):
		site = make_connected_site()
		member = make_member_link(site.name, self.approver)
		token = frappe.get_doc(
			{
				"doctype": "OAuth Bearer Token",
				"client": site.name,
				"user": self.approver,
				"scopes": "openid",
				"access_token": frappe.generate_hash(),
				"expires_in": 3600,
			}
		).insert(ignore_permissions=True)
		frappe.set_user(self.approver)

		frappe.delete_doc(SITE, site.name)

		self.assertFalse(frappe.db.exists(MEMBER, member))
		self.assertFalse(
			frappe.db.exists("Deleted Document", {"deleted_doctype": MEMBER, "deleted_name": member})
		)
		self.assertFalse(frappe.db.exists("OAuth Bearer Token", token.name))
		self.assertFalse(frappe.db.exists("OAuth Client", site.name))

	def test_a_site_that_sent_a_card_is_kept(self):
		site = make_connected_site()
		card = frappe.get_doc(
			{"doctype": "Cit Connection Card", "first_name": "_Test Sent", "church": ensure_root_church()}
		).insert(ignore_permissions=True)
		frappe.db.set_value("Cit Connection Card", card.name, "connected_site", site.name)

		self.assertRaises(frappe.LinkExistsError, frappe.delete_doc, SITE, site.name)
