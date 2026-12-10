# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import formatdate, getdate
from frappe.utils.pdf import get_wkhtmltopdf_version
from frappe.utils.print_format import download_pdf as download_print_pdf

from churchit.church_scope import church_filters, has_church_access, refuse_another_churches_parent
from churchit.cit_communications.doctype.cit_bulletin.sections import BulletinSections
from churchit.cit_missions.doctype.cit_missionary_status.cit_missionary_status import INACTIVE
from churchit.cit_prayers.prayer_access import WHOLE_CHURCH, get_open_request_filters
from churchit.scripture import format_reference
from churchit.utils import get_dated_title

PRINT_FORMAT = "Bulletin"

SECTION_FIELDS = (
	"show_contact_information",
	"show_order_of_worship",
	"show_church_roles",
	"show_upcoming_events",
	"show_ministries",
	"show_groups",
	"show_church_verse",
	"show_church_image",
	"show_missionary",
	"show_prayer_requests",
	"show_birthdays",
	"show_anniversaries",
	"show_sermon_handout",
)


class CitBulletin(BulletinSections, Document):
	def validate(self):
		refuse_another_churches_parent(
			self, "event", _("{0} belongs to another church, so only that church can make its bulletin.")
		)
		self.title = get_dated_title(self.event_name, self.event_date)
		self.verse = format_reference(self.verse)
		self.validate_missionary_is_printable()
		self.validate_prayer_requests_are_printable()
		self.validate_shared_announcements()

	def validate_missionary_is_printable(self):
		if not self.missionary or self.settings.include_sensitive_missionaries:
			return
		if frappe.db.get_value("Cit Missionary", self.missionary, "sensitive"):
			frappe.throw(
				_(
					"{0} is marked sensitive. Turn on Include Sensitive Missionaries in "
					"Bulletin Settings to feature them in a bulletin."
				).format(frappe.bold(self.featured_missionary.title))
			)

	def validate_prayer_requests_are_printable(self):
		for row in self.prayer_requests:
			visibility, approved = frappe.db.get_value(
				"Cit Prayer Request", row.prayer_request, ["visibility", "approved_for_list"]
			)
			if visibility != WHOLE_CHURCH:
				frappe.throw(
					_("{0} is not shared with the whole church and cannot be printed.").format(
						frappe.bold(row.title)
					)
				)
			if not approved:
				frappe.throw(
					_("{0} is not approved for the prayer list and cannot be printed.").format(
						frappe.bold(row.title)
					)
				)

	def validate_shared_announcements(self):
		"""Keep shared announcements public: a link to a private file is refused."""
		if self.share_announcements and "/private/files/" in (self.announcements or ""):
			frappe.throw(
				_(
					"The announcements link to a private file, which visitors to the website cannot open. "
					"Remove it and add the image again, or untick Show Announcements on the Website."
				)
			)

	def has_website_permission(self, ptype, user, verbose=False):
		"""Signed-in portal users may read, and so download, the published bulletins of their own church."""
		return (
			ptype == "read"
			and bool(self.publish)
			and user != "Guest"
			and has_church_access(user, self.church)
		)

	def apply_defaults(self):
		"""Switch on the sections Bulletin Settings prefers, and pick this week's missionary and prayer requests."""
		for field in SECTION_FIELDS:
			self.set(field, self.settings.get(field))
		if not self.event:
			return
		self.event_date, church = frappe.db.get_value("Cit Event", self.event, ["start_date", "church"])
		self.missionary = missionary_of_the_week(
			self.event_date, self.settings.include_sensitive_missionaries, church
		)
		self.set("prayer_requests", open_prayer_requests(church))


def missionary_of_the_week(on_date, include_sensitive=False, church=None):
	"""Rotate week by week, in title order, through the missionaries supported on *on_date*."""
	supported = supported_missionaries(on_date, include_sensitive, church)
	if not supported:
		return None
	return supported[getdate(on_date).toordinal() // 7 % len(supported)]


def supported_missionaries(on_date, include_sensitive=False, church=None):
	"""Names of the missionaries who are not Inactive and whose support has not ended by *on_date*, in title order."""
	filters = church_filters(church, status=["!=", INACTIVE])
	if not include_sensitive:
		filters["sensitive"] = 0
	return frappe.get_all(
		"Cit Missionary",
		filters=filters,
		or_filters=[["support_end_date", "is", "not set"], ["support_end_date", ">=", on_date]],
		order_by="title asc",
		pluck="name",
	)


def open_prayer_requests(church=None):
	"""Rows for every open Whole Church request approved for the list, urgent ones first."""
	filters, or_filters = get_open_request_filters()
	return frappe.get_all(
		"Cit Prayer Request",
		filters=church_filters(church, visibility=WHOLE_CHURCH, **filters),
		or_filters=or_filters,
		fields=["name as prayer_request", "title", "recipient_name"],
		order_by="urgent desc, creation desc",
	)


@frappe.whitelist(methods=["GET"])
def get_defaults(event: str | None = None) -> dict:
	"""A new bulletin's sections, missionary and prayer requests, for the form to fill in before saving. Reads only."""
	frappe.has_permission("Cit Bulletin", "write", throw=True)
	if event:
		# The defaults are read from the event's church, so the caller must be able to see it.
		frappe.has_permission("Cit Event", doc=event, throw=True)
	bulletin = frappe.new_doc("Cit Bulletin")
	bulletin.event = event
	bulletin.apply_defaults()
	values = {field: bulletin.get(field) for field in (*SECTION_FIELDS, "missionary")}
	values["prayer_requests"] = [
		{"prayer_request": row.prayer_request, "title": row.title, "recipient_name": row.recipient_name}
		for row in bulletin.prayer_requests
	]
	return values


@frappe.whitelist(methods=["GET"])
def get_last_week_text(event: str | None = None, name: str | None = None) -> dict:
	"""The welcome message and announcements of the newest other bulletin of the same church. Reads only.

	The church is the event's, else the reader's own. Empty when no other bulletin exists.
	"""
	frappe.has_permission("Cit Bulletin", "read", throw=True)
	filters = {"name": ("!=", name)} if name else {}
	if event:
		frappe.has_permission("Cit Event", doc=event, throw=True)
		filters["church"] = frappe.db.get_value("Cit Event", event, "church")
	# get_list keeps each reader to their own church.
	newest = frappe.get_list(
		"Cit Bulletin",
		filters=filters,
		fields=["welcome", "announcements"],
		order_by="event_date desc, creation desc",
		limit=1,
	)
	return newest[0] if newest else {"welcome": None, "announcements": None}


@frappe.whitelist(methods=["GET"])
def download_pdf(name: str) -> None:
	"""The bulletin as a PDF named after its date, for the portal's download link. Reads only.

	A server without wkhtmltopdf, Frappe's default PDF engine, uses Frappe's Chrome engine instead.
	"""
	pdf_generator = None if get_wkhtmltopdf_version() != "0" else "chrome"
	download_print_pdf(
		"Cit Bulletin", name, format=PRINT_FORMAT, no_letterhead=1, pdf_generator=pdf_generator
	)
	event_date = frappe.db.get_value("Cit Bulletin", name, "event_date")
	frappe.local.response.filename = _("Bulletin {0}.pdf").format(formatdate(event_date, "yyyy-MM-dd"))
