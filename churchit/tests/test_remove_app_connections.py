# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The patch that cleans up after the connections with other IBTools apps."""

from unittest.mock import patch

import frappe
from frappe.utils import add_to_date, now_datetime
from frappe.utils.password import get_decrypted_password, set_encrypted_password

from churchit.patches.v2_0.remove_app_connections import CARD_COLUMNS, DOCTYPES, execute
from churchit.tests.helpers import RollbackEachTest, make_person

CLIENT = "OAuth Client"
TOKEN = "OAuth Bearer Token"
CODE = "OAuth Authorization Code"
CARD = "Cit Connection Card"


class TestRemoveAppConnections(RollbackEachTest):
	def run_patch(self) -> list[str]:
		"""Run the patch, and return its drops. They commit, so the test only collects them."""
		with patch.object(frappe.db, "sql_ddl") as sql_ddl:
			execute()
		return [call.args[0] for call in sql_ddl.call_args_list]

	def make_client(self, app_name: str, scopes: str) -> str:
		uri = "https://app.example.org/callback"
		values = {"app_name": app_name, "scopes": scopes, "redirect_uris": uri, "default_redirect_uri": uri}
		return frappe.get_doc({"doctype": CLIENT, **values}).insert(ignore_permissions=True).name

	def make_access(self, client: str, scopes: str) -> tuple[str, str]:
		"""An active token and a valid code of *client*, as Frappe stores them at a sign-in: their names."""
		key = frappe.generate_hash(length=30)
		access = {"client": client, "user": "Administrator", "scopes": scopes}
		access["expiration_time"] = add_to_date(now_datetime(), hours=1)
		token = {"access_token": key, "refresh_token": f"{key}r", "expires_in": 3600, "status": "Active"}
		code = {"authorization_code": f"{key}c", "validity": "Valid"}
		return tuple(
			frappe.get_doc({"doctype": doctype, **access, **values}).insert(ignore_permissions=True).name
			for doctype, values in ((TOKEN, token), (CODE, code))
		)

	def test_no_token_of_a_connected_app_is_left(self):
		"""Such a token would open the whole API, because nothing limits it any more."""
		for scopes in ("ibt.member", "ibt.member ibt.church", "openid IBT.Church"):
			client = self.make_client("_Test Connected App", scopes)
			token, code = self.make_access(client, scopes)
			other_token, _other_code = self.make_access(client, "openid")

			self.run_patch()

			with self.subTest(scopes):
				self.assertFalse(frappe.db.exists(CLIENT, client))
				self.assertFalse(frappe.db.exists("OAuth Client Role", {"parent": client}))
				self.assertFalse(frappe.db.exists(TOKEN, {"name": ("in", (token, other_token))}))
				self.assertFalse(frappe.db.exists(CODE, code))

	def test_a_token_goes_when_its_app_has_the_scope_no_more(self):
		client = self.make_client("_Test Changed App", "openid")
		token, code = self.make_access(client, "ibt.church")

		self.run_patch()

		self.assertFalse(frappe.db.exists(TOKEN, token))
		self.assertFalse(frappe.db.exists(CODE, code))
		self.assertTrue(frappe.db.exists(CLIENT, client))

	def test_other_apps_keep_their_sign_in(self):
		for scopes in ("all openid", "ibtmember", "x.ibt.member"):
			client = self.make_client("_Test Other App", scopes)
			token, code = self.make_access(client, scopes)

			self.run_patch()

			with self.subTest(scopes):
				self.assertTrue(frappe.db.exists("OAuth Client Role", {"parent": client}))
				self.assertTrue(frappe.db.exists(TOKEN, token))
				self.assertTrue(frappe.db.exists(CODE, code))

	def test_the_tables_the_columns_the_keys_and_the_switch_go(self):
		for doctype in DOCTYPES:
			set_encrypted_password(doctype, "_test_connected", "_test key", "site_key")
		set_encrypted_password("User", "_test_connected", "_test key", "site_key")
		switch = {"doctype": "Cit People Settings", "field": "allow_connected_sites"}
		frappe.db.set_single_value("Cit People Settings", "allow_connected_sites", 1)
		self.assertTrue(frappe.db.count("Singles", switch))

		drops = self.run_patch()

		card_columns, *tables = drops
		self.assertTrue(card_columns.startswith(f"alter table `tab{CARD}` drop column if exists"))
		for column in CARD_COLUMNS:
			self.assertIn(f"drop column if exists `{column}`", card_columns)
			self.assertFalse(frappe.get_meta(CARD).has_field(column))
		self.assertEqual(tables, [f"drop table if exists `tab{doctype}`" for doctype in DOCTYPES])
		for doctype in DOCTYPES:
			self.assertIsNone(
				get_decrypted_password(doctype, "_test_connected", "site_key", raise_exception=False)
			)
		self.assertEqual(get_decrypted_password("User", "_test_connected", "site_key"), "_test key")
		self.assertFalse(frappe.db.count("Singles", switch))

	def test_an_emptied_card_goes_and_its_follow_up_stays(self):
		cards = [
			frappe.get_doc({"doctype": CARD, "first_name": "_Test Taken", "last_name": last_name})
			.insert(ignore_permissions=True)
			.name
			for last_name in ("Back", "Kept")
		]
		withdrawn, kept = cards
		workflow = frappe.get_doc(
			{
				"doctype": "Cit Follow-up Workflow",
				"workflow_name": "_Test Emptied",
				"steps": [{"step": "Call"}],
			}
		).insert(ignore_permissions=True)
		follow_ups = {
			card: frappe.get_doc(
				{
					"doctype": "Cit Follow-up Card",
					"workflow": workflow.name,
					"person": make_person("_Test Emptied", last_name).name,
					"source_type": CARD,
					"source_name": card,
				}
			)
			.insert(ignore_permissions=True)
			.name
			for card, last_name in zip(cards, ("Back", "Kept"), strict=True)
		}
		frappe.db.set_value(CARD, withdrawn, "status", "Withdrawn")

		self.run_patch()

		self.assertFalse(frappe.db.exists(CARD, withdrawn))
		self.assertFalse(frappe.db.exists("Deleted Document", {"deleted_name": withdrawn}))
		self.assertTrue(frappe.db.exists(CARD, kept))
		sources = {
			card: frappe.db.get_value("Cit Follow-up Card", name, ["source_type", "source_name"])
			for card, name in follow_ups.items()
		}
		self.assertEqual(sources, {withdrawn: (None, None), kept: (CARD, kept)})

	def test_it_runs_twice_and_on_a_site_that_never_had_the_connections(self):
		self.run_patch()
		self.run_patch()
