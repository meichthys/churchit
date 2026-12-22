# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Page renderers that close the website to guests, turn shipped pages off and guard members-only Web Pages."""

from urllib.parse import urlencode, urlsplit

import frappe
from frappe import N_, _
from frappe.utils import cint, get_url
from frappe.website.page_renderers.base_renderer import BaseRenderer
from frappe.website.page_renderers.not_found_page import NotFoundPage
from frappe.website.router import evaluate_dynamic_routes
from frappe.website.utils import clear_cache
from frappe.www import list as portal_list
from werkzeug.routing import Rule

from churchit.church_scope import get_transaction_cached, is_multi_church, session_person
from churchit.cit_finances.doctype.cit_giving_settings.cit_giving_settings import CitGivingSettings
from churchit.cit_foundations.doctype.cit_church.cit_church import selected_church_name
from churchit.cit_people.directory import is_directory_member
from churchit.cit_people.group_leaders import get_led_groups
from churchit.cit_website.menu import get_route

# Routes that serve a file, not a page: no menu, no members-only content and nothing per visitor
# beyond what the file's own page module decides. A dot alone does not mark a file: a sermon or a
# dynamic members-only route may hold one.
FILE_ROUTES = frozenset(
	{"manifest.json", "podcast.xml", "robots.txt", "sitemap.xml", "sw.js", "website_script.js"}
)

# route: (label, the Church Features field whose module owns the page, or None). N_ marks a label for
# translation and keeps it as it is: Church Features stores it, and pwa.py translates it where it shows.
SHIPPED_PAGES: dict[str, tuple[str, str | None]] = {
	"about": (N_("About"), None),
	"contact": (N_("Contact"), None),
	"beliefs": (N_("Beliefs"), None),
	"locations": (N_("Locations"), None),
	"form": (N_("Forms"), None),
	"live": (N_("Watch Live"), None),
	"directory": (N_("Member Directory"), "enable_people"),
	"household": (N_("My Household"), "enable_people"),
	"find-a-group": (N_("Find a Group"), "enable_people"),
	"group-leader": (N_("Lead a Group"), "enable_people"),
	"groups": (N_("Groups"), "enable_people"),
	"group-files": (N_("Group Files"), "enable_people"),
	"personal-details": (N_("Personal Details"), "enable_people"),
	"update-your-details": (N_("Update Your Details"), "enable_people"),
	"connection-card": (N_("Connection Card"), "enable_people"),
	"care-request": (N_("Care Request"), "enable_people"),
	"ministries": (N_("Ministries"), "enable_ministries"),
	"calendar": (N_("Calendar"), "enable_ministries"),
	"register": (N_("Register"), "enable_ministries"),
	"event-sign-up": (N_("Event Sign-Up"), "enable_ministries"),
	"attendance": (N_("Attendance"), "enable_ministries"),
	"check-in-kiosk": (N_("Check In"), "enable_ministries"),
	"ministry-team": (N_("Ministry Team"), "enable_ministries"),
	"ministry-team-response": (N_("Ministry Team Request"), "enable_ministries"),
	"prayer-request": (N_("Prayer Request"), "enable_prayers"),
	"prayer-request-anonymous": (N_("Prayer Request (Anonymous)"), "enable_prayers"),
	"community-prayer-requests": (N_("Community Prayer Requests"), "enable_prayers"),
	"sermons": (N_("Sermons"), "enable_study"),
	"sermon": (N_("Sermon"), "enable_study"),
	"podcast.xml": (N_("Podcast"), "enable_study"),
	"sermon_presentation": (N_("Sermon Presentation"), "enable_study"),
	"bible": (N_("Bible"), "enable_study"),
	"memorize": (N_("Bible Memory"), "enable_study"),
	"bulletins": (N_("Bulletins"), "enable_communications"),
	"announcements": (N_("Announcements"), "enable_communications"),
	"missions": (N_("Missions"), "enable_missions"),
	"room-request": (N_("Book a Room"), "enable_operations"),
	"give": (N_("Give"), "enable_finances"),
	"statements": (N_("Giving Statements"), "enable_finances"),
	"pledge": (N_("Pledge"), "enable_finances"),
	"alms-request": (N_("Alms Request"), "enable_finances"),
}
# The pages that tell a visitor about the church. With the public website off they are off for members
# too, with every published Web Page that is not members-only.
VISITOR_PAGES = frozenset(
	{"about", "contact", "locations", "live", "find-a-group", "connection-card", "prayer-request-anonymous"}
)
# A key in an email opens these pages, so a visitor still reaches them with the public website off.
EMAILED_KEY_PAGES = frozenset({"ministry-team-response", "update-your-details"})


class ClosedWebsitePage(BaseRenderer):
	"""The login page for a Guest on a church website page while the public website is off."""

	def can_render(self):
		if frappe.session.user != "Guest" or is_public_website_on():
			return False
		return sends_guests_to_login(self.path)

	def render(self):
		# The site root, and a page that is off for members too, have nothing to come back to after login.
		path = frappe.request.path
		off_pages = get_switched_off_pages()
		location = "/login"
		if not (is_page_off(self.path, off_pages) or is_page_off(path, off_pages)):
			location += "?" + urlencode({"redirect-to": path}, safe="/")
		frappe.flags.redirect_location = location
		# Not a permanent redirect: a browser would keep it after the website is on again.
		raise frappe.Redirect(302)


def is_public_website_on() -> bool:
	"""Whether a visitor who is not signed in sees the website (Church Features)."""
	return not cint(frappe.get_cached_doc("Cit Features").get("disable_public_website"))


def sends_guests_to_login(path: str) -> bool:
	"""Whether *path* sends a guest to the login page while the public website is off."""
	return not is_file_route(path) and is_website_page(path)


def is_website_page(path: str) -> bool:
	"""Whether *path* is a shipped page, a published Web Page or a published Web Form."""
	route = path.strip("/")
	first = route.split("/")[0].lower()
	if first in SHIPPED_PAGES:
		return first not in EMAILED_KEY_PAGES
	return bool(
		frappe.db.exists("Web Page", {"route": route, "published": 1})
		or frappe.db.exists("Web Form", {"route": first, "published": 1})
	)


class SwitchedOffPage(BaseRenderer):
	"""A 404 for a shipped page that is switched off, or whose module is off."""

	def can_render(self):
		off_pages = get_switched_off_pages()
		if not off_pages:
			return False

		# A route rule hands over its endpoint ("sermon"), not the path ("sermon/<name>"). Read the
		# path from the request: only Frappe's own resolver sets frappe.local.path, Builder's does not.
		# The member app draws a page at /portal/<its old route>, so that path follows the same switch.
		request = getattr(frappe.local, "request", None)
		path = request.path.strip("/").removeprefix("portal/") if request else ""
		if is_page_off(self.path, off_pages) or (path and is_page_off(path, off_pages)):
			return True

		# Frappe finds a Web Page by route with a case and accent insensitive lookup ("Sérmons").
		route = frappe.db.get_value("Web Page", {"route": self.path, "published": 1}, "route")
		return is_page_off(route, off_pages)

	def render(self):
		return NotFoundPage(self.path).render()


def get_switched_off_pages() -> set[str]:
	"""The pages that are off: a shipped page by its own switch or its module, and with the public
	website off, the visitor pages and the Web Pages that are not members-only."""
	features = frappe.get_cached_doc("Cit Features")
	# Before migrate adds the table, no page has its own switch.
	switched_off = {row.route for row in features.get("website_pages") or [] if not cint(row.enabled)}
	off_pages = {
		route
		for route, (_label, module_field) in SHIPPED_PAGES.items()
		if route in switched_off or (module_field and not cint(features.get(module_field)))
	}
	if not is_public_website_on():
		off_pages |= VISITOR_PAGES | get_public_web_page_routes()
	return off_pages


def get_public_web_page_routes() -> set[str]:
	"""The routes of the published Web Pages that are not members-only, in lower case."""
	routes = get_transaction_cached(
		"Web Page",
		("public_pages",),
		lambda: frappe.get_all("Web Page", filters={"published": 1, "members_only": 0}, pluck="route"),
	)
	return {route.split("<")[0].strip("/").lower() for route in routes if route} - {""}


def is_page_off(route: str | None, off_pages: set[str]) -> bool:
	"""Whether *route* is a switched-off page or a path under one."""
	route = (route or "").strip("/").lower()
	return any(route == page or route.startswith(page + "/") for page in off_pages)


def is_link_off(url: str | None, off_pages: set[str]) -> bool:
	"""Whether a menu or sidebar link points at one of *off_pages*.

	A sidebar route may lack its "/", and a menu link may be a full URL to this site.
	"""
	parts = urlsplit(url or "")
	if parts.netloc == urlsplit(get_url()).netloc:
		url = parts.path
	if url and not url.startswith("/"):
		url = "/" + url
	return is_page_off(get_route(url), off_pages)


def sync_page_switches() -> bool:
	"""Give Church Features one row per shipped page, keeping each row's setting. Safe to run again.

	Returns whether it saved, and so applied, Church Features.
	"""
	features = frappe.get_single("Cit Features")
	enabled = {row.route: cint(row.enabled) for row in features.website_pages}
	rows = [
		{"route": route, "label": label, "enabled": enabled.get(route, 1)}
		for route, (label, _module_field) in SHIPPED_PAGES.items()
	]
	current = [
		{"route": row.route, "label": row.label, "enabled": cint(row.enabled)}
		for row in features.website_pages
	]
	if current == rows:
		return False

	features.set("website_pages", rows)
	features.save(ignore_permissions=True)
	return True


class SwitchedOffWebForm:
	"""Web Form extension: Frappe's web form APIs refuse a form whose page is switched off.

	They check only ``published``, which the switch leaves alone.
	"""

	def raise_if_unpublished(self):
		super().raise_if_unpublished()
		if is_page_off(self.route, get_switched_off_pages()):
			frappe.throw(_("Not permitted"), frappe.PermissionError)


class MembersOnlyPage(BaseRenderer):
	"""The login page for a Guest, and 403 for a non-member, on a members-only Web Page.

	A renderer runs before Frappe's page cache, so a page a member viewed is never served from the
	cache to anyone else.
	"""

	def can_render(self):
		if is_file_route(self.path):
			return False
		return is_members_only(self.path) and not can_open_members_only_pages()

	def render(self):
		if frappe.session.user == "Guest":
			frappe.flags.redirect_location = "/login?" + urlencode({"redirect-to": "/" + self.path}, safe="/")
			raise frappe.Redirect
		raise frappe.PermissionError(_("This page is for members only."))


def is_file_route(path: str | None) -> bool:
	"""Whether *path* is one of FILE_ROUTES."""
	return (path or "").strip("/") in FILE_ROUTES


def is_members_only(route: str) -> bool:
	"""True when *route* is a published members-only Web Page, or a path its dynamic route matches."""
	pages = get_members_only_pages()
	if not pages:
		return False

	# Frappe finds a Web Page by route with a case and accent insensitive lookup, so match the same way.
	if frappe.db.exists("Web Page", {"route": route, "published": 1, "members_only": 1}):
		return True

	rules = [Rule(f"/{page.route}", endpoint=page.name) for page in pages if page.dynamic_route]
	return bool(rules and evaluate_dynamic_routes(rules, route))


def get_members_only_pages() -> list[frappe._dict]:
	"""The published members-only Web Pages, with their name, route and dynamic_route.

	Every website request asks for them up to three times, so they are read once per transaction.
	"""
	# Before migrate adds the field, no page is members-only.
	if not frappe.get_meta("Web Page").has_field("members_only"):
		return []
	return get_transaction_cached(
		"Web Page",
		("members_only_pages",),
		lambda: frappe.get_all(
			"Web Page",
			filters={"published": 1, "members_only": 1},
			fields=["name", "route", "dynamic_route"],
		),
	)


def get_members_only_routes() -> set[str]:
	"""The routes of the published members-only Web Pages, in lower case.

	A dynamic route counts from its fixed start, so "members/<name>" hides /members and every link under it.
	"""
	routes = [page.route for page in get_members_only_pages()]
	return {route.split("<")[0].strip("/").lower() for route in routes if route} - {""}


def get_hidden_pages() -> set[str]:
	"""The pages whose links this visitor must not see.

	Those are the switched-off pages, every shipped page for a guest while the public website is off,
	the members-only pages they cannot open, /locations while the site has one church (the page then
	does not exist), /give while it takes no gift online, and /group-leader for anyone who leads no group.
	"""
	hidden = get_switched_off_pages()
	if frappe.session.user == "Guest" and not is_public_website_on():
		hidden |= set(SHIPPED_PAGES) - EMAILED_KEY_PAGES
	members_only = get_members_only_routes()
	if members_only and not can_open_members_only_pages():
		hidden |= members_only
	if not is_multi_church():
		hidden.add("locations")
	if "give" not in hidden and not is_online_giving_on():
		hidden.add("give")
	if "group-leader" not in hidden:
		person = session_person()
		# Each block of a page asks, so the groups are read once per transaction.
		led_groups = person and get_transaction_cached(
			"Cit Group", ("led_groups", person), lambda: get_led_groups(person)
		)
		if not led_groups:
			hidden.add("group-leader")
	return hidden


def is_online_giving_on() -> bool:
	"""Whether /give takes gifts online for the selected church, as the page itself decides."""
	settings: CitGivingSettings = frappe.get_cached_doc("Cit Giving Settings")
	return bool(settings.enabled and settings.get_offered_gateways(selected_church_name()))


def can_open_members_only_pages() -> bool:
	"""True for an active, living member who is not a visitor or contact, and for a Web Page editor."""
	if frappe.session.user == "Guest":
		return False
	person = session_person()
	if person and is_directory_member(person):
		return True
	return frappe.has_permission("Web Page", "write")


@frappe.whitelist(methods=["GET", "POST"])
def get_list_data(doctype: str, **kwargs) -> list[dict]:
	"""Frappe's portal list API, without the members-only Web Pages the caller may not open. Reads only.

	Frappe lists every published Web Page, with all its fields, to any signed-in user.
	"""
	if doctype == "Web Page" and not can_open_members_only_pages():
		kwargs["members_only"] = "0"
	return portal_list.get_list_data(doctype, **kwargs)


class MembersOnlyWebPage:
	"""Web Page extension: a members-only page stays out of the guest search index.

	Frappe's global search and Google indexing treat a page as public when ``is_website_published``
	is true, and the guest ``web_search`` API returns its text.
	"""

	def is_website_published(self):
		return super().is_website_published() and not self.get("members_only")

	def set_route(self):
		if self.published and not self.route:
			self.route = self.make_route()
		super().set_route()

	def on_update(self):
		super().on_update()
		# Every cached page holds the menu, and Frappe clears only this page's own route.
		if self.has_value_changed("members_only"):
			clear_cache()
			frappe.db.after_commit.add(clear_cache)

	def onload(self):
		super().onload()
		self.get("__onload").published = self.published
