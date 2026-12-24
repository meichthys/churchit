# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""What the website context hook adds to every page."""

import subprocess
import sys
from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import set_request
from frappe.website.serve import get_response
from frappe.website.utils import get_portal_sidebar_items

from churchit.cit_finances.doctype.cit_giving_settings.cit_giving_settings import CitGivingSettings
from churchit.cit_website.context import FONTS_LINK, MEMBER_APP_PAGE, PORTAL_URL, update_website_context
from churchit.patches.after_install import DEFAULT_CHURCH_NAME
from churchit.tests.helpers import (
	RollbackEachTest,
	ensure_root_church,
	ensure_user,
	force_single_church,
	forget_website_settings,
	make_branch,
	set_multi_church,
	use_the_starter_church_name,
)


def menu():
	return [{"label": "My Account", "url": "/me"}, {"label": "Log out", "url": "/logout"}]


def serve(path):
	"""The HTML of the page at *path*."""
	frappe.local.form_dict = frappe._dict()
	set_request(method="GET", path=path)
	return get_response(path).get_data(as_text=True)


def labels_for(user):
	frappe.set_user(user)
	context = frappe._dict({"post_login": menu()})
	update_website_context(context)
	return [item["label"] for item in context.post_login]


class TestPortalMenuLink(FrappeTestCase):
	def tearDown(self):
		frappe.set_user("Administrator")

	def test_staff_get_a_portal_link(self):
		# The reason this exists: Frappe's own /me Portal link is hidden from
		# System Users, which is what every staff account is.
		self.assertEqual(labels_for("Administrator"), ["Member Portal", "My Account", "Log out"])

	def test_guests_do_not(self):
		self.assertEqual(labels_for("Guest"), ["My Account", "Log out"])

	def test_link_is_not_added_twice(self):
		frappe.set_user("Administrator")
		context = frappe._dict({"post_login": menu()})
		update_website_context(context)
		update_website_context(context)
		urls = [item["url"] for item in context.post_login]
		self.assertEqual(urls.count(PORTAL_URL), 1)

	def test_a_context_without_a_user_menu_is_left_alone(self):
		frappe.set_user("Administrator")
		context = frappe._dict({})
		update_website_context(context)
		self.assertIsNone(context.get("post_login"))


class TestPortalSidebar(FrappeTestCase):
	def tearDown(self):
		frappe.set_user("Administrator")
		frappe.local.form_dict = frappe._dict()

	def test_a_website_page_with_a_sidebar_shows_the_whole_menu(self):
		# The member pages are in the member app; /bible keeps the website's sidebar for a member.
		frappe.set_user(ensure_user("_test_sidebar_member@example.com", "_Test Sidebar Member"))
		menu = get_portal_sidebar_items()
		self.assertTrue(menu)

		html = serve("bible")

		self.assertIn('class="web-sidebar"', html)
		self.assertIn(f'href="{PORTAL_URL}"', html)
		# Lead a Group shows only to a group leader.
		for link in menu:
			if link.route.strip("/") != "group-leader":
				self.assertIn(f'href="/{link.route.lstrip("/")}"', html)
		self.assertNotIn('href="/group-leader"', html)

	def test_relative_routes_are_made_absolute(self):
		# "bible" seen from /prayer-request/new would be /prayer-request/bible
		context = frappe._dict(
			show_sidebar=1,
			sidebar_items=[
				{"title": "Bible", "route": "bible"},
				{"title": "My Account", "route": "/me"},
				{"title": "Elsewhere", "route": "https://example.com/give"},
			],
		)
		update_website_context(context)
		self.assertEqual(
			[item["route"] for item in context.sidebar_items],
			[PORTAL_URL, "/bible", "/me", "https://example.com/give"],
		)

	def test_the_menu_starts_at_the_portal_home_for_a_signed_in_visitor(self):
		def routes(**context):
			context = frappe._dict(
				show_sidebar=1, sidebar_items=[{"title": "Bible", "route": "/bible"}], **context
			)
			update_website_context(context)
			return [item["route"] for item in context.sidebar_items]

		self.assertEqual(routes(), [PORTAL_URL, "/bible"])
		self.assertEqual(routes(website_sidebar="_Test Own Sidebar"), ["/bible"], "a page's own menu stays")
		self.assertEqual(routes(web_form_doc={"website_sidebar": "_Test Own Sidebar"}), ["/bible"])

		frappe.set_user("Guest")
		self.assertEqual(routes(), ["/bible"])

	def test_a_page_without_a_sidebar_is_left_alone(self):
		context = frappe._dict()
		update_website_context(context)
		self.assertIsNone(context.get("sidebar_items"))


class TestFileRoutes(FrappeTestCase):
	def test_a_file_gets_no_menu_or_head_tags(self):
		for path in ("sw.js", "website_script.js", "manifest.json"):
			context = frappe._dict(path=path, post_login=menu(), show_sidebar=1)
			update_website_context(context)
			self.assertEqual(context, frappe._dict(path=path, post_login=menu(), show_sidebar=1), path)

	def test_a_page_whose_route_holds_a_dot_still_gets_them(self):
		context = frappe._dict(path="sermon/john-3.16", post_login=menu())
		update_website_context(context)
		self.assertEqual(context.post_login[0]["url"], PORTAL_URL)
		self.assertIn("head_html", context)


class TestDesk(FrappeTestCase):
	def test_the_desk_gets_none_of_the_website_context(self):
		context = frappe._dict(path="desk", post_login=menu(), show_sidebar=1)
		update_website_context(context)
		self.assertEqual(context, frappe._dict(path="desk", post_login=menu(), show_sidebar=1))


class TestBrandHtml(FrappeTestCase):
	def test_church_name_fills_the_navbar_brand(self):
		use_the_starter_church_name()
		context = frappe._dict({})
		update_website_context(context)
		self.assertEqual(context.brand_html, f"<span>{DEFAULT_CHURCH_NAME}</span>")

	def test_an_admin_set_brand_html_is_left_alone(self):
		# a church that configured its own logo/brand keeps it
		context = frappe._dict({"brand_html": "<img src='/files/logo.png'>"})
		update_website_context(context)
		self.assertEqual(context.brand_html, "<img src='/files/logo.png'>")


class TestThemeModeScript(FrappeTestCase):
	def test_the_script_is_put_in_the_head(self):
		context = frappe._dict({})
		update_website_context(context)
		self.assertTrue(context.head_html.endswith("</script>"))
		self.assertIn("churchit-theme-mode", context.head_html)

	def test_a_church_set_head_html_stays_in_front_of_it(self):
		context = frappe._dict({"head_html": '<meta name="x" content="y">'})
		update_website_context(context)
		self.assertTrue(context.head_html.startswith('<meta name="x" content="y"><link rel="manifest"'))


class TestPalette(FrappeTestCase):
	"""The website and the member app take their colors from the website's Website Theme."""

	def setUp(self):
		frappe.local.website_settings = frappe._dict(website_theme="Churchit")
		self.addCleanup(forget_website_settings)

	def test_a_page_carries_the_theme_s_palette(self):
		context = frappe._dict({})
		update_website_context(context)
		self.assertIn('<style id="churchit-palette">', context.head_html)

	def test_the_member_app_gets_the_palette_and_the_fonts(self):
		context = frappe._dict({"path": MEMBER_APP_PAGE})
		update_website_context(context)
		self.assertIn('<style id="churchit-palette">', context.head_html)
		self.assertIn(FONTS_LINK, context.head_html)

	def test_the_standard_theme_adds_no_palette(self):
		frappe.local.website_settings = frappe._dict(website_theme="Standard")
		for path in (None, MEMBER_APP_PAGE):
			context = frappe._dict({"path": path})
			update_website_context(context)
			self.assertNotIn("churchit-palette", context.head_html, path)


class TestBrokenPalette(FrappeTestCase):
	"""A palette.py that fails, or does not load, costs a page its colors and never closes the site."""

	MODULE = "churchit.cit_website.palette"

	def setUp(self):
		frappe.local.website_settings = frappe._dict(website_theme="Churchit")
		self.addCleanup(forget_website_settings)
		self.enterContext(patch.dict(frappe.conf, {"disable_website_cache": 1}))
		frappe.cache.delete_keys("churchit_palette_fault")
		self.addCleanup(frappe.cache.delete_keys, "churchit_palette_fault")
		# What a guest sends with a request.
		self.addCleanup(setattr, frappe.local, "form_dict", frappe.local.form_dict)
		frappe.local.form_dict = frappe._dict(message="_Test private words")

	def test_the_pages_open_and_one_error_log_says_so(self):
		for fault, name in (
			(patch(f"{self.MODULE}.get_website_palette", side_effect=RuntimeError("_Test")), "RuntimeError"),
			(patch.dict("sys.modules", {self.MODULE: None}), "ModuleNotFoundError"),
		):
			with fault, patch("frappe.deferred_insert.deferred_insert") as log:
				for path in ("about", "about", "_test-no-such-page"):
					set_request(method="GET", path=path)
					html = get_response(path).get_data(as_text=True)
					self.assertIn('<meta name="theme-color" content="#ffffff"', html, path)
					self.assertNotIn("churchit-palette", html, path)

			log.assert_called_once()
			row = log.call_args.kwargs["records"]
			self.assertTrue(row["method"].endswith(name), row["method"])
			self.assertIn("pwa.py", row["error"])
			self.assertNotIn("_Test", str(row))

	def test_the_hooks_of_every_request_and_the_member_app_load_without_it(self):
		modules = "churchit.cit_website.context, churchit.www.member_portal"
		code = f"import sys, {modules}; print('{self.MODULE}' in sys.modules)"
		run = subprocess.run([sys.executable, "-c", code], check=True, capture_output=True, text=True)
		self.assertEqual(run.stdout.strip(), "False")


class TestNavbarSwitch(FrappeTestCase):
	def test_the_switch_renders_left_of_the_account_menu(self):
		html = frappe.render_template(
			"templates/includes/navbar/navbar_login.html", {"post_login": [], "hide_login": False}
		)
		self.assertLess(
			html.index("theme-switch"), html.index("btn-login-area"), "frappe's own block follows"
		)
		self.assertIn("#icon-moon", html)

	def test_the_phone_menu_names_the_switch(self):
		html = frappe.render_template(
			"templates/includes/navbar/navbar_login.html", {"post_login": [], "hide_login": False}
		)
		self.assertIn('<span class="theme-switch-moon d-xl-none">Dark mode</span>', html)
		self.assertIn('<span class="theme-switch-sun d-xl-none">Light mode</span>', html)

	def test_the_links_go_into_the_menu_button_below_1200px(self):
		html = frappe.render_template("templates/includes/navbar/navbar.html", {"top_bar_items": []})
		self.assertIn('<nav class="navbar navbar-light navbar-expand-xl">', html)
		self.assertNotIn("navbar-expand-lg", html)
		self.assertIn('id="navbarSupportedContent"', html, "the rest is frappe's own template")


class TestLeafletOnMissions(FrappeTestCase):
	def context_for(self, path):
		self.addCleanup(setattr, frappe.local, "path", getattr(frappe.local, "path", None))
		frappe.local.path = path
		hooks = frappe.get_hooks()
		context = frappe._dict(web_include_js=hooks.web_include_js, web_include_css=hooks.web_include_css)
		update_website_context(context)
		return context

	def test_missions_loads_leaflet_before_its_map_script(self):
		context = self.context_for("missions")
		update_website_context(context)

		scripts = context.web_include_js
		self.assertEqual(scripts.count("leaflet.bundle.js"), 1)
		self.assertLess(
			scripts.index("leaflet.bundle.js"), scripts.index("/assets/churchit/js/missions_map.js")
		)
		self.assertEqual(context.web_include_css.count("leaflet.bundle.css"), 1)
		self.assertNotIn("leaflet.bundle.js", frappe.get_hooks("web_include_js"))

	def test_the_calendar_loads_leaflet_for_its_event_map(self):
		context = self.context_for("calendar")
		self.assertEqual(context.web_include_js.count("leaflet.bundle.js"), 1)
		self.assertEqual(context.web_include_css.count("leaflet.bundle.css"), 1)

	def test_other_pages_do_not_load_leaflet(self):
		self.assertNotIn("leaflet.bundle.js", self.context_for("about").web_include_js)


class TestMultiChurchNavbar(RollbackEachTest):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.root = ensure_root_church()
		set_multi_church(True)
		cls.branch = make_branch("_Test Navbar Branch", "TNB", publish=1)
		frappe.db.set_value("Cit Church", cls.root, "publish", 1)
		cls.addClassCleanup(frappe.clear_cache)

	def setUp(self):
		super().setUp()
		frappe.local.form_dict = frappe._dict()

	def tearDown(self):
		frappe.local.form_dict = frappe._dict()
		super().tearDown()

	def navbar(self, church=None, **values):
		frappe.local.form_dict = frappe._dict(church=church) if church else frappe._dict()
		context = frappe._dict(
			top_bar_items=[
				frappe._dict(label="Home", url="/home", right=1),
				frappe._dict(label="Sermons", url="/sermons", right=1),
			],
			**values,
		)
		update_website_context(context)
		return context

	def test_the_locations_menu_sits_beside_home_and_marks_the_shown_church(self):
		items = self.navbar(self.branch).top_bar_items

		self.assertEqual([item.label for item in items], ["Home", "Sermons", "Locations"])
		labels = [child.label for child in items[-1].child_items]
		self.assertIn("_Test Navbar Branch (selected)", labels)
		self.assertNotIn("_Test Navbar Branch", labels)

	def test_the_body_class_tells_website_css_that_the_bar_holds_locations(self):
		self.assertEqual(self.navbar().body_class, "has-locations-menu")
		self.assertEqual(self.navbar(body_class="my-page").body_class, "my-page has-locations-menu")

	def test_the_menu_rows_of_website_settings_are_left_as_they_are(self):
		context = frappe._dict(top_bar_items=[frappe._dict(label="Home", url="/home", right=1)])
		rows = context.top_bar_items
		update_website_context(context)
		self.assertEqual([row.label for row in rows], ["Home"])

	def test_a_single_church_site_keeps_its_home_link(self):
		force_single_church()
		context = frappe._dict(top_bar_items=[frappe._dict(label="Home", url="/home")])
		update_website_context(context)

		self.assertEqual([item.label for item in context.top_bar_items], ["Home"])
		self.assertIsNone(context.body_class)


class TestGiveLink(RollbackEachTest):
	def give_links(self):
		"""How many navbar and footer links point at /give."""
		context = frappe._dict(
			top_bar_items=[
				frappe._dict(label="Give", url="/give"),
				frappe._dict(label="Sermons", url="/sermons"),
			],
			footer_items=[frappe._dict(label="Give", url="/give")],
		)
		update_website_context(context)
		return [item.get("url") for item in context.top_bar_items + context.footer_items].count("/give")

	def test_the_give_link_shows_only_while_giving_online_is_on(self):
		with patch.object(CitGivingSettings, "get_offered_gateways", return_value=[{"name": "_Test"}]):
			frappe.db.set_single_value("Cit Giving Settings", "enabled", 0)
			self.assertEqual(self.give_links(), 0)

			frappe.db.set_single_value("Cit Giving Settings", "enabled", 1)
			self.assertEqual(self.give_links(), 2)

		with patch.object(CitGivingSettings, "get_offered_gateways", return_value=[]):
			self.assertEqual(self.give_links(), 0)
