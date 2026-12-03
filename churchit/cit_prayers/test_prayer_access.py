# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).


import frappe
from frappe.tests.utils import FrappeTestCase

from churchit.portal.care import get_community_requests
from churchit.tests.helpers import ensure, ensure_user, make_person


class TestPrayerAccess(FrappeTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		request_type = ensure("Cit Prayer Request Type", {"type": "Health"})
		cls.private, cls.team, cls.whole = (
			frappe.get_doc(
				{
					"doctype": "Cit Prayer Request",
					"title": f"_Test Access {visibility}",
					"type": request_type,
					"visibility": visibility,
				}
			).insert(ignore_permissions=True)
			for visibility in ("Private", "Prayer Team", "Whole Church")
		)
		cls.member = ensure_user("_test_access_member@example.com", "_Test Member")
		if not frappe.db.exists("Cit Person", {"user": cls.member}):
			make_person("_Test Access", "Member", user=cls.member)
		cls.praying = ensure_user(
			"_test_access_team@example.com", "_Test Team", roles=("Church User", "Church Prayer Team")
		)
		cls.staff_praying = ensure_user(
			"_test_access_staff_team@example.com", "_Test Staff", roles=("Church Staff", "Church Prayer Team")
		)
		cls.care = ensure_user("_test_access_care@example.com", "_Test Care", roles=("Church Pastoral Care",))
		cls.own_private = frappe.get_doc(
			{
				"doctype": "Cit Prayer Request",
				"title": "_Test Access Own Private",
				"type": request_type,
				"visibility": "Private",
			}
		).insert(ignore_permissions=True)
		frappe.db.set_value("Cit Prayer Request", cls.own_private.name, "owner", cls.praying)

	def tearDown(self):
		frappe.set_user("Administrator")

	def readable(self, user):
		"""The test requests *user* lists, and the ones they may open."""
		names = {self.private.name, self.team.name, self.whole.name, self.own_private.name}
		frappe.set_user(user)
		listed = set(frappe.get_list("Cit Prayer Request", filters={"name": ("in", names)}, pluck="name"))
		opened = {name for name in names if frappe.has_permission("Cit Prayer Request", "read", doc=name)}
		frappe.set_user("Administrator")
		return listed, opened

	def test_the_prayer_team_reads_every_request_but_another_persons_private_one(self):
		expected = {self.team.name, self.whole.name, self.own_private.name}
		self.assertEqual(self.readable(self.praying), (expected, expected))

	def test_staff_on_the_prayer_team_still_cannot_read_private_requests(self):
		expected = {self.team.name, self.whole.name}
		self.assertEqual(self.readable(self.staff_praying), (expected, expected))

	def test_a_member_reads_only_their_own_requests(self):
		self.assertEqual(self.readable(self.member), (set(), set()))

	def test_pastoral_care_reads_private_requests(self):
		listed, opened = self.readable(self.care)
		self.assertIn(self.private.name, listed)
		self.assertIn(self.private.name, opened)

	def test_the_community_page_hides_closed_ended_and_unapproved_requests(self):
		ensure("Cit Prayer Request Status", {"status": "Answered"})
		hidden = {
			frappe.get_doc(
				{
					"doctype": "Cit Prayer Request",
					"title": f"_Test Access {title}",
					"type": self.whole.type,
					"visibility": "Whole Church",
					**values,
				}
			)
			.insert(ignore_permissions=True)
			.name
			for title, values in (
				("Answered", {"status": "Answered"}),
				("Ended", {"end_date": "2020-01-01 00:00:00"}),
				("Unapproved", {"approved_for_list": 0}),
			)
		}

		frappe.set_user(self.member)
		listed = {row["name"] for row in get_community_requests()["items"]}

		self.assertIn(self.whole.name, listed)
		self.assertFalse(hidden & listed)
		self.assertTrue(frappe.get_doc("Cit Prayer Request", self.whole.name).has_webform_permission())
		for name in hidden:
			self.assertFalse(frappe.get_doc("Cit Prayer Request", name).has_webform_permission(), name)
