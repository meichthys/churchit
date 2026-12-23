# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""What makes the site installable as an app: the web app manifest and the head tags that point to it."""

import traceback
from urllib.parse import urlencode

import frappe
from frappe import _
from frappe.utils import escape_html
from frappe.website.page_renderers.base_renderer import BaseRenderer
from frappe.website.utils import delete_page_cache

from churchit.church_scope import is_feature_enabled
from churchit.cit_foundations.doctype.cit_church.cit_church import get_church
from churchit.cit_website.pages import SHIPPED_PAGES, get_switched_off_pages

MANIFEST_URL = "/manifest.json"
MANIFEST_PATH = MANIFEST_URL.strip("/")
START_URL = "/app-start"
# The start_url before /app-start, which a manifest without an id names its app by. Keeping it
# keeps the apps members already installed as the same app.
APP_ID = "/portal"
PORTAL_URL = "/portal"
DESK_URL = "/desk"
ICON_DIR = "/assets/churchit/icons/pwa"
DEFAULT_NAME = "Churchit"
# Home screens cut a label much longer than this.
SHORT_NAME_LENGTH = 12
# Long-press (phone) or right-click (computer) menu of the app icon.
SHORTCUT_PAGES = ("calendar", "prayer-request", "give", "sermons")

# The browser chrome and the splash screen take the paper of the website theme's palette, not its
# accent. Without a palette (the Standard theme), the website keeps Frappe's paper and the member app
# its own (--surface-base in frontend/src/style.css).
STANDARD_THEME_COLOR = {"light": "#ffffff", "dark": "#171717"}
APP_THEME_COLOR = {"light": "#fcfaf5", "dark": "#191714"}

ICONS = [
	{"src": f"{ICON_DIR}/icon-192.png", "sizes": "192x192", "type": "image/png"},
	{"src": f"{ICON_DIR}/icon-512.png", "sizes": "512x512", "type": "image/png"},
	{
		"src": f"{ICON_DIR}/icon-512-maskable.png",
		"sizes": "512x512",
		"type": "image/png",
		"purpose": "maskable",
	},
]


def get_manifest():
	name, short_name = app_names()
	paper = get_app_theme_color()["light"]
	return {
		"id": APP_ID,
		"name": name,
		"short_name": short_name,
		"description": _("{0} on your phone and computer.").format(name),
		"start_url": START_URL,
		"scope": "/",
		"display": "standalone",
		# A second launch brings the open window forward instead of opening another.
		"launch_handler": {"client_mode": ["focus-existing", "auto"]},
		"background_color": paper,
		"theme_color": paper,
		"categories": ["lifestyle", "social"],
		"icons": ICONS,
		"shortcuts": get_shortcuts(),
	}


def get_shortcuts():
	off_pages = get_switched_off_pages()
	return [
		{"name": _(SHIPPED_PAGES[route][0]), "url": f"/{route}"}
		for route in SHORTCUT_PAGES
		if route not in off_pages
	]


def get_website_theme_color() -> dict[str, str]:
	"""The paper of the website's pages in each mode."""
	return ask_palette("get_theme_color") or STANDARD_THEME_COLOR


def get_app_theme_color() -> dict[str, str]:
	"""The paper of the member app, where the installed app opens for a member, in each mode."""
	return ask_palette("get_theme_color") or APP_THEME_COLOR


def ask_palette(function: str):
	"""The answer of *function* in palette.py, or None when that fails or does not load.

	Every page needs it, so a fault costs the colors and never the page. One Error Log an hour names the
	class and the place. frappe.log_error would add the form that a guest sent.
	"""
	try:
		return frappe.get_attr(f"churchit.cit_website.palette.{function}")()
	except Exception as error:
		title = f"The pages have no colors from the website theme: {type(error).__name__}"
		if not frappe.cache.get_value(f"churchit_palette_fault:{title}"):
			frappe.cache.set_value(f"churchit_palette_fault:{title}", 1, expires_in_sec=60 * 60)
			place = "".join(traceback.format_tb(error.__traceback__))
			# Frappe rolls a page view back, so the row goes in later.
			frappe.get_doc({"doctype": "Error Log", "method": title, "error": place}).deferred_insert()
		return None


def head_tags(theme_color: dict[str, str]) -> str:
	"""The tags every website page needs for the browser to offer an install.

	theme-color holds both palettes: theme_mode.js swaps content= with the
	light/dark switch, which a media query can't follow. The desk keeps Frappe's own.
	"""
	light, dark = theme_color["light"], theme_color["dark"]
	return (
		install_tags()
		+ f'<meta name="theme-color" content="{light}" data-light="{light}" data-dark="{dark}">'
	)


def install_tags():
	"""The tags that make a page installable, for the website head and the desk (through its boot).

	iOS ignores manifest icons and, before 15.4, the manifest name, so the
	apple tags carry those too. public/js/pwa.js names the app in its install
	card from application-name, and offers the install by itself only while the
	churchit-offer-install tag is there.
	"""
	name, short_name = (escape_html(value) for value in app_names())
	tags = (
		f'<link rel="manifest" href="{MANIFEST_URL}">'
		f'<link rel="apple-touch-icon" href="{ICON_DIR}/apple-touch-icon.png">'
		'<meta name="apple-mobile-web-app-capable" content="yes">'
		'<meta name="apple-mobile-web-app-status-bar-style" content="default">'
		f'<meta name="apple-mobile-web-app-title" content="{short_name}">'
		f'<meta name="application-name" content="{name}">'
	)
	if is_feature_enabled("offer_app_install"):
		tags += '<meta name="churchit-offer-install" content="1">'
	return tags


def extend_bootinfo(bootinfo):
	"""Give the desk the install tags, which public/js/pwa.js adds to its head."""
	bootinfo.pwa_install_tags = install_tags()


def clear_manifest(doc, method: str | None = None) -> None:
	"""Church on_update: drop the cached /manifest.json, which names the app after the church.

	Again after the commit, so a request that read the old church meanwhile does not keep its copy.
	"""
	delete_page_cache(MANIFEST_PATH)
	frappe.db.after_commit.add(lambda: delete_page_cache(MANIFEST_PATH))


def app_names():
	"""(name, short_name) for the installed app, from the Church record.

	The short name is the church name when it fits on a home screen, else the abbreviation.
	"""
	church = get_church()
	if not church:
		return DEFAULT_NAME, DEFAULT_NAME
	name = church.church_name
	short_name = name if len(name) <= SHORT_NAME_LENGTH else church.abbreviation or name
	return name, short_name


class AppStartPage(BaseRenderer):
	"""/app-start, where the installed app opens: the desk for staff, the portal for members.

	A 302, because the browser must not keep an answer that depends on who signed in.
	"""

	def can_render(self):
		return self.path == START_URL.strip("/")

	def render(self):
		user = frappe.session.user
		if user == "Guest":
			frappe.flags.redirect_location = "/login?" + urlencode({"redirect-to": START_URL}, safe="/")
		elif frappe.db.get_value("User", user, "user_type") == "System User":
			frappe.flags.redirect_location = DESK_URL
		else:
			frappe.flags.redirect_location = PORTAL_URL
		raise frappe.Redirect(302)
