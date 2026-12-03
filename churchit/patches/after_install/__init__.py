"""
after_install patch, run once when the Church app is installed on a new site.

Creates all default reference data, configuration, and website content so the
app is usable out of the box.  Existing sites are not affected (this hook only
fires on ``bench install-app churchit``).
"""

import json
from pathlib import Path

import frappe
from frappe.permissions import add_permission
from frappe.utils.global_search import rebuild_for_doctype

from churchit.ai.flow_models import add_privacy_label_field
from churchit.ai.flow_switch import fill_blocked_knowledge_doctypes
from churchit.ai.policy import create_how_we_use_ai_page
from churchit.ai.private_doctypes import fill_private_doctypes
from churchit.ai.switch import close_mcp_and_tell_system_managers
from churchit.cit_communications.doctype.cit_communication_purpose.cit_communication_purpose import (
	create_communication_purposes,
)
from churchit.cit_finances.doctype.cit_alms_request.cit_alms_request import (
	create_alms_request_approved_notification,
	create_new_alms_request_notification,
)
from churchit.cit_finances.doctype.cit_payment_type.cit_payment_type import create_non_cash_payment_type
from churchit.cit_ministries.doctype.cit_check_in_settings.cit_check_in_settings import (
	add_volunteer_tag_format,
)
from churchit.cit_missions.doctype.cit_missionary_status.cit_missionary_status import (
	DEFAULT_STATUSES as DEFAULT_MISSIONARY_STATUSES,
)
from churchit.cit_operations.doctype.cit_room_booking.cit_room_booking import create_decided_notification
from churchit.cit_operations.doctype.cit_task.cit_task import create_due_notification
from churchit.cit_people.doctype.cit_background_check_type.cit_background_check_type import (
	create_background_check_types,
)
from churchit.cit_people.doctype.cit_care_request.cit_care_request import create_new_care_request_notification
from churchit.cit_people.doctype.cit_connection_card_interest.cit_connection_card_interest import (
	create_connection_card_interests,
)
from churchit.cit_people.doctype.cit_inactive_reason.cit_inactive_reason import create_inactive_reasons
from churchit.cit_people.doctype.cit_marital_status.cit_marital_status import (
	DEFAULT_STATUSES as DEFAULT_MARITAL_STATUSES,
)
from churchit.cit_people.doctype.cit_note_category.cit_note_category import create_note_categories
from churchit.cit_people.doctype.cit_people_settings.cit_people_settings import (
	create_reminders,
	store_defaults,
	sync_directory_menu_item,
)
from churchit.cit_people.doctype.cit_position_type.cit_position_type import (
	create_position_aged_out_notification,
)
from churchit.cit_people.doctype.cit_skill.cit_skill import create_spiritual_gifts
from churchit.cit_people.membership import MEMBER_STATUSES, MEMBERSHIP_TYPES
from churchit.cit_prayers.doctype.cit_prayer_request.cit_prayer_request import (
	create_new_prayer_request_notifications,
)
from churchit.cit_summary.ai import create_note_type
from churchit.cit_summary.home import add_return_to_framework_dock, land_desk_users_on_summary
from churchit.cit_website.blocks import set_home_blocks
from churchit.cit_website.pages import sync_page_switches
from churchit.cit_website.palette import COLOR_ROLES, PALETTES, THEME_COLOR_FIELDS

# We define this here so we can import it from sample_data
DEFAULT_CHURCH_NAME = "My Church"
WEBSITE_THEME = "Churchit"
CHURCH_LOGO = "/assets/churchit/media/church_logo.png"
CHURCH_FAVICON = "/assets/churchit/icons/favicon.ico"
CHURCH_LETTER_HEAD = "Church Letter Head"
# ERPNext's install makes the second of these the site's default letterhead.
ERPNEXT_LETTER_HEADS = ("Company Letterhead", "Company Letterhead - Grey")
# The desk roles that read people.
ADDRESS_READERS = ("Church Manager", "Church Staff", "Church People Editor")
# Links to the guest pages that no menu shows. The footer drops the link to a switched-off page.
FOOTER_ITEMS = (
	{"label": "I'm New", "url": "/connection-card/new"},
	{"label": "Prayer Request", "url": "/prayer-request-anonymous/new"},
	{"label": "Member Portal", "url": "/portal"},
)


def execute():
	# Default church, which must exist before lookup types that reference it.
	_create_default_church()
	create_default_address_template()
	let_church_roles_read_addresses()
	create_unsynced_records()
	create_decided_notification()
	create_due_notification()
	create_new_prayer_request_notifications()
	create_new_alms_request_notification()
	create_alms_request_approved_notification()
	create_new_care_request_notification()
	create_position_aged_out_notification()
	create_reminders()

	# Simple lookup types (no inter-dependencies)
	_create_contact_types()
	_create_member_statuses()
	_create_membership_types()
	_create_marital_statuses()
	create_inactive_reasons()
	store_defaults()
	_create_event_types()
	_create_event_attendance_types()
	_create_position_types()
	_create_payment_types()
	_create_person_relation_types()
	_create_prayer_request_statuses()
	_create_prayer_request_types()
	_create_missionary_support_frequencies()
	_create_missionary_statuses()
	_create_group_roles()
	create_group_types()
	_create_group_statuses()
	_create_default_ministry()
	add_volunteer_tag_format()

	# Bible translations, and the one the main church reads by default
	_create_bible_translations()
	set_default_bible_translation()

	# Module access control
	_create_module_profile()
	# Administrator and other existing desk users open Summary after login.
	land_desk_users_on_summary()
	add_return_to_framework_dock()

	# Custom HTML blocks
	_create_custom_html_blocks()

	# Website content
	_create_web_pages()
	create_website_theme()
	_setup_about_us_settings()
	_setup_contact_us_settings()
	_setup_website_settings()
	set_church_brand()
	_setup_portal_settings()
	# One switch per shipped page; migrate keeps them in step after this.
	sync_page_switches()
	# Most churches already have a website, so a new site starts with this one off (Church Features).
	frappe.db.set_single_value("Cit Features", "disable_public_website", 1)
	# The directory starts off, so its menu item does too.
	sync_directory_menu_item()
	setup_bulletin_settings()

	# Visit Type lookups (referenced by Visitation Log)
	_create_default_visit_types()

	# Life Event Type lookups (referenced by Life Event)
	_create_default_life_event_types()

	# Counseling Case Type lookups (referenced by Counseling Case)
	_create_default_case_types()

	# Care Request Type lookups (referenced by Care Request)
	_create_default_care_request_types()

	# Background Check Type lookups (referenced by Background Check)
	create_background_check_types()

	# Note Categories (referenced by Person Note), Communication Purposes (referenced by consent),
	# the interests a guest ticks on a Connection Card and the starting spiritual gifts
	create_note_categories()
	create_communication_purposes()
	create_connection_card_interests()
	create_spiritual_gifts()

	# The search bar (Ctrl+K) finds the records of the global_search_doctypes hook, which Frappe
	# reads only in the setup wizard, and this site may have run it before churchit was installed.
	add_to_global_search(get_searched_doctypes())

	# AI starts off: Frappe's MCP server closed (System Managers hear why), the starter
	# "How We Use AI" page for the church to edit, with Flow a privacy label on each model, and the
	# recommended doctypes that Flow knowledge may not read, and the doctypes whose records churchit's
	# own AI features send only to Local or Zero retention models, and the Notification Type that emails
	# the weekly AI note.
	close_mcp_and_tell_system_managers()
	create_how_we_use_ai_page()
	add_privacy_label_field()
	fill_blocked_knowledge_doctypes()
	fill_private_doctypes()
	create_note_type()

	# Cleanup
	_clean_gender_options()
	_hide_default_workspaces()


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _insert_if_missing(doctype, filters, **fields):
	"""Insert a record only if one matching *filters* does not already exist."""
	if not frappe.db.exists(doctype, filters):
		frappe.get_doc({"doctype": doctype, **fields}).insert(ignore_permissions=True)


_TEMPLATES_DIR = Path(__file__).resolve().parent / "templates"


def read_template(filename):
	"""Read an HTML template from the templates/ subdirectory next to this file.

	Called with hardcoded ``template_file`` literals (home.html, beliefs.html,
	etc.) from this module and from versioned patches that refresh one of
	these pages on existing sites; no caller passes user input.
	"""
	return (_TEMPLATES_DIR / filename).read_text()


# ---------------------------------------------------------------------------
# Default Church
# ---------------------------------------------------------------------------


ADDRESS_TEMPLATE = """{{ address_line1 }}<br>
{% if address_line2 %}{{ address_line2 }}<br>{% endif -%}
{{ city }}{% if state %}, {{ state }}{% endif %}{% if pincode %} {{ pincode }}{% endif %}<br>
{{ country }}<br>
{% if phone %}{{ _("Phone") }}: {{ phone }}<br>{% endif -%}
{% if email_id %}{{ _("Email") }}: {{ email_id }}<br>{% endif -%}
"""


# Doctypes Frappe 16's standard-record sync skips (frappe.model.sync.IMPORTABLE_DOCTYPES lists
# neither), so JSON shipped beside their module never reaches a site. Frappe 17 syncs Letter Head
# too, so its JSON carries Frappe 17's mandatory letter_head_for and standard.
UNSYNCED_RECORD_FOLDERS = {
	"Letter Head": "cit_customizations/letter_head",
	"Email Template": "cit_communications/email_template",
}


def create_unsynced_records():
	"""Insert the default letterhead and the starter email templates.

	Both ship as JSON beside their module, which for these two doctypes nothing
	imports, so without this the app's letterhead and email templates reach no
	site at all. They are the church's to edit afterwards, so a record that is
	already there is left alone.
	"""
	app_path = Path(frappe.get_app_path("churchit"))
	for doctype, folder in UNSYNCED_RECORD_FOLDERS.items():
		for source in sorted((app_path / folder).glob("*/*.json")):
			values = json.loads(source.read_text())
			if frappe.db.exists(doctype, values["name"]):
				continue
			# A church that has already chosen its own default keeps it; ERPNext's choice does not count.
			chosen = {"is_default": 1, "name": ("not in", ERPNEXT_LETTER_HEADS)}
			if values.get("is_default") and frappe.db.exists(doctype, chosen):
				values["is_default"] = 0
			frappe.get_doc(values).insert(ignore_permissions=True)


def create_default_address_template():
	"""Give the site a default Address Template.

	Frappe alone ships none (ERPNext's setup wizard is what normally creates
	them) and ``Address.get_display()`` throws without one, which broke giving
	statements as soon as the Church had an address. The template is the
	church's to edit afterwards.
	"""
	if frappe.db.exists("Address Template", {"is_default": 1}):
		return
	country = frappe.db.get_single_value("System Settings", "country") or "United States"
	if frappe.db.exists("Address Template", country):
		frappe.db.set_value("Address Template", country, "is_default", 1)
		return
	frappe.get_doc(
		{"doctype": "Address Template", "country": country, "is_default": 1, "template": ADDRESS_TEMPLATE}
	).insert(ignore_permissions=True)


def let_church_roles_read_addresses():
	"""Let staff read every Address, so the Map of Addresses and the addresses of people show.

	Frappe gives a role only the addresses it added. ERPNext adds its own Address rule the same way, so this
	adds rules and never replaces them, and keeps a rule the site already has for the role.
	"""
	for role in ADDRESS_READERS:
		add_permission("Address", role)


def _create_default_church():
	"""Create a default Church so the app has a church record at install time.

	The church renames it and writes its own About and Legal Name: install leaves both empty, so the
	website never shows text that the church did not write. If a church already exists (e.g. on a dev
	site being re-run), do nothing.
	"""
	if frappe.db.exists("Cit Church", {"parent_church": ("is", "not set")}):
		return

	frappe.get_doc(
		{
			"doctype": "Cit Church",
			"church_name": DEFAULT_CHURCH_NAME,
			"abbreviation": "MC",
			"publish": 1,
		}
	).insert(ignore_permissions=True)


# ---------------------------------------------------------------------------
# Simple lookup types
# ---------------------------------------------------------------------------


def _create_member_statuses():
	for status in MEMBER_STATUSES:
		_insert_if_missing("Cit Member Status", {"status": status}, status=status)


def _create_membership_types():
	for membership_type in MEMBERSHIP_TYPES:
		_insert_if_missing("Cit Membership Type", {"type": membership_type}, type=membership_type)


def _create_marital_statuses():
	for status, description in DEFAULT_MARITAL_STATUSES.items():
		_insert_if_missing("Cit Marital Status", {"status": status}, status=status, description=description)


def _create_event_types():
	for event_type in (
		"Sunday Morning Service",
		"Sunday Evening Service",
		"Prayer Meeting",
		"Business Meeting",
		"Communion",
		"Baptism",
		"Group Meeting",
	):
		_insert_if_missing("Cit Event Type", {"type": event_type}, type=event_type)


def _create_event_attendance_types():
	types = {
		"Unknown": "Attendance was not tracked for this event.",
		"Absent": "The person was not present at this event.",
		"Assumed": "The person was assumed to be present at this event (e.g. their family was present).",
		"Confirmed": "The person's attendance was confirmed at this event.",
		"Signed-Up": "The person (or someone on their behalf) signed up for this event.",
		"Checked-In": "The person was checked in at this event.",
	}
	for name, description in types.items():
		_insert_if_missing(
			"Cit Event Attendance Type",
			{"type": name},
			type=name,
			description=description,
		)


def _create_position_types():
	for position in ("Pastor", "Elder", "Deacon", "Secretary", "Treasurer"):
		_insert_if_missing("Cit Position Type", {"position": position}, position=position)


def _create_payment_types():
	for payment_type in ("Cash", "Check", "Online"):
		_insert_if_missing("Cit Payment Type", {"type": payment_type}, type=payment_type)
	create_non_cash_payment_type()


def _create_person_relation_types():
	for relation in (
		"Uncle",
		"Aunt",
		"Brother",
		"Sister",
		"Husband",
		"Wife",
		"Father",
		"Mother",
		"Son",
		"Daughter",
		"Grandson",
		"Granddaughter",
		"Grandfather",
		"Grandmother",
		"Nephew",
		"Niece",
		"Brother-in-law",
		"Sister-in-law",
		"Father-in-law",
		"Mother-in-law",
		"Stepfather",
		"Stepmother",
		"Stepbrother",
		"Stepsister",
		"Stepson",
		"Stepdaughter",
		"Son-in-law",
		"Daughter-in-law",
		"Cousin",
		"Fiancé",
		"Fiancée",
	):
		_insert_if_missing("Cit Person Relation Type", {"type": relation}, type=relation)


def _create_prayer_request_statuses():
	statuses = {
		"Requested": "This prayer request has been submitted and is awaiting prayer.",
		"Being Prayed For": "This prayer request is currently being prayed for.",
		"Answered": "This prayer has been answered.",
	}
	for name, description in statuses.items():
		_insert_if_missing(
			"Cit Prayer Request Status",
			{"status": name},
			status=name,
			description=description,
		)


def _create_prayer_request_types():
	types = {
		"Praise": "A prayer of praise and thanksgiving to God.",
		"Health": "A prayer request related to health or healing.",
		"Salvation": "A prayer request for the salvation of a person.",
		"Unspoken": "A prayer request that the person does not wish to share details about.",
	}
	for name, description in types.items():
		_insert_if_missing(
			"Cit Prayer Request Type",
			{"type": name},
			type=name,
			description=description,
		)


def _create_missionary_statuses():
	for status, description in DEFAULT_MISSIONARY_STATUSES.items():
		_insert_if_missing(
			"Cit Missionary Status", {"status": status}, status=status, description=description
		)


def _create_missionary_support_frequencies():
	frequencies = {
		"Weekly": "Support is sent once per week.",
		"Bi-Weekly": "Support is sent every two weeks.",
		"Monthly": "Support is sent once per month.",
		"Bi-Monthly": "Support is sent every two months.",
		"Quarterly": "Support is sent four times per year.",
		"Yearly": "Support is sent once per year.",
	}
	for name, description in frequencies.items():
		_insert_if_missing(
			"Cit Missionary Support Frequency",
			{"frequency": name},
			frequency=name,
			description=description,
		)


def _create_group_roles():
	for role in ("Leader", "Member"):
		_insert_if_missing("Cit Group Role", {"role": role}, role=role, is_leader=int(role == "Leader"))


GROUP_TYPES = {
	"Small Group": {
		"description": "A small group that meets often for Bible study, prayer and fellowship.",
		"public": 1,
		"show_in_portal": 1,
	},
	"Class": {
		"description": "A class with a teacher, such as a membership class or a Bible class.",
		"public": 1,
		"show_in_portal": 1,
	},
	"Support Group": {
		"description": "A group for people with a shared need, such as grief or recovery. A leader approves each new member.",
		"public": 1,
		"show_in_portal": 1,
		"requires_approval": 1,
	},
	"Youth Group": {
		"description": "A group for young people. A leader approves each new member.",
		"public": 1,
		"show_in_portal": 1,
		"requires_approval": 1,
	},
}


def create_group_types():
	for group_type, defaults in GROUP_TYPES.items():
		_insert_if_missing("Cit Group Type", {"type": group_type}, type=group_type, **defaults)


def _create_group_statuses():
	for status in ("Active", "Inactive"):
		_insert_if_missing("Cit Group Status", {"status": status}, status=status)


def _create_default_ministry():
	_insert_if_missing(
		"Cit Ministry",
		{"ministry_name": "General"},
		ministry_name="General",
		status="Active",
		mission_statement="The default ministry for general church events.",
	)


# ---------------------------------------------------------------------------
# Bible translations
# ---------------------------------------------------------------------------

# Translations the Free Use Bible API publishes free to use: abbreviation -> its id there.
FREE_USE_TRANSLATIONS = {
	"ASV": "eng_asv",
	"BBE": "eng_bbe",
	"BSB": "BSB",
	"DRB": "eng_dra",
	"KJV": "eng_kjv",
	"WEB": "ENGWEBP",
}
DEFAULT_BIBLE_TRANSLATION = "BSB"


def should_skip_download(abbreviation, source_id):
	"""True for every free translation but the site's default, which waits to download its text
	until a church first opens it (see churchit.scripture.is_readable)."""
	return bool(source_id) and abbreviation != DEFAULT_BIBLE_TRANSLATION


def _create_bible_translations():
	"""Seed common English translations.

	The default one (the BSB) downloads its text now. The other free ones download the first
	time a church opens them (see churchit.scripture.is_readable), so installing the app does
	not fetch every translation's text up front. The rest wait for a church to import a copy
	it is licensed to use.
	"""
	translations = [
		("King James Version", "KJV"),
		("New International Version", "NIV"),
		("English Standard Version", "ESV"),
		("New Living Translation", "NLT"),
		("Christian Standard Bible", "CSB"),
		("New King James Version", "NKJV"),
		("New American Standard Bible", "NASB"),
		("New American Bible Revised Edition", "NABRE"),
		("The Message", "MSG"),
		("Amplified Bible", "AMP"),
		("New Revised Standard Version", "NRSV"),
		("American Standard Version", "ASV"),
		("Douay-Rheims Bible", "DRB"),
		("Revised Standard Version", "RSV"),
		("Jerusalem Bible", "JB"),
		("New Jerusalem Bible", "NJB"),
		("Common English Bible", "CEB"),
		("Good News Translation", "GNT"),
		("Contemporary English Version", "CEV"),
		("New English Translation", "NET"),
		("New International Reader's Version", "NIrV"),
		("Complete Jewish Bible", "CJB"),
		("The Passion Translation", "TPT"),
		("The Living Bible", "LIVING"),
		("Modern English Version", "MEV"),
		("New Century Version", "NCV"),
		("The Voice", "VOICE"),
		("World English Bible", "WEB"),
		("Berean Standard Bible", "BSB"),
		("Bible in Basic English", "BBE"),
	]
	for title, abbreviation in translations:
		if frappe.db.exists("Cit Bible Translation", abbreviation):
			continue
		doc = frappe.get_doc(
			{
				"doctype": "Cit Bible Translation",
				"abbreviation": abbreviation,
				"translation": title,
				"language": "English",
				"source": "Free Use Bible API" if abbreviation in FREE_USE_TRANSLATIONS else "User Import",
				"source_id": FREE_USE_TRANSLATIONS.get(abbreviation),
			}
		)
		doc.flags.skip_download = should_skip_download(abbreviation, FREE_USE_TRANSLATIONS.get(abbreviation))
		doc.insert(ignore_permissions=True)


def set_default_bible_translation():
	"""Give the main church a default translation, unless it has one."""
	church = frappe.db.get_value("Cit Church", {"parent_church": ("is", "not set")}, "name")
	if not church or not frappe.db.exists("Cit Bible Translation", DEFAULT_BIBLE_TRANSLATION):
		return
	if not frappe.db.get_value("Cit Church", church, "default_bible_translation"):
		frappe.db.set_value("Cit Church", church, "default_bible_translation", DEFAULT_BIBLE_TRANSLATION)


# ---------------------------------------------------------------------------
# Module Profile: controls which Frappe modules Church users can see
# ---------------------------------------------------------------------------


def _create_module_profile():
	"""Create the 'Church' Module Profile, blocking all non-church modules.

	Users assigned this profile will only see Church app modules in the desk,
	hiding unrelated ERPNext/Frappe modules that would otherwise be confusing.
	"""
	if frappe.db.exists("Module Profile", "Church"):
		return

	blocked_modules = [
		"Manufacturing",
		"Quality Management",
		"Selling",
		"EDI",
		"Stock",
		"Accounts",
		"Assets",
		"Automation",
		"Bulk Transaction",
		"Buying",
		"Contacts",
		"CRM",
		"Custom",
		"Email",
		"ERPNext Integrations",
		"Integrations",
		"Maintenance",
		"Geo",
		"Projects",
		"Regional",
		"Setup",
		"Social",
		"Subcontracting",
		"Support",
		"Telephony",
		"Utilities",
		"Workflow",
		"Communication",
		"Printing",
		"Portal",
		"Desk",
		"Core",
	]
	frappe.get_doc(
		{
			"doctype": "Module Profile",
			"module_profile_name": "Church",
			"block_modules": [{"module": m} for m in blocked_modules],
		}
	).insert(ignore_permissions=True)


# ---------------------------------------------------------------------------
# Custom HTML Blocks
# ---------------------------------------------------------------------------


def _create_custom_html_blocks():
	"""Create a cover photo block shown on the Church workspace."""
	if frappe.db.exists("Custom HTML Block", "Church Cover Photo"):
		return

	frappe.get_doc(
		{
			"doctype": "Custom HTML Block",
			"name": "Church Cover Photo",
			"html": (
				'<div style="text-align: center;">\n'
				'  <img src="/assets/churchit/media/church_photo.jpg"'
				' alt="Church Photo" style="max-width: 100%; border-radius: 8px;">\n'
				"</div>\n"
			),
			"private": 0,
		}
	).insert(ignore_permissions=True)


# ---------------------------------------------------------------------------
# Web Pages: dynamic Jinja templates stored in templates/*.html
# ---------------------------------------------------------------------------


def _create_web_pages():
	"""Create the default church website pages.

	HTML content is stored in separate template files under templates/ so it
	can be edited without touching this Python script. The home page is built
	from the church's Web Template blocks instead (cit_website/blocks.py); it
	keeps the last HTML home page, which the Content Type HTML shows again.
	"""
	pages = [
		{
			"name": "home",
			"title": "Home",
			"route": "home",
			"template_file": "home.html",
		},
		{
			"name": "beliefs",
			"title": "Beliefs",
			"route": "beliefs",
			"template_file": "beliefs.html",
		},
		{
			"name": "missions",
			"title": "Missions",
			"route": "missions",
			"template_file": "missions.html",
		},
		{
			"name": "sermons",
			"title": "Sermons",
			"route": "sermons",
			"template_file": "sermons.html",
		},
		{
			"name": "ministries",
			"title": "Ministries",
			"route": "ministries",
			"template_file": "ministries.html",
		},
	]
	for page in pages:
		if frappe.db.exists("Web Page", page["name"]):
			continue
		doc = frappe.get_doc(
			{
				"doctype": "Web Page",
				"name": page["name"],
				"title": page["title"],
				"route": page["route"],
				"published": 1,
				"dynamic_template": 1,
				"content_type": "HTML",
				"module": "Cit Website",
				"full_width": 0,
				"show_title": 1,
				"text_align": "Center",
				"css": ".page-header { text-align: center; }",
				"main_section_html": read_template(page["template_file"]),
			}
		)
		if page["name"] == "home":
			set_home_blocks(doc)
		doc.insert(ignore_permissions=True)


# ---------------------------------------------------------------------------
# Single DocType setup
# Only set the specific fields we own; leave all other fields untouched so
# we do not overwrite anything the user may have configured.
# ---------------------------------------------------------------------------


def _setup_about_us_settings():
	"""Enable the About Us page with church wording; the text itself is the church's to write."""
	doc = frappe.get_doc("About Us Settings")
	# frappe ships the /about page disabled; the navbar links to it, so enable it
	doc.is_disabled = 0
	doc.page_title = "About Our Church"
	doc.company_history_heading = "Church History"
	doc.team_members_heading = "Our Team"
	doc.save(ignore_permissions=True)


def _setup_contact_us_settings():
	"""Enable and populate the Contact Us page (shipped disabled by frappe)."""
	doc = frappe.get_doc("Contact Us Settings")
	# frappe ships the /contact page disabled; the navbar links to it, so enable it
	doc.is_disabled = 0
	doc.heading = "Get in Touch"
	doc.introduction = (
		"<p>We would love to hear from you. Send us a message and someone from"
		" our church will get back to you soon.</p>"
	)
	doc.query_options = "\n".join(
		[
			"General",
			"Planning a Visit",
			"Prayer Request",
			"Pastoral Care",
			"Ministries & Volunteering",
			"Missions",
			"Events & Calendar",
			"Giving",
			"Website Feedback",
		]
	)
	doc.save(ignore_permissions=True)


def create_website_theme():
	"""Create a Website Theme for each palette in cit_website/palette.py, Churchit first.

	A theme's Background, Text and Primary Color are the palette's paper, ink and accent, each a Color
	record named after the theme. User-owned records, not standard ones: frappe refuses to save a
	standard theme outside developer mode, so it could not compile during install-app, and a church may
	want to change one. A theme a church already has keeps its colors, except that the Churchit theme
	of an older site, made with no colors at all, gets its palette.
	"""
	for theme, colors in PALETTES.items():
		exists = frappe.db.exists("Website Theme", theme)
		if exists and (
			theme != WEBSITE_THEME
			or any(frappe.db.get_value("Website Theme", theme, list(THEME_COLOR_FIELDS)))
		):
			continue
		names = [
			make_color(f"{theme} {role}", value) for role, value in zip(COLOR_ROLES, colors, strict=True)
		]
		links = dict(zip(THEME_COLOR_FIELDS, names, strict=True))
		if exists:
			doc = frappe.get_doc("Website Theme", theme)
			doc.update(links)
			doc.save(ignore_permissions=True)
		else:
			frappe.get_doc(
				{"doctype": "Website Theme", "theme": theme, "module": "Cit Website", **links}
			).insert(ignore_permissions=True)


def make_color(name, value):
	"""*name*, a Color made with *value* when it is missing."""
	_insert_if_missing("Color", name, name=name, color=value)
	return name


def _setup_website_settings():
	"""Configure default website settings for a church site.

	Sets the app name, login visibility, home page, theme, navigation bar and footer links.
	Only the fields listed here are written; any other Website Settings fields
	that the user has configured are left untouched.
	"""
	doc = frappe.get_doc("Website Settings")
	doc.app_name = "Church"
	doc.disable_signup = 1
	doc.hide_footer_signup = 1
	doc.show_footer_on_login = 1
	doc.hide_login = 0
	doc.navbar_search = 0
	doc.home_page = "home"
	doc.website_theme = WEBSITE_THEME
	doc.top_bar_items = []
	for item in [
		{"label": "Home", "url": "/home", "right": 1},
		{"label": "Beliefs", "url": "/beliefs", "right": 1},
		{"label": "Sermons", "url": "/sermons", "right": 1},
		{"label": "Missions", "url": "/missions", "right": 1},
		{"label": "Ministries", "url": "/ministries", "right": 1},
		{"label": "Find a Group", "url": "/find-a-group", "right": 1},
		{"label": "Calendar", "url": "/calendar", "right": 1},
		{"label": "About Us", "url": "/about", "right": 1},
		{"label": "Contact Us", "url": "/contact", "right": 1},
		{"label": "Give", "url": "/give", "right": 1},
	]:
		doc.append("top_bar_items", item)
	doc.footer_powered = " "
	doc.footer_items = []
	for item in FOOTER_ITEMS:
		doc.append("footer_items", item)
	doc.save(ignore_permissions=True)


def set_church_brand():
	"""Show the church's favicon, splash and logo, and no other app's email footer.

	Frappe takes these from the hooks of the last app installed, so ERPNext installed after
	Churchit would brand the church's website, login page and emails. A setting wins over every
	hook, and one the church has already set is kept.
	"""
	for doctype, field, value in (
		("Website Settings", "favicon", CHURCH_FAVICON),
		("Website Settings", "splash_image", CHURCH_LOGO),
		("Navbar Settings", "app_logo", CHURCH_LOGO),
	):
		if not frappe.db.get_single_value(doctype, field):
			frappe.db.set_single_value(doctype, field, value)

	# Frappe ships no standard footer; ERPNext's says "Sent via ERPNext". The email code reads the default.
	frappe.db.set_single_value("System Settings", "disable_standard_email_footer", 1)
	frappe.db.set_default("disable_standard_email_footer", 1)


def remember_letter_head(app_name):
	"""before_app_install: note the church's default letterhead, which ERPNext's install replaces."""
	if app_name == "erpnext":
		frappe.flags.church_letter_head = frappe.db.get_value("Letter Head", {"is_default": 1})


def keep_church_letter_head(app_name):
	"""after_app_install: make the church's letterhead the default again after ERPNext's install."""
	chosen = frappe.flags.pop("church_letter_head", None)
	if app_name != "erpnext" or not chosen or frappe.db.get_value("Letter Head", chosen, "is_default"):
		return
	letter_head = frappe.get_doc("Letter Head", chosen)
	letter_head.is_default = 1
	letter_head.save(ignore_permissions=True)


def _setup_portal_settings():
	"""Seed the member portal menu (Portal Settings) with Church defaults.

	Seeds frappe's standard menu table, the one get_portal_roles() reads, so
	the "Church User" role on the items is what makes members portal users and
	shows the Portal link on /me. Runs once at install; from then on the menu
	belongs to the site admin (Desk > Portal Settings). reference_doctype must
	resolve to a real DocType even for route-only items, or Portal Settings
	prunes the row on the next migrate.
	"""
	items = [
		("Event Sign-Ups", "event-sign-up", "Cit Event Sign-Up", "Church User"),
		("Attendance", "attendance", "Cit Event Attendance", "Church User"),
		("Ministry Team", "ministry-team", "Cit Ministry Team Assignment", "Church User"),
		("Bible", "bible", "Cit Bible Translation", "Church User"),
		("Bible Memory", "memorize", "Cit Bible Memory Item", "Church User"),
		("Prayer Requests", "prayer-request", "Cit Prayer Request", "Church User"),
		("Community Prayer Requests", "community-prayer-requests", "Cit Prayer Request", "Church User"),
		("Alms Requests", "alms-request", "Cit Alms Request", "Church User"),
		("Care Requests", "care-request", "Cit Care Request", "Church User"),
		("Groups", "groups", "Cit Group", "Church User"),
		("Lead a Group", "group-leader", "Cit Group", "Church User"),
		("Group Files", "group-files", "Cit Group File", "Church User"),
		("Giving Statements", "statements", "Cit Giving Statement", "Church User"),
		("Pledges", "pledge", "Cit Pledge", "Church User"),
		("Book a Room", "room-request", "Cit Room Booking", "Church User"),
		("Bulletins", "bulletins", "Cit Bulletin", "Church User"),
		("Personal Details", "personal-details", "Cit Person", "Church User"),
		("Communication Preferences", "preferences", "Cit Communication Consent", "Church User"),
		("My Household", "household", "Cit Family", "Church User"),
		("Member Directory", "directory", "Cit Person", "Church User"),
	]
	doc = frappe.get_doc("Portal Settings")
	# Left blank deliberately. Frappe consults this before Website Settings when a
	# logged-in user opens "/", and rewrites a value of "me" to "desk" for staff, so
	# setting it here sent the Desk's own Website link back to the Desk. Blank lets
	# Website Settings' home_page answer for everyone; members reach the portal from
	# the navbar Portal link.
	doc.default_portal_home = ""
	titles = {title for title, _route, _ref, _role in items}
	doc.custom_menu = [row for row in doc.custom_menu if row.title not in titles]
	for title, route, ref, role in items:
		doc.add_item({"title": title, "route": route, "reference_doctype": ref, "role": role})
	doc.save(ignore_permissions=True)


def setup_bulletin_settings():
	"""Print the pastor, elders and deacons in bulletins until the church picks its own roles."""
	settings = frappe.get_doc("Cit Bulletin Settings")
	if settings.roles:
		return
	for position in ("Pastor", "Elder", "Deacon"):
		if frappe.db.exists("Cit Position Type", position):
			settings.append("roles", {"position_type": position})
	settings.save(ignore_permissions=True)


# ---------------------------------------------------------------------------
# Workspace visibility
# ---------------------------------------------------------------------------


def _hide_default_workspaces():
	"""Hide built-in Frappe workspaces that are irrelevant to church users.

	The is_hidden field is preserved through bench migrate / Frappe updates, so
	this only needs to run once at install time.
	"""
	for workspace in ("Tools", "Build", "Users", "Integrations", "Website"):
		if frappe.db.exists("Workspace", workspace):
			frappe.db.set_value("Workspace", workspace, "is_hidden", 1)


# ---------------------------------------------------------------------------
# Gender cleanup
# ---------------------------------------------------------------------------


def _clean_gender_options():
	"""Remove non-biblical genders from Frappe's default gender list.

	Keeps only Male, Female, and Unverified. Unverified is the starting point
	for a person whose gender has not yet been confirmed: Marital Status and
	Spouse stay hidden on the form until a church sets Male or Female.
	"""
	if not frappe.db.exists("Gender", "Unverified"):
		frappe.get_doc({"doctype": "Gender", "gender": "Unverified"}).insert(ignore_permissions=True)
	for gender in frappe.db.get_all("Gender"):
		if gender.name not in ("Male", "Female", "Unverified"):
			frappe.delete_doc("Gender", gender.name, force=True)


def _create_default_visit_types():
	"""Seed the standard Visit Type lookup values.

	These were previously hardcoded as a Select on Visitation Log; promoted
	to a Link doctype so churches can add their own types.
	"""
	if not frappe.db.exists("DocType", "Cit Visit Type"):
		return
	for visit_type in (
		"First Time Guest",
		"Hospital",
		"Homebound",
		"Bereavement",
		"Inactive Member",
		"New Member",
		"Evangelistic",
		"Other",
	):
		_insert_if_missing("Cit Visit Type", {"type": visit_type}, type=visit_type)


def _create_default_case_types():
	"""Seed the standard Case Type lookup values.

	Previously hardcoded as a Select on Counseling Case; promoted to a Link
	doctype so churches can add their own.
	"""
	if not frappe.db.exists("DocType", "Cit Case Type"):
		return
	for case_type in ("Marriage", "Premarital", "Grief", "Financial", "Spiritual", "Family", "Other"):
		_insert_if_missing("Cit Case Type", {"type": case_type}, type=case_type)


def _create_default_care_request_types():
	"""Seed the standard Care Request Type lookup values.

	Previously hardcoded as a Select on Care Request; promoted to a Link
	doctype so churches can add their own.
	"""
	if not frappe.db.exists("DocType", "Cit Care Request Type"):
		return
	for care_type in (
		"General Need",
		"Meal Help",
		"Hospital",
		"Grief",
		"Financial",
		"Spiritual",
		"Counseling",
		"Other",
	):
		_insert_if_missing("Cit Care Request Type", {"type": care_type}, type=care_type)


def _create_contact_types():
	"""Seed the Email Type / Phone Type / Address Type lookups used by the
	emails, phones and addresses tables on Person, Family and Missionary."""
	from churchit.contacts import create_default_contact_types

	create_default_contact_types()


def _create_default_life_event_types():
	"""Seed the standard Life Event Type lookup values."""
	if not frappe.db.exists("DocType", "Cit Life Event Type"):
		return
	for event_type in (
		"Birth",
		"Death",
		"Baptism",
		"Membership",
		"Wedding",
		"Graduation",
		"Dedication",
		"Conversion",
	):
		_insert_if_missing("Cit Life Event Type", {"type": event_type}, type=event_type)


def get_searched_doctypes() -> list[str]:
	"""The doctypes of churchit's `global_search_doctypes` hook, in its order."""
	return [
		row["doctype"] for row in frappe.get_hooks("global_search_doctypes", app_name="churchit")["Default"]
	]


def add_to_global_search(doctypes: list[str]) -> None:
	"""Add the *doctypes* that Global Search Settings lacks after its leading churchit rows, and index them.

	Only the given doctypes are added, so a row the site took out stays out. A row whose DocType no longer
	exists (an uninstalled app's) is dropped, as Frappe's reset drops it, because the save refuses it.
	"""
	searched = get_searched_doctypes()
	settings = frappe.get_single("Global Search Settings")
	listed = [
		row.document_type
		for row in settings.allowed_in_global_search
		if frappe.db.exists("DocType", row.document_type)
	]
	position = next((index for index, doctype in enumerate(listed) if doctype not in searched), len(listed))
	missing = [doctype for doctype in doctypes if doctype not in listed]

	settings.allowed_in_global_search = []
	for doctype in [*listed[:position], *missing, *listed[position:]]:
		settings.append("allowed_in_global_search", {"document_type": doctype})
	settings.save(ignore_permissions=True)

	for doctype in doctypes:
		rebuild_for_doctype(doctype)
