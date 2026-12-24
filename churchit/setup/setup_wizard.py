# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The Your Church and Missionaries You Support slides of the setup wizard (`public/js/setup_wizard.js`).

Your Church names the church that install created as My Church, gives it a phone and an email, and
picks the modules and the public website in Churchit Features. Missionaries You Support adds a
Missionary for each row. Each answer is the same change a Church Manager makes later on the Church
form, in Churchit Features or on the Missionary form, so nothing here is kept anywhere else.

Nothing on the slides is required, and a value the records refuse drops only that value or row: a
failed setup would leave the church at the wizard's first step.
"""

import re

import frappe
from frappe import _
from frappe.utils import cint, validate_email_address

from churchit.church_scope import root_church
from churchit.contacts import DEFAULT_EMAIL_TYPE

# The Churchit Features switches the slide offers: the modules a church may not use. Foundations,
# Web Site and Summary and Help stay on, because the church record, the website tools and the home
# page serve every church. Payroll stays off until a System Manager has seen whom it gives access to pay.
OFFERED_MODULES = (
	"enable_people",
	"enable_ministries",
	"enable_prayers",
	"enable_study",
	"enable_communications",
	"enable_missions",
	"enable_operations",
	"enable_finances",
)
# The Email Type of a missionary's address, when the site has it: a missionary writes from their work.
MISSIONARY_EMAIL_TYPE = "Work"
# Initials beyond this many letters no longer fit where the full name does not.
ABBREVIATION_LENGTH = 10


def setup_wizard_complete(args: dict | None) -> None:
	"""Name the church and apply the slide's choices. Nothing happens when the slide did not show.

	The slide shows only in the first wizard of a site, so another app's wizard on a site already in
	use sends no church name and changes nothing here.
	"""
	if not args or not args.get("church_name"):
		return
	set_church_details(args)
	set_features(args)
	if cint(args.get("enable_missions", 1)):
		add_missionaries(args.get("missionaries") or [])


def set_church_details(args: dict) -> None:
	"""Give the main church the name, abbreviation, phone and email from the slide."""
	church = frappe.get_doc("Cit Church", root_church())
	church.church_name = args["church_name"]
	church.abbreviation = get_abbreviation(args["church_name"])
	church.phone = args.get("church_phone") or church.phone
	church.email = args.get("church_email") or church.email
	church.save(ignore_permissions=True)


def get_abbreviation(church_name: str) -> str:
	"""The initials of *church_name*, such as GBC for Grace Baptist Church.

	A name of one word gives its first letters. The Church form keeps any abbreviation a church
	types there later.
	"""
	words = re.findall(r"\w+(?:['\u2019]\w+)*", church_name)
	initials = "".join(word[0] for word in words) if len(words) > 1 else "".join(words)
	return (initials or church_name).upper()[:ABBREVIATION_LENGTH]


def set_features(args: dict) -> None:
	"""Turn off each module the slide left unticked, and turn the public website on when ticked."""
	features = frappe.get_single("Cit Features")
	for fieldname in OFFERED_MODULES:
		if fieldname in args:
			features.set(fieldname, cint(args[fieldname]))
	features.disable_public_website = 0 if cint(args.get("show_public_website")) else 1
	features.save(ignore_permissions=True)


def add_missionaries(rows: list[dict]) -> None:
	"""Add an Active, unpublished Missionary for each row with a name.

	A row whose name is already a missionary is skipped, an unknown country or a malformed email is
	left out, and a row the Missionary still refuses is logged and skipped.
	"""
	agencies = {}
	for row in rows:
		title = (row.get("missionary_name") or "").strip()
		if not title or frappe.db.exists("Cit Missionary", {"title": title}):
			continue
		missionary = frappe.get_doc(
			{
				"doctype": "Cit Missionary",
				"title": title,
				"sensitive": cint(row.get("sensitive")),
				"country": get_country(row.get("country")),
				"agency": get_agency(row.get("agency"), agencies),
			}
		)
		if email := validate_email_address((row.get("email") or "").strip()):
			missionary.append(
				"emails", {"email_address": email, "email_type": get_email_type(), "is_primary": 1}
			)
		frappe.db.savepoint("setup_wizard_missionary")
		try:
			missionary.insert(ignore_permissions=True)
		except frappe.ValidationError:
			frappe.db.rollback(save_point="setup_wizard_missionary")
			frappe.log_error(_("Could not add the missionary {0} from the setup wizard").format(title))
			frappe.clear_messages()


def get_country(country: str | None) -> str | None:
	"""*country* when the site has it, else None."""
	return country if country and frappe.db.exists("Country", country) else None


def get_agency(agency_name: str | None, agencies: dict[str, str]) -> str | None:
	"""The Missionary Agency called *agency_name*, added the first time a row names it."""
	agency_name = (agency_name or "").strip()
	if not agency_name:
		return None
	key = agency_name.casefold()
	if key not in agencies:
		agencies[key] = frappe.db.get_value("Cit Missionary Agency", {"agency_name": agency_name}) or (
			frappe.get_doc({"doctype": "Cit Missionary Agency", "agency_name": agency_name})
			.insert(ignore_permissions=True)
			.name
		)
	return agencies[key]


def get_email_type() -> str:
	"""Work when the site has that Email Type, else the default type."""
	return (
		MISSIONARY_EMAIL_TYPE
		if frappe.db.exists("Cit Email Type", MISSIONARY_EMAIL_TYPE)
		else DEFAULT_EMAIL_TYPE
	)
