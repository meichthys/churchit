# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

import frappe
from frappe.utils import CallbackManager

from churchit.cit_people.doctype.cit_connected_site.test_cit_connected_site import (
	MEMBER,
	ConnectedSiteTestCase,
	make_connected_site,
	make_member_link,
)
from churchit.tests.helpers import ensure_user, force_single_church


class TestConnectedSiteMember(ConnectedSiteTestCase):
	def test_a_manager_of_one_church_cannot_end_a_link(self):
		member = make_member_link(make_connected_site().name, self.approver)
		frappe.set_user(self.branch_manager)

		self.assertRaises(frappe.PermissionError, frappe.delete_doc, MEMBER, member)
		frappe.set_user("Administrator")
		self.assertTrue(frappe.db.exists(MEMBER, member))

	def test_an_approver_ends_a_link(self):
		member = make_member_link(make_connected_site().name, self.approver)
		frappe.set_user(self.approver)

		frappe.delete_doc(MEMBER, member)

		self.assertFalse(frappe.db.exists(MEMBER, member))

	def test_a_link_ended_by_hand_leaves_no_copy_with_the_member_key(self):
		member = make_member_link(make_connected_site().name, self.approver)
		frappe.set_user(self.approver)
		pending, frappe.db.before_commit = frappe.db.before_commit, CallbackManager()
		try:
			frappe.delete_doc(MEMBER, member)
			frappe.db.before_commit.run()
		finally:
			frappe.db.before_commit = pending

		self.assertFalse(
			frappe.db.exists("Deleted Document", {"deleted_doctype": MEMBER, "deleted_name": member})
		)

	def test_every_church_manager_of_a_single_church_site_reads_the_links(self):
		member = make_member_link(make_connected_site().name, self.approver)
		force_single_church()
		frappe.set_user(self.branch_manager)

		self.assertTrue(frappe.has_permission(MEMBER, "read", doc=member))
		self.assertIn(member, frappe.get_list(MEMBER, pluck="name"))

	def test_a_deleted_user_takes_their_links_along(self):
		user = ensure_user("_test_connected_leaver@example.com", "ConnectedLeaver")
		member = make_member_link(make_connected_site().name, user)

		frappe.delete_doc("User", user, ignore_permissions=True)

		self.assertFalse(frappe.db.exists(MEMBER, member))
		self.assertFalse(
			frappe.db.exists("Deleted Document", {"deleted_doctype": MEMBER, "deleted_name": member})
		)
