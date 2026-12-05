# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Give the podcast link of the shipped sermons page its podcast icon.

The ``sermons`` Web Page is user-owned starter data, so only the link as this app shipped it is replaced.
A church that changed its link keeps it.
"""

import frappe

SHIPPED_LINK = (
	'<a href="{{ get_feed_url(get_church().name) | e }}" class="small">Subscribe to the podcast</a>'
)
PODCAST_LINK = (
	'<a href="{{ get_feed_url(get_church().name) | e }}" class="small sermon-podcast">'
	'<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"'
	' stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
	'<path d="M16.85 18.58a9 9 0 1 0-9.7 0"/><path d="M8 14a5 5 0 1 1 8 0"/><circle cx="12" cy="11" r="1"/>'
	'<path d="M13 17a1 1 0 1 0-2 0l.5 4.5a.5.5 0 1 0 1 0Z"/></svg>Subscribe to the podcast</a>'
)


def execute():
	html = frappe.db.get_value("Web Page", "sermons", "main_section_html")
	if not html or SHIPPED_LINK not in html:
		return

	doc = frappe.get_doc("Web Page", "sermons")
	doc.main_section_html = html.replace(SHIPPED_LINK, PODCAST_LINK)
	doc.save(ignore_permissions=True)
