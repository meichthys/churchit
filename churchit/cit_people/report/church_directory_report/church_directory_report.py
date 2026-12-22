"""Church Directory Report"""

import calendar
import importlib.util
from datetime import date

import frappe
from babel.dates import format_skeleton
from frappe import _
from frappe.core.doctype.access_log.access_log import make_access_log
from frappe.query_builder.functions import Coalesce
from frappe.utils import today as frappe_today
from markupsafe import Markup
from pypika import Order

from churchit.church_scope import church_filter, get_church_columns, root_church, scoped
from churchit.cit_missions.doctype.cit_missionary_status.cit_missionary_status import is_current_missionary
from churchit.cit_people.doctype.cit_family.cit_family import primary_contacts
from churchit.cit_people.doctype.cit_marital_status.cit_marital_status import MARRIED
from churchit.cit_people.membership import ACTIVE, is_active_member, living_people_filter
from churchit.cit_people.report.church_directory_report.booklet import impose_booklet
from churchit.contacts import primary_address_query, primary_email_query, primary_phone_query
from churchit.query import Day, Month
from churchit.scripture import get_printable_passage
from churchit.utils import set_report_link_titles

REPORT = "Church Directory Report"
ADDRESS_FIELDS = ("address_line1", "address_line2", "city", "state", "pincode")


def execute(filters=None):
	group_by_family = frappe.utils.cint((filters or {}).get("group_by_family", 1))
	if group_by_family:
		columns = [*get_columns(), *get_church_columns(filters)]
		data = get_data(filters)
	else:
		columns = [*get_individual_columns(), *get_church_columns(filters)]
		data = get_individual_data(filters)
	set_report_link_titles(columns, data)
	return columns, data


def get_columns():
	return [
		{
			"fieldname": "family",
			"fieldtype": "Link",
			"label": _("Family"),
			"options": "Cit Family",
			"width": 200,
		},
		{
			"fieldname": "primary_contact",
			"fieldtype": "Link",
			"label": _("Primary Contact"),
			"options": "Cit Person",
			"width": 180,
		},
		{"fieldname": "city", "fieldtype": "Data", "label": _("City"), "width": 140},
		{"fieldname": "state", "fieldtype": "Data", "label": _("State"), "width": 100},
		{"fieldname": "member_count", "fieldtype": "Int", "label": _("Members"), "width": 80},
	]


def get_individual_columns():
	return [
		{
			"fieldname": "person",
			"fieldtype": "Link",
			"label": _("Person"),
			"options": "Cit Person",
			"width": 200,
		},
		{
			"fieldname": "family",
			"fieldtype": "Link",
			"label": _("Family"),
			"options": "Cit Family",
			"width": 160,
		},
		{"fieldname": "primary_phone", "fieldtype": "Data", "label": _("Phone"), "width": 130},
		{"fieldname": "email", "fieldtype": "Data", "label": _("Email"), "width": 180},
		{"fieldname": "city", "fieldtype": "Data", "label": _("City"), "width": 120},
		{"fieldname": "state", "fieldtype": "Data", "label": _("State"), "width": 100},
	]


def get_individual_data(filters):
	Person = frappe.qb.DocType("Cit Person")

	query = (
		frappe.qb.from_(Person)
		.select(
			Person.name.as_("person"),
			Person.family,
			Person.church,
		)
		.orderby(Person.last_name)
		.orderby(Person.first_name)
	)

	return scoped(with_home_contacts(listed(query, Person, filters), Person), Person, filters).run(
		as_dict=True
	)


def get_data(filters):
	Family = frappe.qb.DocType("Cit Family")
	Address = frappe.qb.DocType("Address")
	Person = frappe.qb.DocType("Cit Person")

	families_query = (
		frappe.qb.from_(Family)
		.left_join(Address)
		.on(Address.name == primary_address_query(Family, "Cit Family"))
		.select(
			Family.name.as_("family_id"),
			Family.family_name,
			Family.primary_contact,
			Family.church,
			Coalesce(Address.city, "").as_("city"),
			Coalesce(Address.state, "").as_("state"),
		)
		.orderby(Family.family_name)
	)
	families = scoped_families(families_query, Family, Person, filters).run(as_dict=True)

	members_query = (
		frappe.qb.from_(Person)
		.select(Person.name, Person.full_name, Person.family)
		.where(Person.family.isnotnull() & (Person.family != ""))
	)

	all_members = scoped(listed(members_query, Person, filters), Person, filters).run(as_dict=True)

	members_by_family = {}
	for m in all_members:
		members_by_family.setdefault(m.family, []).append(m)

	result = []
	for family in families:
		members = [m.name for m in members_by_family.get(family.family_id, [])]
		contact = family.primary_contact if family.primary_contact in members else next(iter(members), "")
		result.append(
			{
				"family": family.family_id,
				"primary_contact": contact,
				"city": family.city,
				"state": family.state,
				"member_count": len(members),
				"church": family.church,
			}
		)

	return result


def refuse_readers_without_the_report():
	"""The whitelisted directory methods answer only users whose roles may open the report."""
	if not frappe.get_cached_doc("Report", REPORT).is_permitted():
		frappe.throw(_("You cannot open the Church Directory."), frappe.PermissionError)


@frappe.whitelist(methods=["POST"])
def get_directory_html(
	members_only: bool = 0,
	hide_non_active: bool = 0,
	group_by_family: bool = 1,
	show_photos: bool = 0,
	show_roles: bool = 0,
	show_group_names: bool = 0,
	show_membership: bool = 1,
	show_relationships: bool = 1,
	show_phone: bool = 1,
	show_email: bool = 1,
	show_address: bool = 1,
	show_church_image: bool = 0,
	show_birthdays: bool = 0,
	show_anniversaries: bool = 0,
	show_missionaries: bool = 0,
	show_positions: bool = 0,
	show_groups: bool = 0,
	show_group_members: bool = 0,
	show_group_roles: bool = 0,
	blank_back_cover: bool = 0,
	show_page_numbers: bool = 0,
	include_notes_page: bool = 0,
	booklet_printing: bool = 0,
	padding_pages: int = 0,
	church: str | None = None,
) -> str:
	"""The church directory as HTML ready to print, for users who may open the report. Changes data.

	It downloads the church verse's Bible text when the site does not hold it yet.
	"""
	refuse_readers_without_the_report()
	filters = {"church": church, "members_only": members_only, "hide_non_active": hide_non_active}
	group_by_family = frappe.utils.cint(group_by_family)
	show_photos = frappe.utils.cint(show_photos)
	show_roles = frappe.utils.cint(show_roles)
	show_group_names = frappe.utils.cint(show_group_names)
	show_membership = frappe.utils.cint(show_membership)
	show_relationships = frappe.utils.cint(show_relationships)
	show_phone = frappe.utils.cint(show_phone)
	show_email = frappe.utils.cint(show_email)
	show_address = frappe.utils.cint(show_address)
	show_church_image = frappe.utils.cint(show_church_image)
	show_birthdays = frappe.utils.cint(show_birthdays)
	show_anniversaries = frappe.utils.cint(show_anniversaries)
	show_missionaries = frappe.utils.cint(show_missionaries)
	show_positions = frappe.utils.cint(show_positions)
	show_groups = frappe.utils.cint(show_groups)
	show_group_members = show_groups and frappe.utils.cint(show_group_members)
	show_group_roles = show_group_members and frappe.utils.cint(show_group_roles)
	blank_back_cover = frappe.utils.cint(blank_back_cover)
	show_page_numbers = frappe.utils.cint(show_page_numbers)
	include_notes_page = frappe.utils.cint(include_notes_page)
	booklet_printing = frappe.utils.cint(booklet_printing)
	padding_pages = min(frappe.utils.cint(padding_pages), 3)

	church_name = header_church(filters)
	church_doc = frappe.get_doc("Cit Church", church_name) if church_name else None
	church_address = None
	if church_doc and church_doc.address:
		church_address = frappe.get_doc("Address", church_doc.address)
	church_verse = get_printable_passage(church_doc.church_verse, church_doc.name) if church_doc else None
	website = church_doc.printed_website if church_doc else None

	Family = frappe.qb.DocType("Cit Family")
	FamilyMember = frappe.qb.DocType("Cit Family Members")
	Address = frappe.qb.DocType("Address")
	Person = frappe.qb.DocType("Cit Person")

	families_query = (
		frappe.qb.from_(Family)
		.left_join(Address)
		.on(Address.name == primary_address_query(Family, "Cit Family"))
		.select(
			Family.name.as_("family_id"),
			Family.family_name,
			Family.photo.as_("family_photo"),
			primary_phone_query(Family, "Cit Family").as_("primary_phone"),
			primary_email_query(Family, "Cit Family").as_("email"),
			*get_address_columns(Address),
		)
		.orderby(Family.family_name)
	)
	families = scoped_families(families_query, Family, Person, filters).run(as_dict=True)

	members_query = (
		frappe.qb.from_(Person)
		.left_join(FamilyMember)
		.on(
			(FamilyMember.parenttype == "Cit Family")
			& (FamilyMember.parent == Person.family)
			& (FamilyMember.member == Person.name)
		)
		.select(
			Person.name.as_("person_name"),
			Person.full_name,
			Person.last_name,
			Person.membership,
			FamilyMember.relationship_to_primary_contact.as_("relationship"),
			Person.photo,
			Person.family,
		)
		.where(Person.family.isnotnull() & (Person.family != ""))
		.orderby(Person.family)
		.orderby(Person.name.isin(primary_contacts()), order=Order.desc)
		.orderby(Person.spouse.isin(primary_contacts()), order=Order.desc)
		.orderby(Person.last_name)
		.orderby(Person.first_name)
	)
	if show_missionaries:
		members_query = without_missionaries(members_query, Person, filters)

	all_members = scoped(
		with_home_contacts(listed(members_query, Person, filters), Person), Person, filters
	).run(as_dict=True)

	positions_by_person = get_positions_by_person(filters) if show_roles else {}
	groups_by_person = get_group_names_by_person(filters) if show_group_names else {}

	for m in all_members:
		m["positions"] = positions_by_person.get(m.person_name, [])
		m["group_names"] = groups_by_person.get(m.person_name, [])

	members_by_family = {}
	for m in all_members:
		members_by_family.setdefault(m.family, []).append(m)

	individuals_query = (
		frappe.qb.from_(Person)
		.select(
			Person.name.as_("person_name"),
			Person.full_name,
			Person.last_name,
			Person.membership,
			Person.photo,
		)
		.where(Person.family.isnull() | (Person.family == ""))
		.orderby(Person.last_name)
		.orderby(Person.first_name)
	)
	if show_missionaries:
		individuals_query = without_missionaries(individuals_query, Person, filters)

	individuals_raw = scoped(
		with_home_contacts(listed(individuals_query, Person, filters), Person), Person, filters
	).run(as_dict=True)

	for p in individuals_raw:
		p["positions"] = positions_by_person.get(p.person_name, [])
		p["group_names"] = groups_by_person.get(p.person_name, [])

	all_people = list(all_members) + list(individuals_raw)

	# Build merged sorted entry list
	all_entries = []

	families_with_hidden_contact = get_families_with_hidden_contact(frappe.utils.cint(hide_non_active))
	if group_by_family:
		for family in families:
			family_name = listed_family_name(
				family.family_name, family.family_id in families_with_hidden_contact
			)
			members = members_by_family.get(family.family_id, [])
			for member in members:
				member["has_own_address"] = any(member[field] != family[field] for field in ADDRESS_FIELDS)
			if members:
				all_entries.append(
					{
						"sort_name": family_name,
						"display_name": _("{0} Family").format(family_name),
						"is_individual": False,
						"family_photo": family.family_photo,
						"primary_phone": family.primary_phone,
						"email": family.email,
						**{field: family[field] for field in ADDRESS_FIELDS},
						"members": members,
					}
				)

	# People without a family, or everyone in a flat list, are entries of their own
	for person in individuals_raw if group_by_family else all_people:
		sort_key = (person.get("last_name") or person.get("full_name") or "").strip()
		all_entries.append(
			{
				"sort_name": sort_key,
				"display_name": person.full_name,
				"is_individual": True,
				"family_photo": None,
				**{field: person[field] for field in ADDRESS_FIELDS},
				"members": [person],
			}
		)

	all_entries.sort(key=lambda e: (e["sort_name"] or "").upper())

	# ── Birthdays ────────────────────────────────────────────────
	birthdays = []
	if show_birthdays:
		birthdays_query = (
			frappe.qb.from_(Person)
			.select(Person.full_name, Person.birth_month, Person.birth_day)
			.where(Person.birth_month > 0)
			.orderby(Person.birth_month)
			.orderby(Person.birth_day)
			.orderby(Person.last_name)
			.orderby(Person.first_name)
		)

		raw_birthdays = scoped(listed(birthdays_query, Person, filters), Person, filters).run(as_dict=True)
		for row in raw_birthdays:
			row["month_name"] = _(calendar.month_name[row.birth_month])
			row["month_day"] = get_month_day(row.birth_month, row.birth_day)
			birthdays.append(row)

	# ── Anniversaries ────────────────────────────────────────────
	anniversaries = []
	if show_anniversaries:
		Spouse = frappe.qb.DocType("Cit Person").as_("spouse")
		anniversaries_query = (
			frappe.qb.from_(Person)
			.left_join(Spouse)
			.on(Spouse.name == Person.spouse)
			.select(
				Person.name.as_("person_name"),
				Person.spouse.as_("spouse_name"),
				Person.first_name.as_("person_first"),
				Person.last_name.as_("person_last"),
				Person.full_name.as_("person_full"),
				Spouse.first_name.as_("spouse_first"),
				Spouse.last_name.as_("spouse_last"),
				Spouse.full_name.as_("spouse_full"),
				Person.anniversary,
				Month(Person.anniversary).as_("ann_month"),
				Day(Person.anniversary).as_("ann_day"),
			)
			.where(Person.anniversary.isnotnull() & (Person.marital_status == MARRIED))
			.where(Coalesce(Spouse.hide_from_directory, 0) == 0)
			.where(Spouse.name.isnull() | living_people_filter(Spouse))
			.orderby(Month(Person.anniversary))
			.orderby(Day(Person.anniversary))
			.orderby(Person.last_name)
			.orderby(Person.first_name)
		)
		if frappe.utils.cint(hide_non_active):
			anniversaries_query = anniversaries_query.where(
				Spouse.name.isnull() | (Spouse.membership_status == ACTIVE)
			)

		raw_anniversaries = scoped(listed(anniversaries_query, Person, filters), Person, filters).run(
			as_dict=True
		)
		seen_persons = set()
		for row in raw_anniversaries:
			if row.person_name in seen_persons:
				continue
			seen_persons.add(row.person_name)
			if row.spouse_name:
				seen_persons.add(row.spouse_name)
			row["month_name"] = _(calendar.month_name[int(row.ann_month)])
			row["month_day"] = get_month_day(int(row.ann_month), int(row.ann_day))
			if not row.spouse_name:
				row["display_name"] = row.person_full
			elif row.person_last == row.spouse_last:
				row["display_name"] = (
					f"{row.person_first} & {row.spouse_first} {row.person_last or ''}".strip()
				)
			else:
				row["display_name"] = f"{row.person_full} & {row.spouse_full}"
			anniversaries.append(row)

	# ── Missionaries ─────────────────────────────────────────────
	missionaries = []
	if show_missionaries:
		Missionary = frappe.qb.DocType("Cit Missionary")
		missionaries_query = (
			frappe.qb.from_(Missionary)
			.select(
				Missionary.name,
				Missionary.title,
				Missionary.agency,
				Missionary.country,
				primary_email_query(Missionary, "Cit Missionary").as_("email"),
				Missionary.website,
				Missionary.photo,
				Missionary.sensitive,
				Missionary.mission_statement,
			)
			.where(is_current_missionary(Missionary))
			.orderby(Missionary.title)
		)
		missionaries = scoped(missionaries_query, Missionary, filters).run(as_dict=True)
		people = get_missionary_people([m.name for m in missionaries])
		for m in missionaries:
			m["people"] = people.get(m.name, [])
		# Resolve agency hashes to human-readable agency names
		agency_names = list({m.agency for m in missionaries if m.agency})
		if agency_names:
			agency_map = {
				row.name: row.agency_name
				for row in frappe.get_all(
					"Cit Missionary Agency",
					filters=[["name", "in", agency_names]],
					fields=["name", "agency_name"],
				)
			}
			for m in missionaries:
				if m.agency:
					m["agency"] = agency_map.get(m.agency, m.agency)

	positions = get_position_holders(filters) if show_positions else {}
	groups = get_directory_groups(filters, show_group_members) if show_groups else []

	generated_date = frappe.utils.formatdate(frappe.utils.nowdate(), "MMMM yyyy")
	church_name = church_doc.church_name if church_doc else ""
	context = {
		"church": church_doc,
		"church_address": church_address,
		"all_entries": all_entries,
		"show_church_label": False,
		"show_photos": show_photos,
		"show_roles": show_roles,
		"show_group_names": show_group_names,
		"show_membership": show_membership,
		"show_relationships": show_relationships,
		"show_phone": show_phone,
		"show_email": show_email,
		"show_address": show_address,
		"show_church_image": show_church_image,
		"birthdays": birthdays,
		"anniversaries": anniversaries,
		"missionaries": missionaries,
		"show_birthdays": show_birthdays,
		"show_anniversaries": show_anniversaries,
		"show_missionaries": show_missionaries,
		"positions": positions,
		"groups": groups,
		"show_group_roles": show_group_roles,
		"blank_back_cover": blank_back_cover,
		"show_page_numbers": show_page_numbers,
		"include_notes_page": include_notes_page,
		"booklet_printing": booklet_printing,
		"padding_pages": padding_pages,
		"website": website,
		"church_verse": church_verse,
		"generated_date": generated_date,
		# The footer prints the church and its date alone; the cover already names the document.
		"footer": get_css_string("  ·  ".join(part for part in (church_name, generated_date) if part)),
	}

	# Load the shipped template through the Jinja filesystem loader (path-only, so
	# no user-supplied string can ever be rendered as a template).
	return frappe.get_template(
		"churchit/cit_people/report/church_directory_report/church_directory.html"
	).render(context)


def get_month_day(month: int, day: int) -> str:
	"""*month* and *day* in the reader's language and order, such as "January 5" or "5 de enero"."""
	# 2000 is a leap year, so February 29 formats too.
	return format_skeleton(
		"MMMMd", date(2000, month, day), locale=(frappe.local.lang or "en").replace("-", "_")
	)


@frappe.whitelist(methods=["GET"])
def download_directory_pdf(**options) -> None:
	"""The church directory as a PDF download, logged in Access Log, for users who may open the report. Reads only.

	It takes get_directory_html's options. Rendered here because only Chromium prints page numbers and footers.
	"""
	refuse_readers_without_the_report()
	booklet_printing = frappe.utils.cint(options.get("booklet_printing"))
	document = get_paginated_directory(options)
	if booklet_printing and len(document.pages) % 4:
		# Fill the last sheet with notes pages, which end on the inside back cover
		padding_pages = -len(document.pages) % 4
		document = get_paginated_directory({**options, "padding_pages": padding_pages})
	pdf = document.write_pdf(dpi=200)
	if booklet_printing:
		pdf = impose_booklet(pdf)

	make_access_log(report_name=REPORT, file_type="PDF", method="Print", filters=options)
	frappe.local.response.filename = f"{_('Church Directory')}.pdf"
	frappe.local.response.filecontent = pdf
	frappe.local.response.type = "pdf"


def get_paginated_directory(options):
	"""The directory laid out into pages, ready to write as a PDF."""
	if not has_weasyprint():
		frappe.throw(_("Print Directory is not available on this version of Frappe yet."))

	from frappe.utils.pdf import inline_private_images
	from frappe.utils.weasyprint import import_weasyprint

	HTML, _CSS = import_weasyprint()
	html = inline_private_images(frappe.call(get_directory_html, **options))
	return HTML(string=html, base_url=frappe.utils.get_url()).render(dpi=200)


def has_weasyprint() -> bool:
	"""True on Frappe 16, which still ships WeasyPrint; Frappe 17 renders every PDF with Chrome."""
	return importlib.util.find_spec("frappe.utils.weasyprint") is not None


def get_css_string(text):
	"""*text* as a quoted CSS string, with every character that could end the string or the style escaped."""
	escaped = "".join(char if char.isalnum() or char == " " else f"\\{ord(char):x} " for char in text)
	return Markup(f'"{escaped}"')


def get_address_columns(Address):
	"""The printed address fields, blank when there is no address."""
	return [Coalesce(getattr(Address, field), "").as_(field) for field in ADDRESS_FIELDS]


def with_home_contacts(query, Person):
	"""*query* with each person's primary address, phone and email, else their family's."""
	Family = frappe.qb.DocType("Cit Family")
	Address = frappe.qb.DocType("Address")
	return (
		query.left_join(Family)
		.on(Family.name == Person.family)
		.left_join(Address)
		.on(
			Address.name
			== Coalesce(primary_address_query(Person), primary_address_query(Family, "Cit Family"))
		)
		.select(
			*get_address_columns(Address),
			Coalesce(primary_phone_query(Person), primary_phone_query(Family, "Cit Family")).as_(
				"primary_phone"
			),
			Coalesce(primary_email_query(Person), primary_email_query(Family, "Cit Family")).as_("email"),
		)
	)


def listed(query, Person, filters):
	"""*query* without the deceased, the people who asked to be left out of the directory, and those *filters* leave out."""
	filters = filters or {}
	query = query.where((Person.hide_from_directory == 0) & living_people_filter(Person))
	if frappe.utils.cint(filters.get("members_only")):
		query = query.where(is_active_member(Person))
	if frappe.utils.cint(filters.get("hide_non_active")):
		query = query.where(Person.membership_status == ACTIVE)
	return query


def get_families_with_hidden_contact(hide_non_active=False):
	"""Families whose primary contact is hidden, deceased, or not Active when *hide_non_active*."""
	Family = frappe.qb.DocType("Cit Family")
	Person = frappe.qb.DocType("Cit Person")
	is_hidden = (Person.hide_from_directory == 1) | ~living_people_filter(Person)
	if hide_non_active:
		is_hidden |= Coalesce(Person.membership_status, "") != ACTIVE
	# church-scope: only used to shorten names of families the scoped queries already listed
	families = (
		frappe.qb.from_(Family)
		.join(Person)
		.on(Person.name == Family.primary_contact)
		.select(Family.name)
		.where(is_hidden)
	)
	return set(families.run(pluck=True))


def listed_family_name(family_name, is_contact_hidden):
	"""*family_name*, cut to the surname when the primary contact it is named after is hidden ("Doe - John" to "Doe")."""
	if not is_contact_hidden:
		return family_name
	return family_name.rpartition(" - ")[0].strip() or family_name


def without_missionaries(query, Person, filters):
	"""*query* without the people the missionaries section already lists."""
	Missionary = frappe.qb.DocType("Cit Missionary")
	MissionaryPerson = frappe.qb.DocType("Cit Missionary Person")
	missionary_people = (
		frappe.qb.from_(MissionaryPerson)
		.join(Missionary)
		.on(Missionary.name == MissionaryPerson.parent)
		.select(MissionaryPerson.person)
		.where((MissionaryPerson.parenttype == "Cit Missionary") & is_current_missionary(Missionary))
	)
	return query.where(Person.name.notin(scoped(missionary_people, Missionary, filters)))


def get_missionary_people(missionaries):
	"""{missionary: [full names]} of the people on each missionary, in form order, without hidden or deceased people."""
	if not missionaries:
		return {}
	MissionaryPerson = frappe.qb.DocType("Cit Missionary Person")
	Person = frappe.qb.DocType("Cit Person")
	# church-scope: only the people of missionaries the scoped query already listed
	rows = (
		frappe.qb.from_(MissionaryPerson)
		.join(Person)
		.on(Person.name == MissionaryPerson.person)
		.select(MissionaryPerson.parent, Person.full_name)
		.where(
			(MissionaryPerson.parenttype == "Cit Missionary")
			& MissionaryPerson.parent.isin(missionaries)
			& (Person.hide_from_directory == 0)
			& living_people_filter(Person)
		)
		.orderby(MissionaryPerson.idx)
		.run(as_dict=True)
	)
	people = {}
	for row in rows:
		people.setdefault(row.parent, []).append(row.full_name)
	return people


def get_positions_by_person(filters):
	"""{person: [position names]} of the positions each listed person holds today, by start date."""
	Position = frappe.qb.DocType("Cit Position")
	positions = {}
	for row in held_positions(filters).orderby(Position.start_date).run(as_dict=True):
		positions.setdefault(row.person, []).append(row.position)
	return positions


def get_position_holders(filters):
	"""{position name: {person: full name}} of the positions held today, by name, with the holders by first name."""
	Person = frappe.qb.DocType("Cit Person")
	Position = frappe.qb.DocType("Cit Position")
	query = (
		held_positions(filters)
		.orderby(Position.position)
		.orderby(Person.first_name)
		.orderby(Person.last_name)
	)
	holders = {}
	for row in query.run(as_dict=True):
		holders.setdefault(row.position, {})[row.person] = row.full_name
	return holders


def held_positions(filters):
	"""A query of the positions that the people the directory lists hold today."""
	Person = frappe.qb.DocType("Cit Person")
	Position = frappe.qb.DocType("Cit Position")
	PositionType = frappe.qb.DocType("Cit Position Type")
	today = frappe_today()
	query = (
		frappe.qb.from_(Position)
		.join(Person)
		.on(Person.name == Position.parent)
		.left_join(PositionType)
		.on(PositionType.name == Position.position)
		.select(
			Person.name.as_("person"),
			Person.full_name,
			Coalesce(PositionType.position, Position.position).as_("position"),
		)
		.where(
			(Position.parenttype == "Cit Person")
			& Position.position.isnotnull()
			& (Position.start_date.isnull() | (Position.start_date <= today))
			& (Position.end_date.isnull() | (Position.end_date >= today))
		)
	)
	return scoped(listed(query, Person, filters), Person, filters)


def is_directory_group(Group):
	"""Condition: the group is not Inactive and has Show in Directory ticked."""
	return (Group.show_in_directory == 1) & (Coalesce(Group.status, "") != "Inactive")


def get_directory_groups(filters, show_members=False):
	"""The groups the directory may show, and with *show_members* the members of each one."""
	Group = frappe.qb.DocType("Cit Group")
	groups_query = (
		frappe.qb.from_(Group)
		.select(Group.name, Group.group_name, Group.description)
		.where(is_directory_group(Group))
		.orderby(Group.group_name)
	)
	groups = scoped(groups_query, Group, filters).run(as_dict=True)

	members = get_group_members([group.name for group in groups], filters) if show_members else {}
	for group in groups:
		group["members"] = members.get(group.name, [])
	return groups


def get_group_members(groups, filters):
	"""{group: [rows with full_name and role]} by first name, without the people the directory leaves out."""
	if not groups:
		return {}
	GroupMember = frappe.qb.DocType("Cit Group Member")
	Person = frappe.qb.DocType("Cit Person")
	# church-scope: only the members of groups the scoped query already listed
	query = (
		frappe.qb.from_(GroupMember)
		.join(Person)
		.on(Person.name == GroupMember.person)
		.select(GroupMember.parent, Person.full_name, GroupMember.group_role.as_("role"))
		.where((GroupMember.parenttype == "Cit Group") & GroupMember.parent.isin(groups))
		.orderby(Person.first_name)
		.orderby(Person.last_name)
	)
	members = {}
	for row in listed(query, Person, filters).run(as_dict=True):
		members.setdefault(row.parent, []).append(row)
	return members


def get_group_names_by_person(filters):
	"""{person: [group names]} by group name, of the groups the directory may show."""
	Group = frappe.qb.DocType("Cit Group")
	GroupMember = frappe.qb.DocType("Cit Group Member")
	query = (
		frappe.qb.from_(GroupMember)
		.join(Group)
		.on(Group.name == GroupMember.parent)
		.select(GroupMember.person, Group.group_name)
		.where((GroupMember.parenttype == "Cit Group") & is_directory_group(Group))
		.orderby(Group.group_name)
	)
	group_names = {}
	for row in scoped(query, Group, filters).run(as_dict=True):
		names = group_names.setdefault(row.person, [])
		if row.group_name not in names:
			names.append(row.group_name)
	return group_names


def header_church(filters):
	"""The church named in the directory header: the one selected or allowed, else the root."""
	churches = church_filter(filters)
	return churches[0] if churches and len(churches) == 1 else root_church()


def scoped_families(query, Family, Person, filters):
	"""Families with at least one member the user may see.

	A family belongs to its primary contact's church, so a member who moved
	to a branch would otherwise vanish from that branch's directory.
	"""
	churches = church_filter(filters)
	if churches is None:
		return query
	members = frappe.qb.from_(Person).select(Person.family).where(Person.church.isin(churches))
	return query.where(Family.name.isin(members))
