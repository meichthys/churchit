# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

from unittest.mock import patch

import frappe
from frappe.desk.doctype.dock.dock import drop_dock_caches

from churchit.cit_setup.doctype.cit_features import user_dock
from churchit.cit_setup.doctype.cit_features.test_cit_features import dock_flags
from churchit.cit_setup.doctype.cit_features.user_dock import (
	get_empty_sidebars,
	sync_every_user,
	sync_user_dock,
	sync_user_on_roles_change,
)
from churchit.tests.helpers import RollbackEachTest, ensure_user

NARROW_ROLES = {
	"check_in": ("Church Check-In", "Inbox User"),
	"follow_up": ("Church Follow-up", "Inbox User"),
}


class TestUserDock(RollbackEachTest):
	def setUp(self):
		super().setUp()
		self.addCleanup(drop_dock_caches, None)

	def make_user(self, key, roles=None):
		return ensure_user(f"_test_dock_{key}@example.com", key, roles=roles or NARROW_ROLES[key])

	def test_a_follow_up_user_keeps_only_the_modules_with_a_page_for_them(self):
		user = self.make_user("follow_up")

		empty = get_empty_sidebars(user)

		self.assertTrue({"Summary", "Communications", "Foundations", "Settings"} <= empty)
		self.assertTrue({"People", "Help"}.isdisjoint(empty))

	def test_a_check_in_volunteer_keeps_ministries_and_people(self):
		user = self.make_user("check_in")

		empty = get_empty_sidebars(user)

		self.assertTrue({"Ministries", "People", "Help"}.isdisjoint(empty))
		self.assertIn("Communications", empty)

	def test_settings_shows_only_to_the_roles_of_its_workspace(self):
		"""Church Staff read the lists of choices and change none, so Settings is no use to them."""
		staff = self.make_user("staff", roles=("Church Staff", "Inbox User"))
		treasurer = self.make_user("treasurer", roles=("Church Staff", "Church Finance", "Inbox User"))

		self.assertIn("Settings", get_empty_sidebars(staff))
		self.assertNotIn("Settings", get_empty_sidebars(treasurer))

	def test_a_church_manager_hides_nothing(self):
		user = self.make_user("manager", roles=("Church Manager", "Workspace Manager"))

		self.assertEqual(get_empty_sidebars(user), set())
		sync_user_dock(user)
		self.assertEqual(dock_flags(user), {})

	def test_syncing_hides_the_empty_entries_in_the_users_own_layer(self):
		user = self.make_user("follow_up")

		sync_user_dock(user)

		flags = dock_flags(user)
		self.assertEqual({entry for entry, hidden in flags.items() if hidden}, get_empty_sidebars(user))
		self.assertEqual(flags["People"], 0)
		self.assertEqual(dock_flags().get("Summary", 0), 0, "the site's layer is not touched")

	def test_a_new_role_shows_the_entry_again(self):
		user = self.make_user("follow_up")
		sync_user_dock(user)

		doc = frappe.get_doc("User", user)
		doc.append("roles", {"role": "Church Staff"})
		doc.save(ignore_permissions=True)
		sync_user_on_roles_change(doc)

		self.assertEqual(dock_flags(user)["Communications"], 0)
		self.assertEqual(dock_flags(user)["Summary"], 0)

	def test_the_dock_syncs_only_when_the_roles_change(self):
		user = self.make_user("follow_up")
		doc = frappe.get_doc("User", user)

		with patch.object(user_dock, "sync_user_dock") as sync:
			doc.save(ignore_permissions=True)
			self.assertFalse(sync.called)

			doc.append("roles", {"role": "Church Staff"})
			doc.save(ignore_permissions=True)
			sync.assert_called_once_with(user)

	def test_users_with_the_same_roles_share_one_check(self):
		first, second = (
			self.make_user("follow_up"),
			ensure_user("_test_dock_follow_up2@example.com", "follow_up2", roles=NARROW_ROLES["follow_up"]),
		)
		by_roles = {}

		self.assertEqual(get_empty_sidebars(first, by_roles), get_empty_sidebars(second, by_roles))
		self.assertEqual(len(by_roles), 1)

	def test_an_entry_the_user_hid_by_hand_stays_hidden(self):
		user = self.make_user("follow_up")
		sync_user_dock(user)
		dock = frappe.get_doc("Dock", {"app": "churchit", "standard": 0, "user": user})
		next(row for row in dock.items if row.link_to == "Help").hidden = 1
		dock.save(ignore_permissions=True)

		doc = frappe.get_doc("User", user)
		doc.append("roles", {"role": "Church Staff"})
		doc.save(ignore_permissions=True)
		sync_user_on_roles_change(doc)

		self.assertEqual(dock_flags(user)["Help"], 1)

	def test_a_module_that_church_features_hid_stays_hidden(self):
		user = self.make_user("follow_up")
		sync_user_dock(user)
		features = frappe.get_single("Cit Features")
		features.enable_communications = 0
		features.save()

		doc = frappe.get_doc("User", user)
		doc.append("roles", {"role": "Church Staff"})
		doc.save(ignore_permissions=True)
		sync_user_on_roles_change(doc)

		self.assertEqual(dock_flags(user)["Communications"], 1)
		self.assertEqual(dock_flags(user)["Summary"], 0)

	def test_every_user_patch_runs_twice_without_change(self):
		user = self.make_user("check_in")

		sync_every_user()
		first = dock_flags(user)
		sync_every_user()

		self.assertEqual(dock_flags(user), first)
		self.assertEqual({entry for entry, hidden in first.items() if hidden}, get_empty_sidebars(user))
