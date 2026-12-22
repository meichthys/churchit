# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The site as an installable app: manifest, head tags, service worker, offline page."""

import json
from pathlib import Path
from unittest.mock import patch

import frappe
from frappe.tests.test_api import make_request
from frappe.tests.utils import FrappeTestCase
from frappe.utils import get_test_client, set_request
from frappe.website.serve import get_response
from frappe.website.utils import WEBSITE_PAGE_CACHE_PREFIX, delete_page_cache

from churchit.church_scope import root_church
from churchit.cit_website import pwa
from churchit.cit_website.context import update_website_context
from churchit.cit_website.palette import get_theme_color
from churchit.patches.after_install import DEFAULT_CHURCH_NAME
from churchit.tests.helpers import (
	RollbackEachTest,
	ensure_user,
	force_single_church,
	forget_website_settings,
	set_multi_church,
	use_the_starter_church_name,
)

PUBLIC = Path(frappe.get_app_path("churchit", "public"))


def serve(path):
	set_request(method="GET", path=path)
	response = get_response(path)
	return response, response.get_data(as_text=True)


class TestManifest(FrappeTestCase):
	def test_names_come_from_the_church(self):
		use_the_starter_church_name()
		manifest = pwa.get_manifest()
		self.assertEqual(manifest["name"], DEFAULT_CHURCH_NAME)
		self.assertEqual(manifest["short_name"], DEFAULT_CHURCH_NAME, "it fits on a home screen")

	def test_a_long_church_name_gets_the_abbreviation_as_its_short_name(self):
		church = frappe._dict(church_name="Grace Community Church", abbreviation="GCC")
		with patch.object(pwa, "get_church", return_value=church):
			self.assertEqual(pwa.app_names(), ("Grace Community Church", "GCC"))

		church.abbreviation = None
		with patch.object(pwa, "get_church", return_value=church):
			self.assertEqual(pwa.app_names(), ("Grace Community Church", "Grace Community Church"))

	def test_opens_through_the_start_route_in_its_own_window(self):
		manifest = pwa.get_manifest()
		self.assertEqual(manifest["start_url"], pwa.START_URL)
		self.assertEqual(manifest["scope"], "/")
		self.assertEqual(manifest["display"], "standalone")

	def test_keeps_the_identity_of_apps_installed_before_the_start_route(self):
		"""Without an id a browser names the app by its start_url, which was /portal."""
		self.assertEqual(pwa.get_manifest()["id"], "/portal")

	def test_shortcuts_leave_out_switched_off_pages(self):
		with patch.object(pwa, "get_switched_off_pages", return_value={"give"}):
			urls = [shortcut["url"] for shortcut in pwa.get_manifest()["shortcuts"]]
		self.assertIn("/calendar", urls)
		self.assertNotIn("/give", urls)

	def test_every_icon_ships_with_the_app(self):
		for icon in pwa.get_manifest()["icons"]:
			self.assertTrue((PUBLIC / icon["src"].removeprefix("/assets/churchit/")).is_file(), icon["src"])
		self.assertIn("maskable", [icon.get("purpose") for icon in pwa.ICONS])
		self.assertTrue((PUBLIC / "icons/pwa/badge-96.png").is_file())

	def test_is_served_as_json_at_the_linked_url(self):
		response, body = serve(pwa.MANIFEST_URL)
		self.assertEqual(response.status_code, 200)
		self.assertEqual(response.mimetype, "application/json")
		self.assertEqual(json.loads(body)["start_url"], pwa.START_URL)


class TestManifestPageCache(RollbackEachTest):
	"""Frappe's page cache serves the manifest until the church changes."""

	def setUp(self):
		super().setUp()
		# Developer mode keeps every page out of the cache.
		conf = patch.dict(frappe.conf, {"developer_mode": 0, "disable_website_cache": 0})
		conf.start()
		self.addCleanup(conf.stop)
		# Another test may leave Frappe's no_cache flag on.
		self.addCleanup(setattr, frappe.local, "no_cache", getattr(frappe.local, "no_cache", False))
		frappe.local.no_cache = False
		delete_page_cache(pwa.MANIFEST_PATH)
		self.addCleanup(delete_page_cache, pwa.MANIFEST_PATH)

	def cached(self):
		return frappe.cache.get_value(WEBSITE_PAGE_CACHE_PREFIX + pwa.MANIFEST_PATH)

	def test_a_church_rename_reaches_the_cached_manifest(self):
		force_single_church()
		serve(pwa.MANIFEST_URL)
		self.assertTrue(self.cached())

		church = frappe.get_doc("Cit Church", root_church())
		church.church_name = "_Test Renamed Church"
		church.save()
		self.assertIsNone(self.cached())
		_response, body = serve(pwa.MANIFEST_URL)
		self.assertEqual(json.loads(body)["name"], "_Test Renamed Church")

	def test_with_branches_each_visitor_gets_their_own(self):
		set_multi_church(True)
		serve(pwa.MANIFEST_URL)
		self.assertIsNone(self.cached())


class TestHeadTags(FrappeTestCase):
	def test_the_tags_are_put_in_the_head_ahead_of_the_theme_script(self):
		context = frappe._dict({})
		with patch.object(frappe.local, "path", "about", create=True):
			update_website_context(context)
		self.assertTrue(context.head_html.startswith(f'<link rel="manifest" href="{pwa.MANIFEST_URL}">'))
		self.assertLess(context.head_html.index("apple-touch-icon"), context.head_html.index("<script>"))

	def test_theme_color_carries_both_modes_for_the_switch(self):
		self.assertIn(
			'<meta name="theme-color" content="#fcfaf5" data-light="#fcfaf5" data-dark="#191714">',
			pwa.head_tags(pwa.APP_THEME_COLOR),
		)

	def test_the_browser_takes_the_paper_of_the_website_theme(self):
		frappe.local.website_settings = frappe._dict(website_theme="Standard")
		self.addCleanup(forget_website_settings)
		self.assertEqual(pwa.get_website_theme_color(), pwa.STANDARD_THEME_COLOR)
		self.assertEqual(pwa.get_app_theme_color(), pwa.APP_THEME_COLOR)

		frappe.local.website_settings = frappe._dict(website_theme="Harbor")
		self.assertEqual(pwa.get_website_theme_color(), get_theme_color())
		self.assertEqual(pwa.get_app_theme_color(), get_theme_color())

	def test_ios_gets_the_short_name(self):
		use_the_starter_church_name()
		self.assertIn(
			f'<meta name="apple-mobile-web-app-title" content="{DEFAULT_CHURCH_NAME}">',
			pwa.head_tags(pwa.STANDARD_THEME_COLOR),
		)


class TestServiceWorker(FrappeTestCase):
	def test_is_served_as_a_script_from_the_site_root(self):
		response, body = serve("/sw.js")
		self.assertEqual(response.status_code, 200)
		self.assertEqual(response.mimetype, "text/javascript")
		self.assertIn('addEventListener("fetch"', body)

	def test_the_answer_holds_no_cookies(self):
		"""WebKit asks for a newer worker without cookies. A guest's cookies in the answer would sign the
		member out."""
		client = get_test_client(use_cookies=False)
		# As on a live site, where a second guest gets the page that Frappe built for the first.
		with patch("frappe.website.utils.can_cache", side_effect=lambda no_cache=False: not no_cache):
			for _guest in range(2):
				response = make_request(client.get, ("/sw.js",), {})
				self.assertEqual(response.status_code, 200)
				self.assertNotIn("Set-Cookie", response.headers)

	def test_leaves_api_calls_to_the_browser(self):
		"""Firefox cuts off a navigation its worker waits on for over a minute, such as a large PDF."""
		_response, body = serve("/sw.js")
		self.assertIn('pathname.startsWith("/api/")', body)
		self.assertIn('event.request.mode === "navigate" && !isApiCall', body)

	def test_the_offline_page_it_precaches_stands_on_its_own(self):
		use_the_starter_church_name()
		response, body = serve("/offline")
		self.assertEqual(response.status_code, 200)
		self.assertIn("You're offline", body)
		self.assertIn(DEFAULT_CHURCH_NAME, body)
		self.assertNotIn("website.bundle", body, "must render with nothing else cached")

	def test_registration_and_the_install_card_are_on_the_website_and_the_desk(self):
		for scripts, styles in (("web_include_js", "web_include_css"), ("app_include_js", "app_include_css")):
			self.assertIn("/assets/churchit/js/pwa.js", frappe.get_hooks(scripts))
			self.assertIn("/assets/churchit/css/pwa.css", frappe.get_hooks(styles))

	def test_notifications_carry_the_status_bar_badge(self):
		_response, body = serve("/sw.js")
		self.assertIn("badge: BADGE_ICON", body)


class TestInstallOffer(RollbackEachTest):
	def test_is_on_by_default(self):
		self.assertIn('<meta name="churchit-offer-install" content="1">', pwa.install_tags())

	def test_the_church_can_switch_it_off_and_keep_the_app_installable(self):
		frappe.db.set_single_value("Cit Features", "offer_app_install", 0)
		tags = pwa.install_tags()
		self.assertNotIn("churchit-offer-install", tags)
		self.assertIn(f'<link rel="manifest" href="{pwa.MANIFEST_URL}">', tags)

	def test_the_desk_boot_carries_the_install_tags_without_the_website_theme_color(self):
		bootinfo = frappe._dict()
		pwa.extend_bootinfo(bootinfo)
		self.assertEqual(bootinfo.pwa_install_tags, pwa.install_tags())
		self.assertNotIn("theme-color", bootinfo.pwa_install_tags)

	def test_names_the_app_for_the_install_card(self):
		use_the_starter_church_name()
		self.assertIn(f'<meta name="application-name" content="{DEFAULT_CHURCH_NAME}">', pwa.install_tags())


class TestAppStart(RollbackEachTest):
	def location(self, user):
		frappe.set_user(user)
		response, _body = serve(pwa.START_URL)
		self.assertEqual(
			response.status_code, 302, "a browser keeps a 301, but the answer depends on the user"
		)
		return response.headers["Location"]

	def test_opens_the_desk_for_staff(self):
		self.assertTrue(self.location("Administrator").endswith(pwa.DESK_URL))

	def test_opens_the_portal_for_members(self):
		member = ensure_user("_test_app_member@example.com", "App Member")
		self.assertTrue(self.location(member).endswith(pwa.PORTAL_URL))

	def test_sends_a_guest_to_log_in_and_back(self):
		self.assertTrue(self.location("Guest").endswith("/login?redirect-to=/app-start"))
