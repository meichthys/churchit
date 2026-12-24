# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Every staff role profile can use the forms it may fill in and the lists it reads.

A role that can write a form but not read or select a doctype one of its Link
fields points at gets an empty picker, or "Insufficient Permission" on save.
Nothing else catches that, because each role is only ever tried with the others.
"""

import json
import re
from pathlib import Path

import frappe
from frappe.desk.desktop import Workspace as DeskWorkspace
from frappe.desk.desktop import get_desktop_page
from frappe.desk.doctype.number_card.number_card import get_result
from frappe.desk.query_report import run as run_report
from frappe.tests.utils import FrappeTestCase

from churchit.cit_people.member_access import NARROW_DESK_ROLES
from churchit.cit_summary.chart_access import get_chart

# Profiles made of the narrow desk roles. Church Manager holds everything and
# Church User is the portal, where forms carry their own link options.
STAFF_PROFILES = (
	"Church Staff",
	"Church Office",
	"Church Care Team",
	"Church Treasurer",
	"Church Check-In Volunteer",
	"Church Follow-up Team",
	"Church Discipline",
	"Church Payroll",
	"Church Payroll Editor",
)


def app_doctypes():
	return set(frappe.get_all("DocType", filters={"module": ("like", "Cit%")}, pluck="name"))


def profile_roles(profile):
	return set(
		frappe.get_all("Has Role", filters={"parent": profile, "parenttype": "Role Profile"}, pluck="role")
	)


def permission_rows(doctype, roles):
	return [row for row in frappe.get_meta(doctype).permissions if row.role in roles and not row.permlevel]


def can_fill_in(doctype, roles):
	return any(row.write or row.create for row in permission_rows(doctype, roles))


def can_create(doctype, roles):
	return any(row.create for row in permission_rows(doctype, roles))


def can_pick(doctype, roles):
	return any(row.read or row.select for row in permission_rows(doctype, roles))


def can_read(doctype, roles):
	return any(row.read for row in permission_rows(doctype, roles))


def list_filter_links():
	"""(doctype, fieldname, target) for each Link field that a doctype's list filters on by default."""
	for path in Path(frappe.get_app_path("churchit")).glob("*/doctype/*/*_list.js"):
		filters = re.search(r"^\tfilters: (\[.*\]),$", path.read_text(), re.MULTILINE)
		if not filters:
			continue
		meta = frappe.get_meta(json.loads(path.with_name(f"{path.parent.name}.json").read_text())["name"])
		for fieldname, *_condition in json.loads(filters.group(1)):
			if (field := meta.get_field(fieldname)) and field.fieldtype == "Link":
				yield meta.name, fieldname, field.options


def pickable_links(doctype, creating):
	"""(fieldname, target) for every Link a user picks on the form, child tables included.

	A user who only changes existing records never picks a field that is set once.
	"""
	meta = frappe.get_meta(doctype)
	for field in meta.fields:
		if field.fieldtype in ("Table", "Table MultiSelect"):
			for child in frappe.get_meta(field.options).fields:
				if is_picked(child, creating):
					yield f"{field.fieldname}.{child.fieldname}", child.options
		elif is_picked(field, creating):
			yield field.fieldname, field.options


def is_picked(field, creating):
	return (
		field.fieldtype == "Link"
		and not (field.hidden or field.read_only or field.fetch_from)
		and (creating or not field.set_only_once)
	)


class TestRoleHygiene(FrappeTestCase):
	def test_every_staff_profile_can_pick_what_its_forms_link_to(self):
		ours = app_doctypes()
		unpickable = []
		for profile in STAFF_PROFILES:
			roles = profile_roles(profile)
			self.assertTrue(roles, f"Role Profile {profile} is missing or empty")
			for doctype in sorted(ours):
				if frappe.get_meta(doctype).istable or not can_fill_in(doctype, roles):
					continue
				for fieldname, target in pickable_links(doctype, can_create(doctype, roles)):
					if target in ours and not can_pick(target, roles):
						unpickable.append(f"{profile}: {doctype}.{fieldname} -> {target}")
		self.assertEqual(unpickable, [], "Give the profile read or select on these targets")

	def test_a_profile_without_church_staff_gives_only_narrow_desk_roles(self):
		"""Such a profile gives a member one desk job, and they keep the member limits only while every desk
		role they hold is in NARROW_DESK_ROLES. Add a new one there, or give the profile Church Staff."""
		fixtures = Path(frappe.get_app_path("churchit", "fixtures", "role_profile.json"))
		for profile in (row["name"] for row in json.loads(fixtures.read_text())):
			desk_roles = {
				role for role in profile_roles(profile) if frappe.db.get_value("Role", role, "desk_access")
			}
			if desk_roles and not desk_roles & {"Church Staff", "Church Manager"}:
				self.assertLessEqual(desk_roles, NARROW_DESK_ROLES, profile)

	def test_every_staff_profile_can_check_the_default_filters_of_the_lists_it_reads(self):
		"""The list checks each Link filter value, so a profile that reads the list but cannot pick the
		value gets "Insufficient Permission" each time the list opens."""
		links = list(list_filter_links())
		self.assertIn(("Cit Person", "membership_status", "Cit Member Status"), links)
		unpickable = []
		for profile in STAFF_PROFILES:
			roles = profile_roles(profile)
			for doctype, fieldname, target in links:
				if can_read(doctype, roles) and not can_pick(target, roles):
					unpickable.append(f"{profile}: {doctype} list filter {fieldname} -> {target}")
		self.assertEqual(unpickable, [], "Give the profile read or select on these targets")


class TestProfilesOpenTheirWorkspaces(FrappeTestCase):
	"""What a profile is shown, it can load: no card, chart or report errors on its workspaces."""

	def tearDown(self):
		frappe.set_user("Administrator")

	def test_every_card_and_chart_a_profile_is_shown_loads(self):
		failures = []
		for profile in STAFF_PROFILES:
			frappe.set_user(make_profile_user(profile))
			for workspace in shown_workspaces():
				page = get_desktop_page(json.dumps({"name": workspace, "title": workspace, "public": 1}))
				for row in page["number_cards"]["items"]:
					failures += attempt(profile, "card", row.number_card_name, load_card)
				for row in page["charts"]["items"]:
					failures += attempt(profile, "chart", row.chart_name, load_chart)
			frappe.set_user("Administrator")
		self.assertEqual(failures, [])


def make_profile_user(profile):
	email = f"_test_{frappe.scrub(profile)}@example.com"
	if not frappe.db.exists("User", email):
		user = frappe.new_doc("User")
		user.update({"email": email, "first_name": profile, "send_welcome_email": 0})
		user.append("role_profiles", {"role_profile": profile})
		user.flags.no_welcome_mail = True
		user.insert(ignore_permissions=True)
	return email


def shown_workspaces():
	"""The churchit workspaces the current user is shown."""
	shown = []
	for name in frappe.get_all("Workspace", filters={"module": ("like", "Cit%"), "public": 1}, pluck="name"):
		try:
			if DeskWorkspace({"name": name, "title": name, "public": 1}, minimal=True).is_permitted():
				shown.append(name)
		except frappe.PermissionError:
			continue
	return shown


def attempt(profile, kind, name, load):
	try:
		load(name)
		return []
	except Exception as error:
		return [f"{profile}: {kind} {name}: {type(error).__name__} {error}"]


def load_card(name):
	card = frappe.get_doc("Number Card", name)
	if card.type == "Custom":
		frappe.call(card.method, filters=card.filters_json)
	elif card.type == "Report":
		run_report(card.report_name, card.filters_json)
	else:
		get_result(card.as_dict(), card.filters_json)


def load_chart(name):
	chart = frappe.get_doc("Dashboard Chart", name)
	if chart.chart_type == "Custom":
		source = frappe.get_doc("Dashboard Chart Source", chart.source)
		path = f"churchit.{frappe.scrub(source.module)}.dashboard_chart_source.{frappe.scrub(source.name)}"
		frappe.call(f"{path}.{frappe.scrub(source.name)}.get", chart_name=name, filters=chart.filters_json)
	elif chart.chart_type == "Report":
		run_report(chart.report_name, chart.filters_json)
	else:
		get_chart(chart_name=name)
