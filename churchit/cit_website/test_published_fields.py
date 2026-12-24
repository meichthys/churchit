# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

import ast
import tempfile
from pathlib import Path
from unittest.mock import patch

import frappe
from frappe.model import table_fields
from frappe.tests.utils import FrappeTestCase

from churchit.cit_setup.doctype.cit_features.cit_features import MODULE_FIELDS
from churchit.cit_website.pages import sync_page_switches
from churchit.cit_website.published_fields import (
	CACHE_KEY,
	LINK_HOLDERS,
	MEMBERS,
	PUBLIC,
	SHOWN_CHECKBOXES,
	SITE_WIDE_SOURCE,
	TABLES_SHOWN,
	clear_published_field_cache,
	code_sources,
	fields_used_in,
	get_reachable_field_map,
	portal_api_sources,
	published_field_map,
	tables_read_in,
	web_form_access,
	web_form_entries,
	www_routes,
)
from churchit.portal.nav import APP_PAGES
from churchit.tests.helpers import RollbackEachTest, make_event, make_person, set_multi_church


def routes(published, doctype, fieldname):
	"""Route of every source showing *fieldname*, in the scanned map."""
	return [source["route"] for source in published.get(doctype, {}).get(fieldname, [])]


def www_directory():
	return Path(frappe.get_app_path("churchit")) / "www"


class TestPublishedFields(FrappeTestCase):
	def tearDown(self):
		frappe.set_user("Administrator")

	def test_fields_read_by_a_published_web_page(self):
		frappe.get_doc(
			{
				"doctype": "Web Page",
				"title": "_Test Staff Page",
				"route": "_test-staff",
				"published": 1,
				"dynamic_template": 1,
				"content_type": "HTML",
				"main_section_html": (
					'{% set people = frappe.get_list("Cit Person", fields=["full_name"]) %}'
					"{% for p in people %}{{ p.full_name }}{% endfor %}"
				),
			}
		).insert(ignore_permissions=True)

		published = published_field_map()
		self.assertIn(
			{"title": "_Test Staff Page", "route": "_test-staff", "access": PUBLIC},
			published["Cit Person"]["full_name"],
		)
		self.assertNotIn("_test-staff", routes(published, "Cit Person", "age"))

	def test_fields_read_by_get_all_and_get_value_calls(self):
		frappe.get_doc(
			{
				"doctype": "Web Page",
				"title": "_Test Sermon Page",
				"route": "_test-sermons",
				"published": 1,
				"dynamic_template": 1,
				"content_type": "HTML",
				"main_section_html": (
					'{% set sermons = frappe.get_all("Cit Sermon", fields=["title", "series"]) %}'
					'{% for s in sermons %}{{ frappe.db.get_value("Cit Sermon Series", s.series, "series_name") }}{% endfor %}'
				),
			}
		).insert(ignore_permissions=True)

		published = published_field_map()
		self.assertIn("_test-sermons", routes(published, "Cit Sermon", "title"))
		self.assertIn("_test-sermons", routes(published, "Cit Sermon Series", "series_name"))

	def test_quoted_names_count_only_inside_the_fetching_call(self):
		code = 'frappe.get_all("Cit Event", filters={"start_date": [">=", nowdate()]}, fields=["all_day"]) "publish"'
		self.assertEqual(
			fields_used_in("Cit Event", code) & {"all_day", "start_date", "publish"},
			{"all_day", "start_date"},
		)
		self.assertEqual(fields_used_in("Cit Event", 'x = "all_day"'), set())

	def test_a_checkbox_counts_only_where_a_page_shows_its_tick(self):
		"""A page reads any other checkbox only to decide what to show, as with Publish and Deceased."""
		published = published_field_map()
		for doctype, fieldname, route in (
			("Cit Event", "all_day", "calendar"),
			("Cit Prayer Request", "urgent", "portal/community-prayer-requests"),
			("Cit Connection Card", "email_consent", "connection-card"),
			("Cit Person", "share_email", "portal/directory"),
			("Cit Bulletin", "share_announcements", "announcements"),
			("Cit Check-In Settings", "security_codes", "portal/household"),
			("Cit Fund", "allow_giving", "portal/pledge"),
			("Cit People Settings", "member_directory", "portal/personal-details"),
			("Portal Settings", "members_can_change_attendance", "portal/attendance"),
		):
			self.assertIn(route, routes(published, doctype, fieldname), (doctype, fieldname))
		# These pages leave out the time of an all-day event, ask a guest to sign in, or only look up what to show.
		for doctype, fieldname, route in (
			("Cit Event", "all_day", "bulletins"),
			("Cit Group", "requires_approval", "find-a-group"),
			("Cit Check-In Settings", "security_codes", "check-in-kiosk"),
			("Cit People Settings", "member_directory", "portal/directory"),
		):
			self.assertNotIn(route, routes(published, doctype, fieldname), (doctype, fieldname))
		for doctype, fieldname in (
			("Cit Event", "publish"),
			("Cit Missionary", "sensitive"),
			("Cit Person", "is_deceased"),
			("User", "enabled"),
		):
			self.assertEqual(routes(published, doctype, fieldname), [], (doctype, fieldname))

	def test_every_page_of_a_shown_checkbox_still_reads_it(self):
		published = published_field_map()
		for (doctype, fieldname), pages in SHOWN_CHECKBOXES.items():
			self.assertEqual(frappe.get_meta(doctype).get_field(fieldname).fieldtype, "Check", fieldname)
			self.assertLessEqual(pages, set(routes(published, doctype, fieldname)), (doctype, fieldname))

	def test_a_table_shows_where_a_page_reads_its_rows(self):
		published = published_field_map()
		for doctype, fieldname, route in (
			("Cit Event", "attendance", "portal/attendance"),
			("Cit Event", "team_needs", "portal/ministry-team"),
			("Cit Group", "members", "portal/groups"),
			("Cit Person", "emails", "portal/groups"),
			("Cit Person", "phones", "portal/directory"),
			("Cit Sermon", "slides", "sermon-presentation"),
			("About Us Settings", "team_members", "about"),
		):
			self.assertIn(route, routes(published, doctype, fieldname), (doctype, fieldname))
		# The kiosk looks a phone number up, Group Files asks which groups are the member's own, and a
		# visitor to /register types the names of the people who come.
		for doctype, fieldname, route in (
			("Cit Person", "phones", "check-in-kiosk"),
			("Cit Group", "members", "portal/group-files"),
			("Cit Event Sign-Up", "attendees", "register"),
		):
			self.assertNotIn(route, routes(published, doctype, fieldname), (doctype, fieldname))

	def test_every_table_listed_by_hand_exists(self):
		scanned = {source["route"] for source, _code in code_sources()} | {
			source["route"] for source, _doctype, _fieldname in web_form_entries()
		}
		for source, doctype, fieldname in TABLES_SHOWN:
			self.assertIn(frappe.get_meta(doctype).get_field(fieldname).fieldtype, table_fields, fieldname)
			self.assertIn(source["route"], scanned)

	def test_a_read_of_table_rows_names_their_form(self):
		rows = 'frappe.get_all("Cit Phone Number", filters={"parenttype": "Cit Family"}, fields=["phone_number"])'
		# The code of the member app comes with single quotes (portal_page_code).
		for code in (rows, rows.replace('"', "'")):
			self.assertEqual(tables_read_in("Cit Phone Number", code), {("Cit Family", "phones")})
		# Several forms have phone numbers, and this call names none of them.
		self.assertEqual(tables_read_in("Cit Phone Number", rows.replace("Cit Family", "")), set())
		# This call only looks up whose number it is.
		self.assertEqual(tables_read_in("Cit Phone Number", rows.replace("phone_number", "parent")), set())
		# Only an Event has team needs.
		needs = 'frappe.get_all("Cit Event Team Need", filters={"parent": event}, fields=["position"])'
		self.assertEqual(tables_read_in("Cit Event Team Need", needs), {("Cit Event", "team_needs")})

	def test_fields_read_on_every_page(self):
		published = published_field_map()
		for fieldname in ("church_name", "founding_date", "address", "abbreviation"):
			self.assertIn(SITE_WIDE_SOURCE, published["Cit Church"].get(fieldname, []), fieldname)
		self.assertNotIn("old_parent", published["Cit Church"])

	def test_fields_sent_by_guest_apis(self):
		sent = routes(published_field_map(), "Cit Missionary", "geolocation")
		self.assertTrue(any(route.startswith("api/method/") for route in sent), sent)

	def test_fields_read_by_a_www_page(self):
		# www/calendar.py lists the Event fields it sends to the browser.
		self.assertIn("calendar", routes(published_field_map(), "Cit Event", "event_name"))

	def test_a_page_in_a_www_subfolder_has_its_own_route(self):
		# A folder's index is the folder's own page.
		with tempfile.TemporaryDirectory() as folder:
			studies = Path(folder) / "studies"
			studies.mkdir()
			for name in ("index.py", "index.html", "lesson_notes.py"):
				(studies / name).write_text("")

			pages = www_routes(Path(folder))

		self.assertEqual(
			{route: {path.name for path in paths} for route, paths in pages.items()},
			{"studies": {"index.py", "index.html"}, "studies/lesson-notes": {"lesson_notes.py"}},
		)

	def test_a_page_template_and_its_python_are_one_route(self):
		pages = www_routes(www_directory())
		self.assertEqual(
			{path.name for path in pages["find-a-group"]},
			{"find_a_group.py", "find-a-group.html"},
		)

	def test_fields_shown_by_a_published_web_form(self):
		published = published_field_map()
		self.assertIn("connection-card", routes(published, "Cit Connection Card", "how_heard"))
		self.assertIn("connection-card", routes(published, "Cit People Settings", "adult_age"))
		self.assertIn("prayer-request-anonymous", routes(published, "Cit Prayer Request", "request"))

	def test_the_cached_map_is_the_scanned_map_until_it_is_cleared(self):
		clear_published_field_cache()
		self.addCleanup(clear_published_field_cache)
		scanned = published_field_map()

		self.assertEqual(published_field_map(use_cache=True), scanned)
		self.assertIsNotNone(frappe.cache.get_value(CACHE_KEY))
		with patch("churchit.cit_website.published_fields.code_sources") as scan:
			self.assertEqual(published_field_map(use_cache=True), scanned)
		scan.assert_not_called()

		clear_published_field_cache()
		self.assertIsNone(frappe.cache.get_value(CACHE_KEY))

	def test_web_forms_are_read_with_two_queries_whatever_their_number(self):
		with patch.object(frappe, "get_all", wraps=frappe.get_all) as read:
			list(web_form_entries())
		tables = [call.args[0] for call in read.call_args_list]
		self.assertEqual(tables.count("Web Form Field"), 1)
		self.assertEqual(tables.count("Web Form List Column"), 1)

	def test_the_title_of_a_record_on_an_event_schedule_is_members_only(self):
		"""A schedule row shows the title of the record it links to, read through a doctype in a variable."""
		person = make_person("_Test Schedule", "Intercessor").name
		prayer = frappe.get_doc({"doctype": "Cit Prayer", "person": person, "date": "2031-05-01"})
		prayer.insert(ignore_permissions=True)
		make_event("_Test Schedule Badge", schedule=[{"item_type": "Cit Prayer", "item": prayer.name}])

		sources = published_field_map()["Cit Prayer"]["title"]

		self.assertEqual({source["route"] for source in sources}, {"bulletins", "portal/ministry-team"})
		self.assertEqual({source["access"] for source in sources}, {MEMBERS})

	def test_fields_read_through_an_included_template(self):
		# The member app's Giving Statements page renders the statement body, which calls the
		# statement_header jinja method.
		published = published_field_map()
		self.assertIn("portal/statements", routes(published, "Cit Giving Statement", "total_amount"))
		self.assertIn("portal/statements", routes(published, "Cit Church", "tax_id"))

	def test_fields_read_through_an_imported_helper(self):
		# The app's Preferences page reads each purpose and the church's name through
		# cit_communications.preferences.
		published = published_field_map()
		self.assertIn("portal/preferences", routes(published, "Cit Church", "church_name"))
		self.assertIn("portal/preferences", routes(published, "Cit Communication Purpose", "description"))

	def test_every_page_of_the_member_app_is_scanned(self):
		"""A page added to the app later is scanned under its own route. Its Bible reads through the /bible page."""
		scanned = {source["route"] for source, _ in code_sources() if source["route"].startswith("portal")}
		self.assertEqual(scanned, {"portal"} | {f"portal/{page}" for page in APP_PAGES - {"bible"}})

	def test_a_page_of_the_member_app_shows_only_what_its_own_endpoints_read(self):
		"""One module of churchit/portal serves these pages, and the browser names the page of a comment."""
		published = published_field_map()
		prayer, community, alms = "prayer-request", "community-prayer-requests", "alms-request"
		for doctype, fieldname, pages in (
			("Cit Care Request", "urgency", {"care-request"}),
			("Cit Alms Request", "amount", {alms}),
			("Cit Prayer Request", "recipient_name", {prayer, community}),
			("Comment", "content", {prayer, community, alms}),
		):
			expected = {f"portal/{page}" for page in pages}
			self.assertEqual(set(routes(published, doctype, fieldname)), expected, (doctype, fieldname))

	def test_the_community_page_shows_neither_who_asked_nor_who_prayed(self):
		"""It sends a comment to the requester, finds the member's own prayers and shows a comment's content."""
		published = published_field_map()
		for doctype, fieldname in (
			("Cit Prayer Request", "requestor"),
			("Cit Prayer", "person"),
			("Cit Prayer", "date"),
			("Cit Prayer", "content"),
		):
			self.assertNotIn(
				"portal/community-prayer-requests", routes(published, doctype, fieldname), fieldname
			)

	def test_the_people_of_a_missionary_show_on_no_page(self):
		"""The bulletin prints the people of each church role, which a Missionary table is named like."""
		self.assertEqual(routes(published_field_map(), "Cit Missionary", "people"), [])

	def test_every_condition_on_another_page_is_one_that_the_scan_reads(self):
		"""`is_on("<page>")` stands alone in a condition, or the scan counts the part behind it as always shown."""
		for source, code in portal_api_sources():
			for node in ast.walk(ast.parse(code)):
				condition = node if isinstance(node, ast.BoolOp) else getattr(node, "test", None)
				if condition and "is_on('" in (text := ast.unparse(condition)):
					self.assertRegex(text, r"^is_on\('[\w-]+'\)$", source["title"])

	def test_every_www_page_is_scanned(self):
		"""A page added under www/ later is scanned without touching the scanner."""
		scanned = {source["route"] for source, _ in code_sources()}
		pages = www_routes(www_directory())
		self.assertTrue(pages)
		for route in pages:
			self.assertIn(route, scanned, route)

	def test_every_published_web_form_is_scanned(self):
		"""A web form published later is scanned without touching the scanner."""
		scanned = {source["route"] for source, _, _ in web_form_entries()}
		forms = frappe.get_all(
			"Web Form", filters={"published": 1, "module": ("like", "Cit%")}, pluck="route"
		)
		self.assertTrue(forms)
		for route in forms:
			self.assertIn(route, scanned, route)

	def test_frappe_draws_each_label_where_the_badge_looks_for_it(self):
		"""published_fields_indicator.js puts its badge in these labels, and only after Frappe draws the fields."""
		form = Path(frappe.get_app_path("frappe", "public", "js", "frappe", "form"))
		for control in ("base_input", "check"):
			self.assertIn("this.label_area = ", (form / "controls" / f"{control}.js").read_text(), control)
		self.assertRegex(
			(form / "grid.js").read_text(), r'<div class="grid-field">\s*<label class="control-label">'
		)
		script = Path(
			frappe.get_app_path("churchit", "public", "js", "published_fields_indicator.js")
		).read_text()
		for part in (
			"field.label_area",
			'$(field.grid.wrapper).children(".control-label")',
			"field.set_label()",
			"frappe.timeout(0)",
		):
			self.assertIn(part, script)

	def test_a_page_built_from_the_church_s_blocks_shows_what_the_blocks_read(self):
		page = frappe.get_doc(
			{
				"doctype": "Web Page",
				"title": "_Test Blocks Page",
				"route": "_test-blocks-page",
				"published": 1,
				"content_type": "Page Builder",
				"page_blocks": [{"web_template": "Church Sermons", "web_template_values": "{}"}],
			}
		).insert(ignore_permissions=True)
		self.addCleanup(frappe.delete_doc, "Web Page", page.name, force=True)

		shown = published_field_map()
		self.assertIn(page.route, routes(shown, "Cit Sermon", "title"))
		self.assertIn(page.route, routes(shown, "Cit Event", "event_name"), "a block's helpers count too")

	def test_a_page_that_sends_every_guest_to_login_is_members_only(self):
		access = {source["route"]: source["access"] for source, _ in code_sources()}
		self.assertEqual(access["bulletins"], MEMBERS)
		self.assertEqual(access["member-portal"], MEMBERS)
		self.assertEqual(access["calendar"], PUBLIC)
		# /give sends guests to login only while anonymous giving is off, so it still serves them.
		self.assertEqual(access["give"], PUBLIC)

	def test_a_web_form_is_members_only_when_it_needs_a_login(self):
		self.assertEqual(web_form_access(frappe._dict(login_required=1, key_required=0)), MEMBERS)
		access = {source["route"]: source["access"] for source, _, _ in web_form_entries()}
		self.assertEqual(access["prayer-request-anonymous"], PUBLIC)

	def test_no_doctype_renders_itself_on_the_web(self):
		"""A web view renders a record from its own template, which nothing scans."""
		with_web_view = frappe.get_all(
			"DocType", filters={"module": ("like", "Cit%"), "has_web_view": 1}, pluck="name"
		)
		self.assertEqual(
			with_web_view,
			[],
			"a doctype with a web view shows fields no source in code_sources() reads; "
			"scan its templates/ folder there before turning one on",
		)

	def test_public_pages_read_records_through_scannable_apis(self):
		"""The badge is read off the page's own code, so the page must read records in the open."""
		sources = list(code_sources())
		self.assertTrue(sources)
		for source, code in sources:
			for unscannable in ("frappe.qb", "frappe.db.sql"):
				self.assertNotIn(
					unscannable,
					code,
					f"{source['route']} reads records with {unscannable}, which the published-field "
					"scanner cannot follow; use frappe.get_all/get_list or extend it",
				)

	def test_my_household_and_the_member_directory_are_members_only(self):
		access = {source["route"]: source["access"] for source, _ in code_sources()}
		self.assertEqual(access["portal/household"], MEMBERS)
		self.assertEqual(access["portal/directory"], MEMBERS)

	def test_fields_shown_on_a_song_slide(self):
		published = published_field_map()
		for doctype, fieldname in (
			("Cit Song", "title"),
			("Cit Song", "copyright"),
			("Cit Song", "ccli"),
			("Cit Slide", "content"),
			("Cit Slide", "background_image"),
			("Cit Church", "ccli_license_number"),
		):
			self.assertIn(
				{"title": "Sermon Presentation", "route": "sermon-presentation", "access": PUBLIC},
				published[doctype][fieldname],
				(doctype, fieldname),
			)
		for fieldname in ("arrangements", "media"):
			self.assertNotIn("sermon-presentation", routes(published, "Cit Song", fieldname), fieldname)

	def test_fields_shown_on_my_household(self):
		published = published_field_map()
		for doctype, fieldname in (
			("Cit Family", "family_name"),
			("Cit Family", "photo"),
			("Cit Family Members", "member"),
			("Cit Family Members", "household_role"),
			("Cit Person", "display_name"),
			("Cit Person", "age"),
			("Address", "address_line1"),
			("Address", "city"),
		):
			self.assertIn("portal/household", routes(published, doctype, fieldname), (doctype, fieldname))

	def test_no_page_shows_a_pickup_restriction(self):
		"""Pages follow a restriction but never show it, so no badge may tell staff that they do."""
		self.assertNotIn("Cit Pickup Restriction", published_field_map())

	def test_fields_shown_in_the_member_directory(self):
		published = published_field_map()
		for doctype, fieldname in (
			("Cit Person", "first_name"),
			("Cit Person", "nickname"),
			("Cit Person", "last_name"),
			("Cit Person", "photo"),
			("Cit Person", "birth_month"),
			("Cit Person", "birth_day"),
			("Cit Family", "photo"),
			("Cit Email Address", "email_address"),
			("Cit Phone Number", "phone_number"),
			("Address", "address_line1"),
			("Address", "city"),
		):
			self.assertIn("portal/directory", routes(published, doctype, fieldname), (doctype, fieldname))

	def test_the_birthday_directory_and_ai_choices_show_on_personal_details(self):
		published = published_field_map()
		for fieldname in (
			"birthday",
			"hide_from_directory",
			"share_email",
			"share_birthday",
			"exclude_from_ai",
		):
			self.assertIn("portal/personal-details", routes(published, "Cit Person", fieldname), fieldname)

	def test_the_memorize_page_shows_the_word_mistakes_to_members(self):
		self.assertIn(
			"portal/memorize", routes(published_field_map(), "Cit Bible Memory Item", "word_mistakes")
		)

	def test_a_key_only_web_form_shows_its_record_to_the_link_holder_only(self):
		access = {source["route"]: source["access"] for source, _, _ in web_form_entries()}
		self.assertEqual(access["update-your-details"], LINK_HOLDERS)
		self.assertEqual(web_form_access(frappe._dict(login_required=1, key_required=1)), MEMBERS)
		self.assertIn("update-your-details", routes(published_field_map(), "Cit Person", "alergies"))


class TestBadgeReach(RollbackEachTest):
	"""The desk badge: each field's pages as visitors reach them now."""

	def setUp(self):
		super().setUp()
		sync_page_switches()
		self.set_features()

	def set_features(self, closed=0, off_routes=()):
		features = frappe.get_single("Cit Features")
		for field in MODULE_FIELDS:
			features.set(field, 1)
		for row in features.website_pages:
			row.enabled = row.route not in off_routes
		features.disable_public_website = closed
		features.save()

	def get_access(self, doctype, fieldname):
		sources = get_reachable_field_map().get(doctype, {}).get(fieldname, [])
		return {source["route"]: source["access"] for source in sources}

	def test_a_page_that_is_off_shows_no_field(self):
		self.assertEqual(self.get_access("Cit Sermon", "sermon_date").get("podcast"), PUBLIC)

		self.set_features(off_routes=("podcast.xml",))
		self.assertNotIn("podcast", self.get_access("Cit Sermon", "sermon_date"))

	def test_a_page_of_the_member_app_that_is_off_shows_no_field(self):
		self.assertEqual(self.get_access("Cit Care Request", "urgency"), {"portal/care-request": MEMBERS})

		self.set_features(off_routes=("care-request",))
		self.assertEqual(self.get_access("Cit Care Request", "urgency"), {})
		self.assertIn("portal/alms-request", self.get_access("Cit Alms Request", "amount"))

	def test_the_member_directory_follows_its_switch_in_people_settings_too(self):
		for is_directory_on in (True, False):
			frappe.db.set_single_value("Cit People Settings", "member_directory", int(is_directory_on))
			access = self.get_access("Cit Person", "first_name")
			self.assertEqual("portal/directory" in access, is_directory_on)
			self.assertIn("portal/personal-details", access)

	def test_the_locations_page_exists_only_with_more_than_one_church(self):
		for has_branches in (True, False):
			set_multi_church(has_branches)
			access = self.get_access("Cit Church", "church_name")
			self.assertEqual("locations" in access, has_branches)
			self.assertIn("calendar", access)

	def test_preferences_shows_the_email_and_phone_while_my_details_is_off(self):
		self.set_features(off_routes=("personal-details",))
		for fieldname in ("emails", "phones"):
			access = self.get_access("Cit Person", fieldname)
			self.assertEqual(access.get("portal/preferences"), MEMBERS, fieldname)
			self.assertNotIn("portal/personal-details", access, fieldname)

	def test_a_part_of_a_page_that_needs_another_page_goes_with_that_page(self):
		parts = (
			("portal", "announcements", "Cit Bulletin", "announcements"),
			("portal", "community-prayer-requests", "Cit Prayer Request", "request"),
			("portal", "household", "Cit Family", "members"),
			("portal", "ministry-team", "Cit Ministry Team Assignment", "position"),
			("portal/groups", "group-files", "Cit Group File", "title"),
		)
		for route, needed, doctype, fieldname in parts:
			self.assertIn(route, self.get_access(doctype, fieldname), needed)

		for route, needed, doctype, fieldname in parts:
			with patch("churchit.cit_website.published_fields.get_switched_off_pages", return_value={needed}):
				self.assertNotIn(route, self.get_access(doctype, fieldname), needed)
				self.assertIn("portal", self.get_access("Cit Church", "church_name"), needed)

	def test_a_field_names_each_page_once(self):
		for doctype, fields in get_reachable_field_map().items():
			for fieldname, sources in fields.items():
				pages = [(source["title"], source["route"]) for source in sources]
				self.assertEqual(len(pages), len(set(pages)), (doctype, fieldname))

	def test_with_the_website_off_only_members_see_a_page_behind_the_login(self):
		self.set_features(closed=1)

		sermon_date = self.get_access("Cit Sermon", "sermon_date")
		self.assertEqual(sermon_date.get("podcast"), PUBLIC)
		self.assertEqual(sermon_date.get("sermon"), MEMBERS)
		self.assertEqual(sermon_date.get("sermon-presentation"), MEMBERS)
		self.assertNotIn("beliefs", self.get_access("Cit Belief", "title"))
