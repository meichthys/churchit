# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The member app's navigation: the site admin's Portal Settings menu, in the old portal home's sections.

The admin owns the menu rows (Desk > Portal Settings). A row for a page the app draws opens in the app at
/portal/<route>; any other row, such as one the admin added, stays a plain link.
"""

from frappe import _, _lt
from frappe.apps import DESK_APP_PATTERN, get_apps
from frappe.website.utils import get_portal_sidebar_items

from churchit.cit_website.pages import get_hidden_pages, is_link_off, is_page_off
from churchit.cit_website.portal_home import get_portal_home_sections

# The website pages outside the portal menu that the app links to.
SITE_LINKS = (
	("give", _lt("Give")),
	("register", _lt("Sign Up for an Event")),
	("calendar", _lt("Calendar")),
	("sermons", _lt("Sermons")),
)
SITE_PAGES = frozenset(page for page, title in SITE_LINKS)

# The pages the app draws itself, by their old route.
APP_PAGES = frozenset(
	{
		"household",
		"personal-details",
		"preferences",
		"directory",
		"event-sign-up",
		"attendance",
		"ministry-team",
		"room-request",
		"groups",
		"group-leader",
		"group-files",
		"prayer-request",
		"community-prayer-requests",
		"care-request",
		"alms-request",
		"statements",
		"pledge",
		"bible",
		"memorize",
		"bulletins",
	}
)


def get_navigation(hidden: set[str]) -> list[dict]:
	"""The menu rows this member may see, in sections: [{title, links: [{page, title, description, app, href, target}]}]."""
	items = [item for item in get_portal_sidebar_items() if not is_link_off(item.get("route"), hidden)]
	return [
		{"title": section.title, "links": [get_link(row) for row in section.links]}
		for section in get_portal_home_sections(items)
	]


def get_link(row: dict) -> dict:
	"""One menu row as the app draws it."""
	route = (row.get("route") or "").strip()
	page = route.strip("/")
	in_app = page in APP_PAGES
	return {
		"page": page,
		"title": _(row.get("title") or ""),
		"description": row.get("description") or "",
		"app": in_app,
		"href": None if in_app else route if "://" in route else "/" + page,
		"target": row.get("target") or None,
	}


def get_site_links(hidden: set[str]) -> list[dict]:
	"""The website pages outside the portal menu that the app links to, less those this member must not see."""
	return [
		{"page": page, "title": str(title), "href": "/" + page}
		for page, title in SITE_LINKS
		if not is_page_off(page, hidden)
	]


def get_other_apps() -> list[dict]:
	"""The other apps of the site that the member may open, from Frappe's Apps screen: [{name, title, route}].

	A desk app is left out, Churchit's own included: the menu's Desk link opens the desk for staff.
	"""
	return [
		{"name": app["name"], "title": app["title"], "route": app["route"]}
		for app in get_apps()
		if app.get("route") and not DESK_APP_PATTERN.match(app["route"])
	]


def get_menu() -> dict:
	"""The navigation, the website links, the other apps and the hidden pages, for the app's boot.

	Only the app's own pages and its website links go to the browser: the hidden set also holds the
	routes of the members-only Web Pages a visitor may not open, which the browser must not learn.
	An app that a menu row already opens shows once, as that row.
	"""
	hidden = get_hidden_pages()
	navigation = get_navigation(hidden)
	linked = {link["href"] for section in navigation for link in section["links"]}
	return {
		"navigation": navigation,
		"site_links": get_site_links(hidden),
		"other_apps": [app for app in get_other_apps() if app["route"] not in linked],
		"hidden_pages": sorted(page for page in hidden if page in APP_PAGES or page in SITE_PAGES),
	}
