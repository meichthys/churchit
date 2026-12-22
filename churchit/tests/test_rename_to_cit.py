# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The rename to "Cit " moves what Frappe's rename leaves behind, refuses an unsafe start and can run again.

The patches run on a renamed site here, so each test puts back one piece of the old state and checks that
the helper moves it.
"""

import json
from unittest.mock import patch

import frappe
from frappe.core.doctype.translation.translation import clear_user_translation_cache
from frappe.custom.doctype.property_setter.property_setter import make_property_setter
from frappe.modules.patch_handler import update_patch_log
from frappe.tests.utils import FrappeTestCase
from frappe.utils import now_datetime
from frappe.utils.password import get_decrypted_password, set_encrypted_password

from churchit.cit_operations.doctype.cit_task.cit_task import DUE_NOTIFICATION, create_due_notification
from churchit.cit_website.pages import sync_page_switches
from churchit.patches.v2_0 import finish_rename_to_cit, rename_to_cit, renamed_doctypes, stored_names
from churchit.patches.v2_0.released_patches import LAST_RELEASE, PATCHES
from churchit.patches.v2_0.rename_map import DOCTYPES, RECORDS
from churchit.patches.v2_0.saved_views import ViewRenamer, rename_saved_views
from churchit.patches.v2_0.starter_text import NOTIFICATION_TEXT, STARTER_TEXT
from churchit.tests.helpers import RollbackEachTest, ensure

OLD_SINGLE = "Test Cit Rename Old"
NEW_SINGLE = "Test Cit Rename New"


def add_patch_logs(patches):
	for patch_name in patches:
		if not frappe.db.exists("Patch Log", {"patch": patch_name}):
			update_patch_log(patch_name)


def delete_test_search_rows():
	frappe.db.sql("delete from `__global_search` where name like %s", "\\_Test Rename%")


def delete_rename_error_logs():
	# Error Log is a MyISAM table, so a rollback keeps its rows.
	frappe.db.delete("Error Log", {"method": ("like", "Churchit rename:%_Test Rename%")})
	frappe.db.delete("Error Log", {"method": f"Churchit rename: skipped patch {PATCHES[-1]}"})


def put_back_old_module(name: str):
	"""A Module Def row as an earlier release left it, made without its hooks (they need modules.txt)."""
	frappe.get_doc(
		{"doctype": "Module Def", "module_name": name, "app_name": "churchit", "custom": 1}
	).db_insert()


def put_back_other_app_doctype(name: str):
	"""A DocType row of another app with an old churchit name, as Frappe Learning ships Function."""
	frappe.get_doc({"doctype": "DocType", "name": name, "module": "Core", "custom": 0}).db_insert()


def report_the_rename_made():
	"""(old name, new name, its doctype) of the first Report that the rename renames."""
	old, new = next(iter(RECORDS["Report"].items()))
	return old, new, frappe.db.get_value("Report", new, "ref_doctype")


class TestUpgradeCheck(RollbackEachTest):
	def setUp(self):
		super().setUp()
		delete_rename_error_logs()
		put_back_old_module("Church People")

	def tearDown(self):
		super().tearDown()
		delete_rename_error_logs()

	def test_a_site_without_the_old_modules_passes_without_the_released_patches(self):
		frappe.db.delete("Module Def", {"name": "Church People"})
		frappe.db.delete("Patch Log", {"patch": ("in", PATCHES)})

		rename_to_cit.refuse_a_site_behind_the_last_release()

	def test_a_site_that_missed_a_released_patch_is_refused(self):
		add_patch_logs(PATCHES[:-1])
		frappe.db.delete("Patch Log", {"patch": PATCHES[-1]})

		with self.assertRaises(frappe.ValidationError) as refusal:
			rename_to_cit.refuse_a_site_behind_the_last_release()

		self.assertIn("last release before the Cit rename", str(refusal.exception))
		self.assertIn(LAST_RELEASE["commit"], str(refusal.exception))
		self.assertIn(PATCHES[-1], str(refusal.exception))

	def test_a_site_on_the_last_release_passes(self):
		add_patch_logs(PATCHES)

		rename_to_cit.refuse_a_site_behind_the_last_release()

	def test_a_patch_that_migrate_only_skipped_passes_and_is_logged(self):
		add_patch_logs(PATCHES)
		frappe.db.delete("Patch Log", {"patch": PATCHES[-1]})
		update_patch_log(PATCHES[-1], skipped=True)

		rename_to_cit.refuse_a_site_behind_the_last_release()

		self.assertTrue(
			frappe.db.exists("Error Log", {"method": f"Churchit rename: skipped patch {PATCHES[-1]}"})
		)


class TestRenamedSingle(RollbackEachTest):
	"""A Single's rows carry its own name as their parent, and its passwords its own name as their record."""

	def setUp(self):
		super().setUp()
		frappe.get_doc(
			{
				"doctype": "DocType",
				"name": OLD_SINGLE,
				"module": "Custom",
				"custom": 1,
				"issingle": 1,
				"fields": [
					{"fieldname": "rows", "fieldtype": "Table", "options": "Has Role", "label": "Rows"},
					{"fieldname": "secret", "fieldtype": "Password", "label": "Secret"},
				],
				"permissions": [{"role": "System Manager", "read": 1, "write": 1}],
			}
		).insert()
		single = frappe.get_single(OLD_SINGLE)
		single.append("rows", {"role": "Guest"})
		single.secret = "s3cret"
		single.save()

	def test_a_renamed_single_keeps_its_rows_and_its_password(self):
		with rename_to_cit.patch_mode():
			frappe.rename_doc(
				"DocType", OLD_SINGLE, NEW_SINGLE, force=True, show_alert=False, rebuild_search=False
			)
			renamed_doctypes.finish_renamed_doctype(OLD_SINGLE, NEW_SINGLE)
			renamed_doctypes.finish_renamed_doctype(OLD_SINGLE, NEW_SINGLE)

		frappe.clear_document_cache(NEW_SINGLE, NEW_SINGLE)
		single = frappe.get_single(NEW_SINGLE)
		self.assertEqual([row.role for row in single.rows], ["Guest"])
		self.assertEqual(single.get_password("secret"), "s3cret")


class TestModules(RollbackEachTest):
	def test_an_old_module_merges_into_the_new_one_with_its_links_and_blocks(self):
		put_back_old_module("Church Prayers")
		report = frappe.get_doc(
			{
				"doctype": "Report",
				"report_name": "_Test Rename Prayers",
				"ref_doctype": "Cit Prayer Request",
				"report_type": "Report Builder",
				"is_standard": "No",
				"module": "Church Prayers",
			}
		).insert()
		profile = frappe.get_doc(
			{
				"doctype": "Module Profile",
				"module_profile_name": "_Test Rename Profile",
				"block_modules": [{"module": "Church Prayers"}],
			}
		).insert()

		with rename_to_cit.patch_mode():
			rename_to_cit.merge_modules()

		self.assertFalse(frappe.db.exists("Module Def", "Church Prayers"))
		self.assertEqual(frappe.db.get_value("Report", report.name, "module"), "Cit Prayers")
		self.assertEqual(
			[row.module for row in frappe.get_doc("Module Profile", profile.name).block_modules],
			["Cit Prayers"],
		)
		self.assertEqual(frappe.local.module_app.get("cit_prayers"), "churchit")


class TestViewRenamer(FrappeTestCase):
	def setUp(self):
		self.renamer = ViewRenamer({("ToDo", "reference_type"): DOCTYPES, ("DocType", "name"): DOCTYPES})

	def test_a_report_names_the_new_doctypes_and_fields(self):
		settings = {
			"filters": [
				["Life Event", "event_type", "=", "Baptism"],
				["Function", "function_name", "is", "set", False],
			],
			"fields": [["name", "Person"], ["email_address", "Email Address"], ["function_name", "Function"]],
			"order_by": "`tabFunction`.`function_name` asc",
			"column_widths": {"function_name": 200, "Email Address:email_address": 180},
			"group_by": {"group_by": "`tabPerson`.`family`", "aggregate_function": "count"},
		}

		self.assertEqual(
			self.renamer.settings(settings, "Cit Event"),
			{
				"filters": [
					["Cit Life Event", "event_type", "=", "Baptism"],
					["Cit Event", "event_name", "is", "set", False],
				],
				"fields": [
					["name", "Cit Person"],
					["email_address", "Cit Email Address"],
					["event_name", "Cit Event"],
				],
				"order_by": "`tabCit Event`.`event_name` asc",
				"column_widths": {"event_name": 200, "Cit Email Address:email_address": 180},
				"group_by": {"group_by": "`tabCit Person`.`family`", "aggregate_function": "count"},
			},
		)

	def test_only_a_field_that_holds_doctype_names_has_its_value_renamed(self):
		filters = [
			["ToDo", "reference_type", "=", "Church Task"],
			["DocType", "name", "in", ["Person", "Family"]],
			["Church Email", "send_to", "=", "Group"],
			["ToDo", "reference_type", "=", "Cit Church Email"],
		]

		self.assertEqual(
			self.renamer.filters(filters, None),
			[
				["ToDo", "reference_type", "=", "Cit Task"],
				["DocType", "name", "in", ["Cit Person", "Cit Family"]],
				["Cit Email", "send_to", "=", "Group"],
				["ToDo", "reference_type", "=", "Cit Email"],
			],
		)
		self.assertEqual(
			self.renamer.filters({"reference_type": ["in", ["Person"]]}, "ToDo"),
			{"reference_type": ["in", ["Cit Person"]]},
		)

	def test_the_filters_of_a_report_keep_their_names(self):
		# A card or emailed report of a script report has no doctype to rename fields by.
		self.assertEqual(self.renamer.filters({"function": "FUNC-0001"}, None), {"function": "FUNC-0001"})

	def test_a_second_pass_changes_nothing(self):
		settings = {
			"List": {
				"filters": [["Function", "function_name", "like", "%Picnic%"]],
				"sort_by": "function_name",
			},
			"Report": {
				"fields": ["`tabFunction`.`function_name`"],
				"order_by": "Function.function_name desc",
			},
		}
		once = self.renamer.settings(settings, "Cit Event")

		self.assertEqual(once["List"]["sort_by"], "event_name")
		self.assertEqual(
			once["Report"],
			{"fields": ["`tabCit Event`.`event_name`"], "order_by": "Cit Event.event_name desc"},
		)
		self.assertEqual(self.renamer.settings(once, "Cit Event"), once)


class TestSavedViewsInTheDatabase(RollbackEachTest):
	def test_reports_user_settings_and_cards_are_renamed(self):
		report = frappe.get_doc(
			{
				"doctype": "Report",
				"report_name": "_Test Rename Women",
				"ref_doctype": "Cit Person",
				"report_type": "Report Builder",
				"is_standard": "No",
				"json": json.dumps(
					{
						"filters": [["Email Address", "email_address", "is", "set"]],
						"fields": [["name", "Person"]],
					}
				),
			}
		).insert()
		frappe.db.sql(
			"insert into `__UserSettings` (`user`, `doctype`, `data`) values (%s, %s, %s)",
			("_test_rename@example.com", "Cit Event", json.dumps({"List": {"sort_by": "function_name"}})),
		)
		card = frappe.get_doc(
			{
				"doctype": "Number Card",
				"label": "_Test Rename Card",
				"type": "Document Type",
				"document_type": "Cit Person",
				"function": "Count",
			}
		).insert()
		frappe.db.set_value(
			"Number Card",
			card.name,
			"filters_json",
			json.dumps([["Life Event", "event_type", "=", "Baptism", False]]),
		)

		rename_saved_views()
		rename_saved_views()

		self.assertEqual(
			json.loads(frappe.db.get_value("Report", report.name, "json")),
			{
				"filters": [["Cit Email Address", "email_address", "is", "set"]],
				"fields": [["name", "Cit Person"]],
			},
		)
		settings = frappe.db.sql(
			"select data from `__UserSettings` where `user`=%s", "_test_rename@example.com"
		)[0][0]
		self.assertEqual(json.loads(settings), {"List": {"sort_by": "event_name"}})
		self.assertEqual(
			json.loads(frappe.db.get_value("Number Card", card.name, "filters_json")),
			[["Cit Life Event", "event_type", "=", "Baptism", False]],
		)

	def test_a_script_report_saved_with_save_as_names_the_new_doctypes_and_keys(self):
		_old, reference, doctype = report_the_rename_made()
		link = {"fieldname": "function", "fieldtype": "Link", "options": "Function", "label": "Event"}
		count = {"fieldname": "attendance_count", "fieldtype": "Int", "label": "Attendance Count"}
		picked = {
			"fieldname": "function_name-function",
			"fieldtype": "Data",
			"doctype": "Function",
			"link_field": {"fieldname": "function", "names": []},
		}
		report = frappe.get_doc(
			{
				"doctype": "Report",
				"report_name": "_Test Rename Saved Copy",
				"ref_doctype": doctype,
				"report_type": "Custom Report",
				"is_standard": "No",
				"reference_report": reference,
				"json": json.dumps({"columns": [link, count, picked], "filters": {"function": "EVT-1"}}),
			}
		).insert()

		rename_saved_views()
		rename_saved_views()

		self.assertEqual(
			json.loads(frappe.db.get_value("Report", report.name, "json")),
			{
				"columns": [
					{**link, "fieldname": "event", "options": "Cit Event"},
					count,
					{
						**picked,
						"fieldname": "event_name-function",
						"doctype": "Cit Event",
						"link_field": {"fieldname": "event", "names": []},
					},
				],
				"filters": {"event": "EVT-1"},
			},
		)

	def test_what_is_kept_for_a_report_follows_its_renamed_keys(self):
		copy = frappe.get_doc(
			{
				"doctype": "Report",
				"report_name": "_Test Rename Sign-Up Items",
				"ref_doctype": frappe.db.get_value("Report", "Event Sign-Up Items", "ref_doctype"),
				"report_type": "Custom Report",
				"is_standard": "No",
				"reference_report": "Event Sign-Up Items",
				"json": json.dumps(
					{
						"columns": [{"fieldname": "function_display", "id": "function_display"}, "item"],
						"filters": {"function": "EVT-1", "item": "Lunch"},
					}
				),
			}
		).insert()
		views = {
			"Number Card": {
				"type": "Report",
				"report_name": "Attendance Count",
				"report_field": "times_attended",
				"filters_json": json.dumps({"function_type": "Baptism"}),
				"dynamic_filters_json": json.dumps({"to_date": "frappe.datetime.now_date()"}),
			},
			"Dashboard Chart": {
				"chart_type": "Report",
				"report_name": "Event Attendance by Type",
				"x_field": "function",
				"filters_json": json.dumps({"group": "GRP-1"}),
			},
			"Auto Email Report": {"report": copy.name, "filters": json.dumps({"function": "EVT-1"})},
		}
		for doctype, values in views.items():
			frappe.get_doc({"doctype": doctype, "name": f"_Test Rename {doctype}", **values}).db_insert()
		frappe.db.sql(
			"insert into `__UserSettings` (`user`, `doctype`, `data`) values (%s, %s, %s)",
			(
				"_test_rename@example.com",
				"Event Registrations",
				json.dumps({"filters": {"function": "EVT-1"}, "column_widths": {"function": 150}}),
			),
		)

		rename_saved_views()
		rename_saved_views()

		def value(doctype, field):
			return frappe.db.get_value(doctype, f"_Test Rename {doctype}", field)

		self.assertEqual(
			json.loads(frappe.db.get_value("Report", copy.name, "json")),
			{
				"columns": [{"fieldname": "event_display", "id": "event_display"}, "item"],
				"filters": {"event": "EVT-1", "item": "Lunch"},
			},
		)
		self.assertEqual(json.loads(value("Number Card", "filters_json")), {"event_type": "Baptism"})
		self.assertEqual(value("Number Card", "report_field"), "times_attended")
		self.assertEqual(
			value("Number Card", "dynamic_filters_json"), views["Number Card"]["dynamic_filters_json"]
		)
		self.assertEqual(value("Dashboard Chart", "x_field"), "event")
		self.assertEqual(json.loads(value("Auto Email Report", "filters")), {"event": "EVT-1"})
		settings = frappe.db.sql(
			"select data from `__UserSettings` where `user`=%s", "_test_rename@example.com"
		)[0][0]
		self.assertEqual(
			json.loads(settings), {"filters": {"event": "EVT-1"}, "column_widths": {"event": 150}}
		)


class TestStoredNames(RollbackEachTest):
	def test_desk_links_follow_the_new_routes(self):
		role = frappe.get_doc(
			{"doctype": "Role", "role_name": "_Test Rename Role", "home_page": "/app/person-note/view/report"}
		).insert()
		other = frappe.get_doc(
			{"doctype": "Role", "role_name": "_Test Rename Other", "home_page": "/desk/personal-page"}
		).insert()

		stored_names.rename_stored_names()

		self.assertEqual(
			frappe.db.get_value("Role", role.name, "home_page"), "/app/cit-person-note/view/report"
		)
		self.assertEqual(frappe.db.get_value("Role", other.name, "home_page"), "/desk/personal-page")

	def test_doctype_names_kept_as_data_are_renamed(self):
		fund = ensure("Cit Fund", {"fund": "_Test Rename Fund"})
		mapping = frappe.get_doc(
			{
				"doctype": "Cit GL Account Mapping",
				"mapping_for": "Cit Fund",
				"record": fund,
				"account": "4000",
			}
		).insert()
		frappe.db.set_value("Cit GL Account Mapping", mapping.name, "mapping_for", "Fund")
		report = frappe.get_doc(
			{
				"doctype": "Report",
				"report_name": "_Test Rename Query",
				"ref_doctype": "Cit Person",
				"report_type": "Query Report",
				"is_standard": "No",
				"query": "select name from `tabCit Person`",
				"columns": [
					{"label": "Family", "fieldtype": "Link", "fieldname": "family", "options": "Cit Family"}
				],
			}
		).insert()
		frappe.db.set_value("Report Column", report.columns[0].name, "options", "Family")
		setter = make_property_setter(
			"Cit Person",
			"family",
			"link_filters",
			json.dumps([["Family", "family_name", "is", "set"]]),
			"JSON",
		)
		frappe.db.set_value(
			"Property Setter", setter.name, "value", json.dumps([["Family", "family_name", "is", "set"]])
		)

		stored_names.rename_stored_names()

		self.assertEqual(
			frappe.db.get_value("Cit GL Account Mapping", mapping.name, "mapping_for"), "Cit Fund"
		)
		self.assertEqual(
			frappe.db.get_value("Report Column", report.columns[0].name, "options"), "Cit Family"
		)
		self.assertEqual(
			json.loads(frappe.db.get_value("Property Setter", setter.name, "value")),
			[["Cit Family", "family_name", "is", "set"]],
		)

	def test_fieldnames_kept_as_text_are_renamed_on_the_doctypes_that_have_them(self):
		# Rows without their hooks: only the text matters here, and a Custom Field would add a column.
		frappe.db.delete("List View Settings", {"name": "Cit Bulletin"})
		rows = {
			"Dashboard Chart": {
				"chart_name": "_Test Rename Chart",
				"chart_type": "Group By",
				"document_type": "Cit Bulletin",
				"based_on": "function_date",
				"group_by_based_on": "function",
			},
			"Calendar View": {
				"reference_doctype": "Cit Bulletin",
				"subject_field": "function_name",
				"start_date_field": "function_date",
			},
			"Notification": {
				"document_type": "Cit Bulletin",
				"event": "Days Before",
				"date_changed": "function_date",
			},
			"List Filter": {"reference_doctype": "Cit Bulletin", "sort_field": "function_date"},
			"List View Settings": {"fields": json.dumps([{"fieldname": "function_name"}])},
			"Property Setter": {
				"doctype_or_field": "DocType",
				"doc_type": "Cit Bulletin",
				"property": "search_fields",
				"value": "function, function_name, title",
			},
			"Custom Field": {
				"dt": "Cit Bulletin",
				"fieldname": "_test_rename_note",
				"fieldtype": "Data",
				"depends_on": "eval:doc.function && !doc.show_upcoming_functions",
			},
		}
		names = {"List View Settings": "Cit Bulletin"}
		for doctype, values in rows.items():
			name = names.get(doctype, f"_Test Rename {doctype}")
			frappe.get_doc({"doctype": doctype, "name": name, **values}).db_insert()
		other_app = frappe.get_doc(
			{
				"doctype": "Custom Field",
				"name": "_Test Rename Number Card Field",
				"dt": "Number Card",
				"fieldname": "_test_rename_sum_note",
				"depends_on": "eval:doc.function == 'Sum'",
			}
		)
		other_app.db_insert()

		stored_names.rename_stored_names()
		stored_names.rename_stored_names()

		def value(doctype, field):
			return frappe.db.get_value(doctype, names.get(doctype, f"_Test Rename {doctype}"), field)

		self.assertEqual(value("Dashboard Chart", "based_on"), "event_date")
		self.assertEqual(value("Dashboard Chart", "group_by_based_on"), "event")
		self.assertEqual(value("Calendar View", "subject_field"), "event_name")
		self.assertEqual(value("Calendar View", "start_date_field"), "event_date")
		self.assertEqual(value("Notification", "date_changed"), "event_date")
		self.assertEqual(value("List Filter", "sort_field"), "event_date")
		self.assertEqual(json.loads(value("List View Settings", "fields")), [{"fieldname": "event_name"}])
		self.assertEqual(value("Property Setter", "value"), "event, event_name, title")
		self.assertEqual(value("Custom Field", "depends_on"), "eval:doc.event && !doc.show_upcoming_events")
		self.assertEqual(
			frappe.db.get_value("Custom Field", other_app.name, "depends_on"), "eval:doc.function == 'Sum'"
		)

	def test_a_fetch_follows_the_renamed_link_and_the_renamed_field_it_reads(self):
		fields = {
			"_Test Rename Collection Fetch": ("Cit Collection", "Data", None, "function.function_name"),
			"_Test Rename Person Link": ("Cit Person", "Link", "Cit Event", None),
			"_Test Rename Person Fetch": ("Cit Person", "Data", None, "_test_rename_event.function_name"),
		}
		fieldnames = {"_Test Rename Person Link": "_test_rename_event"}
		for name, (doctype, fieldtype, options, fetch_from) in fields.items():
			frappe.get_doc(
				{
					"doctype": "Custom Field",
					"name": name,
					"dt": doctype,
					"fieldname": fieldnames.get(name, frappe.scrub(name)),
					"fieldtype": fieldtype,
					"options": options,
					"fetch_from": fetch_from,
				}
			).db_insert()
		frappe.get_doc(
			{
				"doctype": "Property Setter",
				"name": "_Test Rename Fetch Setter",
				"doctype_or_field": "DocField",
				"doc_type": "Cit Bulletin",
				"field_name": "event_name",
				"property": "fetch_from",
				"value": "function.function_name",
			}
		).db_insert()

		stored_names.rename_stored_names()
		stored_names.rename_stored_names()

		def fetch_from(doctype, name, field="fetch_from"):
			return frappe.db.get_value(doctype, name, field)

		self.assertEqual(fetch_from("Custom Field", "_Test Rename Collection Fetch"), "event.event_name")
		self.assertEqual(
			fetch_from("Custom Field", "_Test Rename Person Fetch"), "_test_rename_event.event_name"
		)
		self.assertEqual(
			fetch_from("Property Setter", "_Test Rename Fetch Setter", "value"), "event.event_name"
		)

	def test_a_translation_of_an_old_name_gets_a_copy_for_the_new_name(self):
		self.addCleanup(clear_user_translation_cache, "en")
		old = frappe.get_doc(
			{"doctype": "Translation", "language": "en", "source_text": "Person", "translated_text": "Member"}
		).insert()

		stored_names.rename_stored_names()
		stored_names.rename_stored_names()

		self.assertEqual(
			frappe.get_all(
				"Translation",
				filters={"language": "en", "source_text": "Cit Person"},
				pluck="translated_text",
			),
			["Member"],
		)
		self.assertEqual(frappe.db.get_value("Translation", old.name, "source_text"), "Person")


class TestRenamedDoctypeData(RollbackEachTest):
	"""Frappe keys some data by the doctype name in tables that no Link field points at."""

	def test_list_settings_follow_the_doctype_and_newer_ones_win(self):
		rows = (
			("_test_a@example.com", "Person", "{}"),
			("_test_b@example.com", "Person", "{}"),
			("_test_b@example.com", "Cit Person", '{"new": 1}'),
		)
		for row in rows:
			frappe.db.sql("insert into `__UserSettings` (`user`, `doctype`, `data`) values (%s, %s, %s)", row)

		renamed_doctypes.move_list_settings("Person", "Cit Person")

		saved = frappe.db.sql(
			"select `user`, doctype, data from `__UserSettings` where `user` like %s order by `user`",
			"_test_%",
		)
		self.assertEqual(
			saved,
			(
				("_test_a@example.com", "Cit Person", "{}"),
				("_test_b@example.com", "Cit Person", '{"new": 1}'),
			),
		)

	def test_passwords_follow_the_doctype(self):
		set_encrypted_password("Push Settings", "Push Settings", "vapid", "vapid_private_key")
		set_encrypted_password("Person", "_Test Rename Person", "pin", "custom_pin")

		renamed_doctypes.move_passwords("Push Settings", "Cit Push Settings", True)
		renamed_doctypes.move_passwords("Person", "Cit Person", False)

		self.assertEqual(
			get_decrypted_password("Cit Push Settings", "Cit Push Settings", "vapid_private_key"), "vapid"
		)
		self.assertEqual(get_decrypted_password("Cit Person", "_Test Rename Person", "custom_pin"), "pin")

	def test_search_rows_follow_the_doctype(self):
		# __global_search is a MyISAM table, so a rollback keeps its rows.
		delete_test_search_rows()
		self.addCleanup(delete_test_search_rows)
		for doctype, name in (
			("Person", "_Test Rename 1"),
			("Person", "_Test Rename 2"),
			("Cit Person", "_Test Rename 2"),
		):
			frappe.db.sql(
				"insert into `__global_search` (doctype, name, title, content) values (%s, %s, %s, %s)",
				(doctype, name, name, f"Full Name : {name}"),
			)

		renamed_doctypes.move_search_rows("Person", "Cit Person")

		rows = frappe.db.sql(
			"select doctype, name from `__global_search` where name like %s order by name", "_Test Rename%"
		)
		self.assertEqual(rows, (("Cit Person", "_Test Rename 1"), ("Cit Person", "_Test Rename 2")))

	def test_customizations_take_the_new_doctype_name(self):
		setter = make_property_setter("Cit Person", "nickname", "bold", "1", "Check")
		frappe.rename_doc(
			"Property Setter", setter.name, "Person-nickname-bold", force=True, show_alert=False
		)

		renamed_doctypes.rename_customizations("Person", "Cit Person")

		self.assertTrue(frappe.db.exists("Property Setter", "Cit Person-nickname-bold"))
		self.assertFalse(frappe.db.exists("Property Setter", "Person-nickname-bold"))

	def test_a_deleted_record_keeps_the_names_its_restore_needs(self):
		copy = {
			"doctype": "Function",
			"name": "_Test Rename Picnic",
			"function_name": "Picnic",
			"schedule": [{"doctype": "Function Schedule", "parenttype": "Function", "item_type": "Song"}],
		}

		def delete(data):
			return frappe.get_doc(
				{
					"doctype": "Deleted Document",
					"deleted_doctype": data["doctype"],
					"deleted_name": data["name"],
					"data": json.dumps(data),
				}
			).insert()

		deleted = delete(copy)
		other = delete({"doctype": "Person", "name": "_Test Rename"})

		# One copy a page: each page must find the next copy.
		with patch.object(renamed_doctypes, "DELETED_DOCUMENTS_PAGE", 1):
			renamed_doctypes.rename_deleted_documents()

		self.assertEqual(frappe.db.get_value("Deleted Document", other.name, "deleted_doctype"), "Cit Person")
		row = frappe.db.get_value("Deleted Document", deleted.name, ["deleted_doctype", "data"], as_dict=True)
		self.assertEqual(row.deleted_doctype, "Cit Event")
		self.assertEqual(
			json.loads(row.data),
			{
				"doctype": "Cit Event",
				"name": "_Test Rename Picnic",
				"event_name": "Picnic",
				"schedule": [
					{"doctype": "Cit Event Schedule", "parenttype": "Cit Event", "item_type": "Cit Song"}
				],
			},
		)


class TestFieldRenames(RollbackEachTest):
	def set_single_values(self, values):
		for field, value in values.items():
			frappe.db.delete("Singles", {"doctype": "Cit Bulletin Settings", "field": field})
			if value is not None:
				frappe.db.sql(
					"insert into tabSingles (doctype, field, value) values (%s, %s, %s)",
					("Cit Bulletin Settings", field, value),
				)

	def get_single_values(self):
		return dict(
			frappe.db.sql(
				"select field, value from tabSingles where doctype=%s and field in (%s, %s)",
				("Cit Bulletin Settings", "show_upcoming_functions", "show_upcoming_events"),
			)
		)

	def test_a_setting_moves_over_the_default_the_sync_filled_in(self):
		self.set_single_values({"show_upcoming_functions": "0", "show_upcoming_events": "1"})

		finish_rename_to_cit.rename_fields()

		self.assertEqual(self.get_single_values(), {"show_upcoming_events": "0"})

	def test_a_setting_changed_since_the_move_is_kept(self):
		self.set_single_values({"show_upcoming_functions": "1", "show_upcoming_events": "0"})

		finish_rename_to_cit.rename_fields()

		self.assertEqual(
			self.get_single_values(), {"show_upcoming_functions": "1", "show_upcoming_events": "0"}
		)

	def test_a_table_moves_its_rows(self):
		ministry = frappe.get_doc(
			{"doctype": "Cit Ministry", "ministry_name": "_Test Rename Ministry"}
		).insert()
		event = frappe.db.get_value("Cit Event", {}, "name")
		frappe.get_doc(
			{
				"doctype": "Cit Ministry Recurring Event",
				"name": "_test_rename_row",
				"parent": ministry.name,
				"parenttype": "Cit Ministry",
				"parentfield": "recurring_functions",
				"event": event,
			}
		).db_insert()

		finish_rename_to_cit.rename_fields()

		self.assertEqual(
			[row.event for row in frappe.get_doc("Cit Ministry", ministry.name).recurring_events], [event]
		)

	def test_a_field_the_sync_did_not_add_stops_the_update(self):
		with patch.object(finish_rename_to_cit, "FIELDS", {"Cit Bulletin": {"function": "_test_no_field"}}):
			with self.assertRaises(frappe.ValidationError) as refusal:
				finish_rename_to_cit.rename_fields()

		self.assertIn("_test_no_field", str(refusal.exception))


class TestStarterText(RollbackEachTest):
	PAIRS = STARTER_TEXT[("Web Page", "beliefs", "main_section_html")]

	def setUp(self):
		super().setUp()
		self.delete_error_logs()

	def tearDown(self):
		super().tearDown()
		self.delete_error_logs()

	def delete_error_logs(self):
		# Error Log is a MyISAM table, so a rollback keeps its rows.
		frappe.db.delete(
			"Error Log",
			{
				"reference_doctype": "Web Page",
				"reference_name": "beliefs",
				"method": ("like", "Churchit rename:%"),
			},
		)

	def old_text(self):
		"""The beliefs page as churchit wrote it before the rename."""
		text = frappe.db.get_value("Web Page", "beliefs", "main_section_html")
		for old, new in self.PAIRS:
			text = text.replace(new, old)
		return text

	def test_lines_are_replaced_only_where_they_are_whole_and_unchanged(self):
		pairs = (("a old", "a new"), ("b old", "b new"), ("c old", "c new"))

		text, found = finish_rename_to_cit.replace_lines("a old\r\nb new\nc old changed", pairs)

		self.assertEqual(text, "a new\r\nb new\nc old changed")
		self.assertEqual(found, {("a old", "a new"), ("b old", "b new")})

	def test_a_starter_page_gets_the_new_names_and_a_comment(self):
		new_text = frappe.db.get_value("Web Page", "beliefs", "main_section_html")
		frappe.db.set_value("Web Page", "beliefs", "main_section_html", self.old_text())

		finish_rename_to_cit.rewrite_starter_text()

		self.assertEqual(frappe.db.get_value("Web Page", "beliefs", "main_section_html"), new_text)
		self.assertTrue(
			frappe.db.exists(
				"Comment",
				{"reference_doctype": "Web Page", "reference_name": "beliefs", "comment_type": "Info"},
			)
		)
		self.assertFalse(
			frappe.db.exists("Error Log", {"reference_doctype": "Web Page", "reference_name": "beliefs"})
		)

	def test_a_line_the_church_changed_stays_and_is_logged(self):
		old_line = self.PAIRS[0][0]
		frappe.db.set_value(
			"Web Page", "beliefs", "main_section_html", self.old_text().replace(old_line, old_line + " ")
		)

		finish_rename_to_cit.rewrite_starter_text()

		self.assertIn(old_line + " ", frappe.db.get_value("Web Page", "beliefs", "main_section_html"))
		self.assertTrue(
			frappe.db.exists("Error Log", {"reference_doctype": "Web Page", "reference_name": "beliefs"})
		)

	def test_each_starter_record_with_the_old_lines_gets_the_lines_the_code_writes_now(self):
		# Each record holds what install wrote, so a new line that the code does not write is logged.
		logs = {"method": ("like", "Churchit rename:%"), "creation": (">=", now_datetime())}
		self.addCleanup(frappe.db.delete, "Error Log", logs)
		texts = {}
		for (doctype, key, field), pairs in STARTER_TEXT.items():
			name = finish_rename_to_cit.get_starter_name(doctype, key)
			self.assertTrue(name, f"Install made no {doctype} {key}")
			for row_doctype, row_name, fieldname, text in finish_rename_to_cit.get_texts(
				doctype, name, field
			):
				old_text, _found = finish_rename_to_cit.replace_lines(
					text or "", [(new, old) for old, new in pairs]
				)
				if old_text != (text or ""):
					frappe.db.set_value(row_doctype, row_name, fieldname, old_text)
					texts[(row_doctype, row_name, fieldname)] = text

		finish_rename_to_cit.rewrite_starter_text()

		self.assertEqual({key: frappe.db.get_value(*key) for key in texts}, texts)
		self.assertEqual(frappe.get_all("Error Log", filters=logs, pluck="method"), [])


class TestRenamedRoutesAndNames(RollbackEachTest):
	def test_the_portal_menu_and_a_page_switched_off_follow_the_renamed_route(self):
		self.addCleanup(frappe.clear_document_cache, "Cit Features", "Cit Features")
		menu = frappe.db.get_value("Portal Menu Item", {"parentfield": "menu", "route": "event-sign-up"})
		frappe.db.set_value("Portal Menu Item", menu, "route", "function-sign-up")
		custom = {"_test_rename_list": "/function-sign-up/list", "_test_rename_other": "/function-sign-ups"}
		for name, route in custom.items():
			frappe.get_doc(
				{
					"doctype": "Portal Menu Item",
					"name": name,
					"parent": "Portal Settings",
					"parenttype": "Portal Settings",
					"parentfield": "custom_menu",
					"title": name,
					"route": route,
				}
			).db_insert()
		switch = frappe.db.get_value("Cit Website Page Switch", {"route": "event-sign-up"})
		frappe.db.set_value(
			"Cit Website Page Switch",
			switch,
			{"route": "function-sign-up", "label": "Function Sign-Up", "enabled": 0},
		)

		finish_rename_to_cit.rename_routes()
		finish_rename_to_cit.rename_routes()
		sync_page_switches()

		self.assertEqual(frappe.db.get_value("Portal Menu Item", menu, "route"), "event-sign-up")
		self.assertEqual(
			frappe.db.get_value("Portal Menu Item", "_test_rename_list", "route"), "/event-sign-up/list"
		)
		self.assertEqual(
			frappe.db.get_value("Portal Menu Item", "_test_rename_other", "route"), "/function-sign-ups"
		)
		self.assertEqual(
			frappe.get_all(
				"Cit Website Page Switch",
				filters={"parent": "Cit Features", "route": ("like", "%sign-up")},
				fields=["route", "label", "enabled"],
			),
			[{"route": "event-sign-up", "label": "Event Sign-Up", "enabled": 0}],
		)

	def test_an_inserted_notification_takes_its_new_name_unless_the_new_name_is_taken(self):
		create_due_notification()
		frappe.rename_doc("Notification", DUE_NOTIFICATION, "Church Task Due", force=True, show_alert=False)

		finish_rename_to_cit.rename_starter_names()
		finish_rename_to_cit.rename_starter_names()

		self.assertTrue(frappe.db.exists("Notification", DUE_NOTIFICATION))
		self.assertFalse(frappe.db.exists("Notification", "Church Task Due"))

		copy = frappe.copy_doc(frappe.get_doc("Notification", DUE_NOTIFICATION))
		copy.name = "Church Task Due"
		copy.insert()

		finish_rename_to_cit.rename_starter_names()

		self.assertTrue(frappe.db.exists("Notification", DUE_NOTIFICATION))
		self.assertTrue(frappe.db.exists("Notification", "Church Task Due"))


class TestNotificationCopies(RollbackEachTest):
	"""A church duplicates a shipped Notification to turn it on, and the copy keeps churchit's old lines."""

	ORIGINAL = "Consent Renewal"
	COPY = "_Test Rename Consent Copy"

	def setUp(self):
		super().setUp()
		delete_rename_error_logs()

	def tearDown(self):
		super().tearDown()
		delete_rename_error_logs()

	def make_old_copy(self, change=lambda text: text):
		"""A copy of the original as the desk makes it, with the lines churchit wrote before the rename."""
		copy = frappe.copy_doc(frappe.get_doc("Notification", self.ORIGINAL), ignore_no_copy=False)
		copy.name = self.COPY
		for old, new in NOTIFICATION_TEXT[(self.ORIGINAL, "message")]:
			copy.message = copy.message.replace(new, old)
		for row in copy.recipients:
			for old, new in NOTIFICATION_TEXT[(self.ORIGINAL, "recipients.cc")]:
				row.cc = change((row.cc or "").replace(new, old))
		return copy.insert()

	def get_texts(self):
		copy = frappe.get_doc("Notification", self.COPY)
		return copy.message, [row.cc for row in copy.recipients if row.cc]

	def test_a_copy_of_a_shipped_notification_gets_the_new_names(self):
		original = frappe.get_doc("Notification", self.ORIGINAL)
		self.make_old_copy()

		finish_rename_to_cit.rewrite_notification_copies()
		finish_rename_to_cit.rewrite_notification_copies()

		self.assertEqual(
			self.get_texts(), (original.message, [row.cc for row in original.recipients if row.cc])
		)
		self.assertEqual(
			frappe.db.count(
				"Comment",
				{"reference_doctype": "Notification", "reference_name": self.COPY, "comment_type": "Info"},
			),
			1,
		)
		self.assertFalse(frappe.db.exists("Error Log", {"reference_name": self.COPY}))

	def test_a_line_the_church_changed_in_its_copy_stays_and_is_logged(self):
		self.make_old_copy(change=lambda cc: cc + " ")

		finish_rename_to_cit.rewrite_notification_copies()

		message, cc = self.get_texts()
		self.assertIn('frappe.db.get_value("Cit Person", doc.person', message)
		self.assertIn('frappe.db.get_value("Email Address"', cc[0])
		self.assertTrue(
			frappe.db.exists("Error Log", {"reference_doctype": "Notification", "reference_name": self.COPY})
		)


class TestRenameSafety(RollbackEachTest):
	def test_a_renamed_site_passes_the_end_check_and_renames_nothing_again(self):
		with rename_to_cit.patch_mode():
			rename_to_cit.rename_doctypes()
			rename_to_cit.rename_records()
			rename_to_cit.refuse_an_unfinished_rename()

		self.assertTrue(frappe.db.exists("DocType", "Cit Person"))

	def test_an_old_and_a_new_doctype_side_by_side_stop_the_rename(self):
		frappe.get_doc(
			{"doctype": "DocType", "name": "Person", "module": "Cit People", "custom": 0}
		).db_insert()

		with self.assertRaises(frappe.ValidationError) as refusal, rename_to_cit.patch_mode():
			rename_to_cit.rename_doctypes()

		self.assertIn("Cit Person", str(refusal.exception))

	def test_an_old_module_left_behind_stops_the_update(self):
		put_back_old_module("Church Help")

		with self.assertRaises(frappe.ValidationError) as refusal:
			rename_to_cit.refuse_an_unfinished_rename()

		self.assertIn("Church Help", str(refusal.exception))

	def test_a_renamed_record_is_named_back(self):
		old, new = next(iter(RECORDS["Number Card"].items()))
		frappe.rename_doc("Number Card", new, old, force=True, show_alert=False)

		with rename_to_cit.patch_mode():
			rename_to_cit.rename_records()

		self.assertTrue(frappe.db.exists("Number Card", new))
		self.assertFalse(frappe.db.exists("Number Card", old))

	def test_a_report_saved_from_a_renamed_report_follows_its_new_name(self):
		old, new, doctype = report_the_rename_made()
		with rename_to_cit.patch_mode():
			frappe.rename_doc("Report", new, old, force=True, show_alert=False)
		saved = frappe.get_doc(
			{
				"doctype": "Report",
				"report_name": "_Test Rename Saved Report",
				"ref_doctype": doctype,
				"report_type": "Custom Report",
				"is_standard": "No",
				"reference_report": old,
				"json": json.dumps({"columns": [], "filters": {}}),
			}
		).insert()

		with rename_to_cit.patch_mode():
			rename_to_cit.rename_records()

		self.assertEqual(frappe.db.get_value("Report", saved.name, "reference_report"), new)

	def test_an_old_table_stops_the_update_unless_another_app_owns_it(self):
		table_exists = frappe.db.table_exists

		def with_old_table(doctype, cached=True):
			return doctype == "Function" or table_exists(doctype, cached)

		with patch.object(frappe.db, "table_exists", side_effect=with_old_table):
			with self.assertRaises(frappe.ValidationError) as refusal:
				rename_to_cit.refuse_an_unfinished_rename()
			put_back_other_app_doctype("Function")
			rename_to_cit.refuse_an_unfinished_rename()

		self.assertIn("Function", str(refusal.exception))

	def test_another_app_s_doctype_keeps_its_table_and_a_left_table_is_renamed(self):
		def only_old_table(doctype, cached=True):
			return doctype == "Function"

		with (
			patch.object(frappe.db, "table_exists", side_effect=only_old_table),
			patch.object(frappe.db, "rename_table") as rename_table,
			rename_to_cit.patch_mode(),
		):
			put_back_other_app_doctype("Function")
			rename_to_cit.rename_doctypes()
			rename_table.assert_not_called()

			frappe.db.delete("DocType", {"name": "Function"})
			rename_to_cit.rename_doctypes()
			rename_table.assert_called_once_with("Function", "Cit Event")
