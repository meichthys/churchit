# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""What a portal member, a Website User who signs in to the portal, may reach.

Staff are System Users and never pass through here. A member's own requests,
sign-ups and bookings are theirs through `if_owner` DocPerms; this module covers
the records other people own. Staff also record pledges and sign-ups for a member,
so a member reads those that name them as well (`has_own_record_permission`).
"""

from datetime import date

import frappe
from frappe import N_, _
from frappe.model import table_fields
from frappe.permissions import AUTOMATIC_ROLES
from frappe.rate_limiter import rate_limit
from frappe.utils import getdate

from churchit.church_scope import church_filters, is_scoped, session_church, session_person
from churchit.cit_people.derived import years_since
from churchit.cit_people.family_relations import get_gendered_type
from churchit.cit_people.household import (
	ADULT,
	CHILD,
	can_add_child,
	can_edit,
	get_editable_children,
	role_of,
)
from churchit.cit_people.matching import SHARES_NOTHING, find_matches, record_possible_duplicates
from churchit.cit_people.membership import VISITOR

PERSONAL_DETAILS = "personal-details"
# The doctypes whose attachments must be private, with the message that refuses a public one.
PRIVATE_ATTACHMENTS = {
	"Cit Group File": N_("Files of a group are private. Upload the file again with Private ticked."),
	"Cit Discipline Case": N_(
		"Files of a discipline case are private. Upload the file again with Private ticked."
	),
	**dict.fromkeys(
		(
			"Cit Pay Run",
			"Cit Pay Slip",
			"Cit Payroll Due Item",
			"Cit Payroll Employer",
			"Cit Payroll Worker",
			"Cit US Tax Answers",
		),
		N_("Files of payroll are private. Upload the file again with Private ticked."),
	),
}
# The fields of a Person that a member changes on the My Details page, in page order.
PERSONAL_DETAILS_EDITABLE = (
	"first_name",
	"last_name",
	"gender",
	"birthday",
	"photo",
	"alergies",
	"emails",
	"phones",
	"marital_status",
	"anniversary",
	"hide_from_directory",
	"share_email",
	"share_address",
	"share_phone",
	"share_birthday",
	"exclude_from_ai",
)
# Shown to the member, never changed by them. The office keeps the addresses.
PERSONAL_DETAILS_READ_ONLY = ("addresses",)
MEMBER_ROLE = "Church User"
# The roles that give a member one narrow desk job: check-in, follow-up cards, church discipline or payroll. A
# member who holds only these is still a portal member, and Church User's rights still carry the member limits.
NARROW_DESK_ROLES = frozenset(
	{
		"Church Check-In",
		"Church Follow-up",
		"Church Discipline",
		"Church Payroll",
		"Church Payroll Editor",
	}
)
# What a member may name as the recipient of a prayer or alms request.
RECIPIENT_DOCTYPES = ("Cit Person", "Cit Family", "Cit Group", "Cit Ministry", "Cit Missionary")


def is_portal_member(user=None) -> bool:
	"""True for a signed-in member: a Website User, or a user whose desk roles are all NARROW_DESK_ROLES."""
	user = user or frappe.session.user
	if user == "Guest":
		return False
	if frappe.get_cached_value("User", user, "user_type") == "Website User":
		return True
	desk_roles = {
		role
		for role in frappe.get_roles(user)
		if role not in AUTOMATIC_ROLES and frappe.get_cached_value("Role", role, "desk_access")
	}
	return desk_roles <= NARROW_DESK_ROLES


def person_query_conditions(user=None, doctype=None):
	"""permission_query_conditions for Person: a member lists their own record and the Children they may edit."""
	user = user or frappe.session.user
	if not is_member_only("Cit Person", user):
		return ""
	own = f"`tabCit Person`.`user` = {frappe.db.escape(user)}"
	children = ", ".join(frappe.db.escape(child) for child in get_editable_children(user))
	return f"({own} or `tabCit Person`.`name` in ({children}))" if children else own


def refuse_other_people_to_members(doc, ptype=None, user=None):
	"""has_permission hook for Person: a member reaches their own Person and the Children they may edit.

	They read and write those Children (`household.can_edit`) and nothing more, so a Pickup Restriction that
	names them takes away both. Frappe reads any falsy return as a refusal, so everyone else gets True.
	"""
	user = user or frappe.session.user
	if not is_member_only("Cit Person", user, ptype or "read") or doc.get("user") == user:
		return True
	return ptype in ("read", "write") and can_edit(user, doc.name)


def refuse_member_edits_beyond_personal_details(person):
	"""A member edits a Person on the My Details page, so only PERSONAL_DETAILS_EDITABLE may change.

	The page sets nothing else, so anything more came straight through the API:
	a membership status, a family or a spouse set by the member. Nor may a member add
	a person that way. A save that ignores permissions is the app's own, such as the Person a
	member's sign-in adds, a child an Adult adds, or a visitor a check-in volunteer adds.
	"""
	if not is_portal_member() or person.flags.ignore_permissions:
		return
	if person.is_new():
		frappe.throw(_("Ask the church office to add a person."), frappe.PermissionError)
	# The page shows the addresses (PERSONAL_DETAILS_READ_ONLY), but only the office changes them.
	refuse_changes_beyond(person, set(PERSONAL_DETAILS_EDITABLE))


def refuse_member_edits_beyond_photo(family):
	"""A member changes only their household's photo, on the My Household page.

	`refuse_other_families_to_members` lets an Adult write their own Family, so anything more came straight
	through the API. `Family.validate` calls this before it changes anything itself. A save that ignores
	permissions is the app's own, such as a Person joining the roster.
	"""
	if is_portal_member() and not family.flags.ignore_permissions:
		refuse_changes_beyond(family, {"photo"})


def refuse_changes_beyond(doc, allowed: set[str]) -> None:
	"""Refuse a save of *doc* that changes a field outside *allowed*, naming the fields it changed."""
	before = doc.get_doc_before_save()
	changed = [
		df.label or df.fieldname
		for df in doc.meta.fields
		if df.fieldname not in allowed and get_comparable(doc, df) != get_comparable(before, df)
	]
	if changed:
		frappe.throw(
			_("Ask the church office to change {0}.").format(", ".join(_(label) for label in changed)),
			frappe.PermissionError,
		)


@frappe.whitelist(methods=["POST"])
@rate_limit(limit=20, seconds=60 * 60)
def add_household_child(first_name: str, last_name: str, birthday: str, gender: str) -> str:
	"""Add a child under People Settings' adult age to the caller's own household, for an Adult of it. Changes data.

	The member app's My Household page calls it. The child is a Visitor of the household's church who shares nothing in the directory. The people
	they may be are left to staff as possible duplicates. Returns the new Person.
	"""
	from churchit.cit_people.accounts import PORTAL  # accounts imports this module, through its own imports

	adult = session_person()
	if not adult or role_of(adult) != ADULT:
		frappe.throw(_("Only an adult of a household adds a child to it."), frappe.PermissionError)
	if not can_add_child(adult):
		frappe.throw(_("Ask the church office to add a person."), frappe.PermissionError)
	if not (first_name or "").strip() or not birthday:
		frappe.throw(_("Enter the child's first name and birthday."))
	# Store the date that was checked: the database reads some forms, such as 05-01-10, as another date.
	born = getdate(birthday)
	refuse_an_adult_birthday(born)

	family = frappe.db.get_value("Cit Person", adult, "family")
	# Lock the household first, so two children added at once both keep their roster rows.
	church = frappe.db.get_value("Cit Family", family, "church", for_update=True)
	child = frappe.get_doc(
		{
			"doctype": "Cit Person",
			"first_name": first_name.strip(),
			"last_name": (last_name or "").strip(),
			"gender": gender,
			"birthday": born,
			"church": church,
			"family": family,
			"membership": VISITOR,
			"source": PORTAL,
			**SHARES_NOTHING,
		}
	)
	child.insert(ignore_permissions=True)
	mark_as_child(family, child)

	candidate = {"first_name": child.first_name, "last_name": child.last_name, "birth_date": child.birth_date}
	record_possible_duplicates(child.name, find_matches(candidate, church=church, exclude=child.name))
	return child.name


def refuse_an_adult_birthday(birthday: date) -> None:
	"""Refuse a birthday in the future, or one at or over People Settings' adult age: the office adds adults."""
	if birthday > getdate():
		frappe.throw(_("A birthday cannot be in the future."))
	adult_age = frappe.db.get_single_value("Cit People Settings", "adult_age")
	if years_since(birthday) >= adult_age:
		frappe.throw(
			_("Add only a child under {0}. To add someone older, contact the church office.").format(
				adult_age
			)
		)


def mark_as_child(family_name: str, child) -> None:
	"""Make *child*'s roster row, which `Person.on_update` added, a Child and a Son or Daughter by gender."""
	family = frappe.get_doc("Cit Family", family_name)
	row = next(member for member in family.members if member.member == child.name)
	row.household_role = CHILD
	row.relationship_to_primary_contact = get_gendered_type("child", child.gender)
	family.save(ignore_permissions=True)


def get_comparable(doc, df):
	"""A field's value in a form two loads of the same record compare equal on."""
	if df.fieldtype in table_fields:
		return [
			row.as_dict(no_default_fields=True, no_child_table_fields=True) for row in doc.get(df.fieldname)
		]
	return doc.get(df.fieldname)


def get_recipient_filters(doctype):
	"""Filters for the records a member may name as a recipient: their church's and shared ones."""
	if doctype not in RECIPIENT_DOCTYPES:
		frappe.throw(
			_("{0} cannot be the recipient of a request.").format(_(doctype)), frappe.PermissionError
		)
	filters = church_filters(session_church()) if is_scoped(frappe.get_meta(doctype)) else {}
	if doctype == "Cit Group":
		filters["public"] = 1
	return filters


def validate_members_recipient(doc):
	"""Refuse a recipient the member could not have picked in the member app's search.

	It applies to a portal member and to any save from the member app. The request stores
	the recipient's title, so without this a member could post any record's name and read
	its title back off their own request.
	"""
	if not doc.recipient or not (is_portal_member() or doc.flags.from_member_app):
		return
	filters = get_recipient_filters(doc.recipient_type)
	if not frappe.db.exists(doc.recipient_type, {"name": doc.recipient, **filters}):
		frappe.throw(_("Choose a recipient from your church."), frappe.PermissionError)


def refuse_other_families_to_members(doc, ptype=None, user=None) -> bool:
	"""has_permission hook for Family: a member reads only their own household, and only its Adults write it.

	What an Adult may change is the photo alone (`refuse_member_edits_beyond_photo`).
	"""
	user = user or frappe.session.user
	if not is_member_only("Cit Family", user, ptype or "read"):
		return True
	own = frappe.db.get_value("Cit Person", {"user": user}, ["name", "family"], as_dict=True)
	if not own or not own.family or own.family != doc.name:
		return False
	if ptype == "write":
		return role_of(own.name) == ADULT
	return ptype == "read"


def family_query_conditions(user=None, doctype=None) -> str:
	"""permission_query_conditions for Family: a member lists only their own household."""
	user = user or frappe.session.user
	if not is_member_only("Cit Family", user):
		return ""
	family = frappe.db.get_value("Cit Person", {"user": user}, "family")
	return f"`tabCit Family`.`name` = {frappe.db.escape(family)}" if family else "1 = 0"


def get_household_if_adult(person: str | None) -> str | None:
	"""The family *person* is an Adult of, whose household pledges they read too."""
	family = person and frappe.db.get_value("Cit Person", person, "family")
	return family if family and role_of(person) == ADULT else None


def has_own_record_permission(doc, ptype=None, user=None) -> bool:
	"""has_permission hook for Pledge and Event Sign-Up: a member reaches only their own.

	Their own is a record that names their Person or that they made. A pledge that names a household
	is also the household's Adults'. Church User reads every record and writes only those it made
	(`if_owner`), so this hook is what keeps a member to their own. Frappe reads any falsy return as a
	refusal, so staff get True.
	"""
	user = user or frappe.session.user
	if not is_member_only(doc.doctype, user) or doc.get("owner") == user:
		return True
	person = frappe.db.get_value("Cit Person", {"user": user}, "name")
	if not person:
		return False
	family = doc.get("family")
	return doc.get("person") == person or bool(family and family == get_household_if_adult(person))


def own_records_query_conditions(user=None, doctype=None) -> str:
	"""permission_query_conditions for Pledge and Event Sign-Up: a member lists only their own."""
	user = user or frappe.session.user
	if not is_member_only(doctype, user):
		return ""
	table = f"`tab{doctype}`"
	own = f"{table}.`owner` = {frappe.db.escape(user)}"
	person = frappe.db.get_value("Cit Person", {"user": user}, "name")
	if not person:
		return own

	conditions = [own, f"{table}.`person` = {frappe.db.escape(person)}"]
	family = get_household_if_adult(person) if frappe.get_meta(doctype).has_field("family") else None
	if family:
		conditions.append(f"{table}.`family` = {frappe.db.escape(family)}")
	return f"({' or '.join(conditions)})"


def is_member_only(doctype: str, user: str, ptype: str = "read") -> bool:
	"""True when *user* has *ptype* on *doctype* only through Church User, as a portal member does.

	The member limits then apply to that right, also for a member with a narrow desk job, whose own role
	may give other rights on the doctype (Church Check-In reads every Person, but writes none).
	"""
	holders = {
		perm.role
		for perm in frappe.get_meta(doctype).permissions
		if perm.get(ptype) and not perm.if_owner and not perm.permlevel and perm.role != MEMBER_ROLE
	}
	return not holders & set(frappe.get_roles(user))


def has_group_file_permission(doc, ptype=None, user=None) -> bool:
	"""A portal member reaches only the files of the groups they belong to.

	Adding one also needs a leader (`GroupFile.validate`).
	"""
	user = user or frappe.session.user
	if not is_member_only("Cit Group File", user, ptype or "read"):
		return True
	person = frappe.db.get_value("Cit Person", {"user": user}, "name")
	return bool(person) and bool(
		frappe.db.exists(
			"Cit Group Member", {"parenttype": "Cit Group", "parent": doc.get("group"), "person": person}
		)
	)


def group_file_query_conditions(user=None, doctype=None) -> str:
	"""For a portal member, only the Group Files of their groups."""
	user = user or frappe.session.user
	if not is_member_only("Cit Group File", user):
		return ""
	person = frappe.db.get_value("Cit Person", {"user": user}, "name")
	if not person:
		return "1 = 0"
	return (
		"`tabCit Group File`.`group` in (select `parent` from `tabCit Group Member` "
		f"where `parenttype` = 'Cit Group' and `person` = {frappe.db.escape(person)})"
	)


def refuse_public_files_of_private_records(doc, method=None) -> None:
	"""A file attached to a Group File, a Discipline Case or a payroll record is private.

	File's own before_insert has already written a public file to disk by now, so a public one is
	refused rather than flagged private.
	"""
	message = PRIVATE_ATTACHMENTS.get(doc.attached_to_doctype)
	if message and not doc.is_private:
		frappe.throw(_(message))
