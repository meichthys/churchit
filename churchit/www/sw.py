# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""/sw.js: the service worker, served from the site root so it can control every page."""

import frappe

base_template_path = "www/sw.js"
# A cached answer would skip get_context, and with it the header.
no_cache = 1


def get_context(context):
	# WebKit asks for a newer worker without the member's cookies. Frappe puts no cookies on a public answer,
	# so a guest's cookies cannot take the place of the member's.
	frappe.local.response_headers.set("Cache-Control", "public,max-age=0,must-revalidate")
