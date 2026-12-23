# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Church scoping shared by reports, public pages and the wildcard validate hook."""

from collections.abc import Callable
from typing import Any

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint, cstr
from frappe.utils.nestedset import get_descendants_of

CHURCH_FIELD = "church"
SHARED_FIELD = "is_shared"
SHARED_BY_FIELD = "shared_by_church"
# A shared record holds this in `church`. Frappe's own permission clause reads
# `church is empty or church in (yours)`, so the empty string is what makes a
# record visible to every church without a line of query code.
SHARED = ""
# Per-user default: a church picked in a report filter also brings its branches.
EXPAND_FILTER_DEFAULT = "church_filter_includes_branches"

# The people directory. Every church reads it, the way one congregation spread
# over several campuses expects, unless Church Features keeps it private. Either
# way only a person's own church may change them.
PEOPLE_DOCTYPES = ("Cit Person", "Cit Family")
READ_PERMISSIONS = ("read", "select", "print", "email", "report", "export")

# Doctypes a church may hand to every other church: reusable content, the supplier
# directory, the places and equipment that satellite congregations share, the
# occasions they hold together (a joint service, an organisation-wide board
# meeting), and the two containers money runs through, Fund and Ministry.
#
# Belief is here rather than global: branches normally hold one statement of faith,
# so its box defaults to ticked, but a branch that differs can keep its own.
#
# Fund and Ministry are containers, not money. Every gift and every expense keeps
# the church that gave or spent it, so per-church figures come from those rows at
# read time; what a shared container holds is the joint pot, which is the point of
# sharing one. The consequence is worth saying out loud: sharing a fund publishes
# its balance and its ledger to every church, and sharing a ministry publishes its
# combined spending. Both are the owning church's decision, one record at a time.
#
# Listing a doctype here only offers the checkbox. Nothing is shared until someone
# ticks it on a record, and only the church in `shared_by_church` may untick it.
SHAREABLE_DOCTYPES = (
	"Cit Belief",
	"Cit Asset",
	"Cit Fund",
	"Cit Event",
	"Cit Location",
	"Cit Meeting Minutes",
	"Cit Ministry",
	"Cit Question Set",
	"Cit Room",
	"Cit Sermon",
	"Cit Sermon Handout",
	"Cit Sermon Series",
	"Cit Song",
	"Cit Vendor",
)


def is_multi_church():
	"""True when the Church Features switch is on."""
	return is_feature_enabled("enable_multi_church")


def is_people_directory_private():
	"""True when Church Features keeps each church's people and families to itself."""
	return is_feature_enabled("private_people")


def is_feature_enabled(fieldname):
	"""True when a Church Features checkbox is ticked, read from Frappe's cached document, which a save clears.

	Off until migrate has synced the field: pre-model-sync patches still save
	records (their own Patch Log among them) on the schema being upgraded.
	"""
	try:
		meta = frappe.get_meta("Cit Features")
	except frappe.DoesNotExistError:
		frappe.clear_last_message()
		return False
	return meta.has_field(fieldname) and bool(cint(frappe.get_single_value("Cit Features", fieldname)))


def get_transaction_cached(doctype: str, key: tuple, compute: Callable[[], Any]) -> Any:
	"""The value that *compute* returns, kept in Frappe's per-transaction value cache of *doctype*.

	Frappe empties that cache when a *doctype* record is saved, deleted or changed with set_value,
	and at each commit or rollback. So a value that one website request asks for several times is
	read once, and a save in the same request makes the next call read it again. A raw SQL write
	does not empty the cache. The key is a tuple, so it never matches a record name.
	"""
	cache = frappe.db.value_cache[doctype]
	if key not in cache:
		cache[key] = compute()
	return cache[key]


def root_church():
	"""Name of the church without a parent, or None before setup creates it."""
	return get_transaction_cached(
		"Cit Church",
		("root_church",),
		lambda: frappe.db.get_value(
			"Cit Church", {"parent_church": ("is", "not set")}, "name", order_by="lft asc"
		),
	)


def is_scoped(meta):
	"""True when the doctype carries its own `church` Link (child tables and Singles never do)."""
	field = meta.get_field(CHURCH_FIELD)
	return bool(
		field
		and field.fieldtype == "Link"
		and field.options == "Cit Church"
		and not meta.istable
		and not meta.issingle
	)


def scoped_doctypes():
	"""Churchit doctypes that carry a `church` Link. The doctype JSON is the registry."""
	candidates = frappe.get_all(
		"DocField",
		filters={"fieldname": CHURCH_FIELD, "fieldtype": "Link", "options": "Cit Church"},
		pluck="parent",
	)
	return sorted(
		frappe.get_all(
			"DocType",
			filters={
				"name": ("in", candidates),
				"module": ("in", frappe.get_module_list("churchit")),
				"istable": 0,
				"issingle": 0,
			},
			pluck="name",
		)
	)


def allowed_churches(user=None):
	"""Churches the user may see, or None when unrestricted."""
	user = user or frappe.session.user
	if not is_multi_church() or user == "Administrator":
		return None
	permissions = frappe.permissions.get_user_permissions(user).get("Cit Church")
	if not permissions:
		return None
	return sorted({permission.get("doc") for permission in permissions})


def has_church_access(user, church):
	"""True when *user* may see *church*'s records: always for a shared record, or a user holding no church."""
	if not church:
		return True
	allowed = allowed_churches(user)
	return allowed is None or church in allowed


def requested_church():
	"""The published church the current page is about, when ``?church=`` names one.

	Only a published church counts: the value arrives in the query string, so a
	visitor could otherwise name any church on the site.
	"""
	form_dict = getattr(frappe.local, "form_dict", None)
	requested = cstr(form_dict.get(CHURCH_FIELD)) if form_dict else None
	return requested if requested and frappe.db.get_value("Cit Church", requested, "publish") else None


def default_church(user=None):
	"""The church a new record belongs to when it names none of its own.

	The reader's own church comes first: staff work in one church whatever page
	they last opened. A visitor has none, so the branch whose public page took
	the record is what settles where it lands, rather than the main church.
	"""
	return frappe.defaults.get_user_default("Cit Church", user) or requested_church() or root_church()


def church_filter_includes_branches(user=None):
	"""True when the user chose to have a picked church bring its branches along.

	Read from the row itself: the user-defaults cache is per worker and lags a
	change by a request or two, which would make the banner switch look broken.
	"""
	value = frappe.db.get_value(
		"DefaultValue", {"parent": user or frappe.session.user, "defkey": EXPAND_FILTER_DEFAULT}, "defvalue"
	)
	return bool(cint(value))


def church_filter(filters):
	"""Churches a report may show: the requested one, else every allowed one, else None.

	A requested church narrows the way a list filter does, unless the user
	turned on branch expansion, in which case its branches come along too.
	Leaving the filter blank shows every church the user has in scope.
	A single-church site saves records without a church, so it never narrows.
	"""
	if not is_multi_church():
		return None
	requested = (filters or {}).get(CHURCH_FIELD)
	allowed = allowed_churches()
	if not requested:
		return allowed
	if allowed is not None and requested not in allowed:
		frappe.throw(_("You do not have access to church {0}").format(requested), frappe.PermissionError)
	churches = [requested]
	if church_filter_includes_branches():
		churches += get_descendants_of("Cit Church", requested)
	return [church for church in churches if allowed is None or church in allowed]


def scoped(query, table, filters):
	"""Restrict a query builder query to the churches the reader may see.

	Pass the table that owns `church`; for a child table, scope its parent and join.
	Shared records come along, the way they do in a list view.
	"""
	churches = church_filter(filters)
	return query.where(table.church.isin([*churches, SHARED])) if churches is not None else query


def church_query_filters(filters):
	"""The equivalent of scoped() for frappe.get_all and frappe.db.count callers."""
	churches = church_filter(filters)
	return {CHURCH_FIELD: ("in", [*churches, SHARED])} if churches is not None else {}


def has_church_column(filters) -> bool:
	"""True when a report may mix churches: no church picked and the reader sees more than one."""
	if not is_multi_church() or (filters or {}).get(CHURCH_FIELD):
		return False
	allowed = allowed_churches()
	return allowed is None or len(allowed) > 1


def get_church_columns(filters) -> list[dict]:
	"""The Church column of a scoped report, or no column.

	Add it to the columns and select `church` in the query:
	`columns = [*get_columns(), *get_church_columns(filters)]`.
	"""
	if not has_church_column(filters):
		return []
	return [
		{
			"label": _("Church"),
			"fieldname": CHURCH_FIELD,
			"fieldtype": "Link",
			"options": "Cit Church",
			"width": 140,
		}
	]


def church_filters(church, **filters):
	"""Filters for a public page: the selected church and whatever is shared with it."""
	if is_multi_church() and church:
		filters[CHURCH_FIELD] = ("in", [church, SHARED])
	return filters


def selected_church_filters(**filters):
	"""church_filters for the church the current page is about, as a Jinja method.

	Website templates are edited by churches, so resolving the selection here
	keeps a page one call away from being scoped correctly.
	"""
	from churchit.cit_foundations.doctype.cit_church.cit_church import selected_church_name

	return church_filters(selected_church_name(), **filters)


def session_person():
	"""The Person linked to the logged-in user, or None."""
	user = frappe.session.user
	if user == "Guest":
		return None
	return get_transaction_cached(
		"Cit Person",
		("session_person", user),
		lambda: frappe.db.get_value("Cit Person", {"user": user}, "name"),
	)


def session_church():
	"""The church of the logged-in user's Person, or None."""
	person = session_person()
	return frappe.db.get_value("Cit Person", person, CHURCH_FIELD) if person else None


def document_church(doc):
	"""The church a document belongs to, following a child row to its parent."""
	if doc.get(CHURCH_FIELD):
		return doc.get(CHURCH_FIELD)
	parenttype = doc.get("parenttype")
	if parenttype and doc.get("parent") and frappe.get_meta(parenttype).has_field(CHURCH_FIELD):
		return frappe.db.get_value(parenttype, doc.get("parent"), CHURCH_FIELD)
	return None


def is_shareable(doc):
	"""True when this doctype lets a church hand the record to every other church."""
	return doc.doctype in SHAREABLE_DOCTYPES and doc.meta.has_field(SHARED_FIELD)


def inherits_a_shared_church(doc):
	"""True when this record takes its church from a record that is shared with every church.

	A booking of a shared room is the case that matters: it has to stay visible
	to every church, or a branch reads an empty diary for a room already taken.
	"""
	field = doc.meta.get_field(CHURCH_FIELD)
	if not field or not field.fetch_from:
		return False
	source_field = field.fetch_from.split(".")[0]
	source = doc.get(source_field)
	if not source:
		return False
	source_doctype = doc.meta.get_field(source_field).options
	return frappe.db.get_value(source_doctype, source, CHURCH_FIELD) == SHARED


def is_being_unshared(doc):
	"""True when this save takes a record that was shared with every church back."""
	before = doc.get_doc_before_save()
	return bool(before and cint(before.get(SHARED_FIELD)) and not cint(doc.get(SHARED_FIELD)))


def belongs_to_another_church(owner_church):
	"""True when a shared record came from a church the caller does not hold.

	Administrator belongs to no church and may do as it likes. Everyone else is
	judged by the churches they hold, and holding none means unrestricted
	*reading*, not ownership of what other churches shared.
	"""
	if not owner_church or frappe.session.user == "Administrator":
		return False
	return owner_church not in (allowed_churches() or [])


def only_the_sharing_church_may(doc, message):
	"""Refuse an action on a record another church shared with this one, with *message* ({0} the church, {1} the doctype).

	A shared record is readable and writable by every church, so without this a
	branch could untick the box on something the main church shared, or delete it
	outright, and pull it out of the whole organisation, itself included. Sharing
	is the owner's decision to reverse; a recipient asks.

	Code saving with ``ignore_permissions`` is asserting it knows better, so
	patches, scheduled jobs and the sample data loader are left alone.
	"""
	owner_church = doc.get(SHARED_BY_FIELD)
	if not belongs_to_another_church(owner_church):
		return

	frappe.throw(
		message.format(
			frappe.db.get_value("Cit Church", owner_church, "church_name") or owner_church,
			_(doc.doctype),
		),
		frappe.PermissionError,
	)


def refuse_unsharing_by_another_church(doc):
	"""Only the church that shared a record may untick the box."""
	if doc.flags.ignore_permissions or not doc.meta.has_field(SHARED_BY_FIELD) or doc.is_new():
		return
	if not is_being_unshared(doc):
		return
	only_the_sharing_church_may(
		doc.get_doc_before_save(),
		_("Only {0} can stop sharing this {1}, because they shared it with your church."),
	)


def refuse_deleting_another_churches_record(doc, method=None):
	"""doc_events on_trash hook: a recipient church may not delete what was shared with it.

	Unticking the box is already refused for a recipient, and deleting the record
	is the same loss for every other church through a door of its own.
	"""
	if doc.flags.ignore_permissions or not is_multi_church() or not is_scoped(doc.meta):
		return
	if not is_shareable(doc) or not cint(doc.get(SHARED_FIELD)):
		return
	only_the_sharing_church_may(
		doc, _("Only {0} can delete this {1}, because they shared it with your church.")
	)


def restamp_dependents(doc):
	"""Give the records that took their church from this one its own church back.

	A booking of a shared room is stamped as shared when it is made, so every
	church reads the same diary. Nothing revisited that when the room stopped
	being shared, which left the booking, and whoever made it, on show to every
	church for good.
	"""
	for doctype in scoped_doctypes():
		meta = frappe.get_meta(doctype)
		field = meta.get_field(CHURCH_FIELD)
		if not field or not field.fetch_from:
			continue
		source_field = meta.get_field(field.fetch_from.split(".")[0])
		if not source_field or source_field.options != doc.doctype:
			continue
		frappe.db.set_value(
			doctype,
			{source_field.fieldname: doc.name, CHURCH_FIELD: SHARED},
			CHURCH_FIELD,
			doc.get(CHURCH_FIELD),
			update_modified=False,
		)


def refuse_another_churches_record(doc, doctype, name, church=None):
	"""Refuse *doc* when it points at a *doctype* record belonging to a different church than *church*.

	Money carries the church that gave or spent it, and the fund it lands in has
	to be one that church may use: its own, or one shared with every church. The
	hole this closes is an indirect one, where a global Expense Type names a fund
	and every church's expenses of that type debit it.

	Churches are compared rather than permissions, because the writes that most
	need the check run with ``ignore_permissions``: an online gift, the scheduled
	missionary expenses, the sample data loader.

	The church a new record is about to take is resolved here rather than read off
	the document: ``ensure_church`` settles it on the same ``validate``, and a
	doc_events handler runs after the controller's own method. A shared record has
	no church of its own, so its caller passes the church it acts for.
	"""
	if not is_multi_church() or not name:
		return
	owner = frappe.db.get_value(doctype, name, CHURCH_FIELD)
	church = church or document_church(doc) or default_church()
	if not owner or not church or owner == church:
		return

	frappe.throw(
		_(
			"{0} {1} belongs to another church. Tick Shared with all churches on it, or choose one of {2}."
		).format(
			_(doctype),
			frappe.bold(readable_title(doctype, name)),
			frappe.db.get_value("Cit Church", church, "church_name") or church,
		),
		frappe.PermissionError,
	)


def readable_title(doctype: str, name: str) -> str:
	"""The title of *name* when the user may read it, else *name*, so a guessed name reveals nothing."""
	title_field = frappe.get_meta(doctype).get_title_field()
	if title_field == "name" or not frappe.has_permission(doctype, "read", doc=name):
		return name
	return frappe.db.get_value(doctype, name, title_field) or name


def refuse_another_churches_fund(doc: Document, fund: str | None) -> None:
	"""Refuse *fund* unless it is shared or belongs to the church that takes *doc*'s payments.

	That church is *doc*'s own, or the church that shared *doc*. `refuse_another_churches_record` reads a
	shared record's empty church as the editor's default church, so it cannot judge a shared Event.
	"""
	if not is_multi_church() or not fund:
		return
	owner = frappe.db.get_value("Cit Fund", fund, CHURCH_FIELD)
	church = doc.get(CHURCH_FIELD) or doc.get(SHARED_BY_FIELD) or default_church()
	if not owner or owner == church:
		return

	frappe.throw(
		_("Fund {0} belongs to another church. Choose a fund of {1} or a shared one.").format(
			frappe.bold(readable_title("Cit Fund", fund)),
			frappe.db.get_value("Cit Church", church, "church_name") or church,
		),
		frappe.PermissionError,
	)


def refuse_another_churches_parent(doc: Document, link_field: str, message: str) -> None:
	"""Refuse a change of *link_field* to or from a record of a church the user cannot see.

	For a doctype whose `church` comes from *link_field* through `fetch_from`: Frappe checks
	the create right before `church` is fetched, and the write right on the record as sent,
	so it sees neither whose record the link names nor whose record this was. *message* gets
	the title of the record the caller linked as {0}. A stored record of another church is
	refused without its title, so a guessed name tells the caller nothing. Writes with
	ignore_permissions are the app's own.
	"""
	if doc.flags.ignore_permissions or not doc.has_value_changed(link_field):
		return
	before = doc.get_doc_before_save()
	if before and not has_church_access(frappe.session.user, before.get(CHURCH_FIELD)):
		frappe.throw(_("This {0} belongs to another church.").format(_(doc.doctype)), frappe.PermissionError)

	doctype = doc.meta.get_field(link_field).options
	link = doc.get(link_field)
	if not link or has_church_access(frappe.session.user, frappe.db.get_value(doctype, link, CHURCH_FIELD)):
		return
	title_field = frappe.get_meta(doctype).title_field
	title = (title_field and frappe.db.get_value(doctype, link, title_field)) or link
	frappe.throw(message.format(title), frappe.PermissionError)


def refuse_changing_another_churches_people(doc, ptype=None, user=None):
	"""has_permission hook for Person and Family: only their own church may change them.

	Their `church` Link ignores user permissions so that every church can read
	the directory, which leaves this as the only check on writes. Both the stored
	church and the one being saved count, so nobody can take a person over by
	editing the field. Frappe reads any falsy return, None included, as a refusal.

	A call without *ptype* asks for every right at once, the desk's form load
	among them, and a refusal there would take reading away too. The form locks
	itself instead (`church.lock_another_churchs_people`).
	"""
	if not ptype or ptype in READ_PERMISSIONS or not is_multi_church():
		return True
	allowed = allowed_churches(user)
	if allowed is None:
		return True
	churches = {doc.get(CHURCH_FIELD)}
	if not doc.is_new():
		churches.add(frappe.db.get_value(doc.doctype, doc.name, CHURCH_FIELD))
	return not churches - set(allowed) - {None, SHARED}


def refuse_changing_another_churches_record(doc, method=None):
	"""Refuse a save, cancel or update of a record whose stored church the user cannot see.

	Frappe measures User Permissions on the document as the caller sent it, so a caller
	who names their own church passes that check on another church's record and moves it.
	Saves with ``ignore_permissions`` are the app's own.
	"""
	if doc.flags.ignore_permissions or doc.is_new() or not is_multi_church() or not is_scoped(doc.meta):
		return
	if allowed_churches() is None:
		return
	stored = frappe.db.get_value(doc.doctype, doc.name, CHURCH_FIELD)
	if has_church_access(frappe.session.user, stored):
		return

	frappe.throw(
		_("{0} {1} belongs to another church, so only that church can change it.").format(
			_(doc.doctype), doc.name
		),
		frappe.PermissionError,
	)


def ensure_church(doc, method=None):
	"""doc_events validate hook: settle which church a record belongs to, or refuse to save it.

	A shared record stores the empty string, which is what Frappe reads as
	"every church". The church that shared it is kept in `shared_by_church`, so
	unticking the box returns the record where it came from rather than to
	whoever happened to save it.
	"""
	if not is_multi_church() or not is_scoped(doc.meta):
		return

	refuse_changing_another_churches_record(doc)

	if is_shareable(doc):
		refuse_unsharing_by_another_church(doc)
		if cint(doc.get(SHARED_FIELD)):
			# Whoever it belonged to, else whoever shared it first, else whoever is sharing it now.
			doc.set(
				SHARED_BY_FIELD,
				doc.get(CHURCH_FIELD) or doc.get(SHARED_BY_FIELD) or default_church(),
			)
			doc.set(CHURCH_FIELD, SHARED)
			return

	if not doc.get(CHURCH_FIELD) and inherits_a_shared_church(doc):
		doc.set(CHURCH_FIELD, SHARED)
		if doc.meta.has_field(SHARED_BY_FIELD) and not doc.get(SHARED_BY_FIELD):
			doc.set(SHARED_BY_FIELD, default_church())
		return

	unshared = is_shareable(doc) and not doc.is_new() and is_being_unshared(doc)

	if not doc.get(CHURCH_FIELD):
		doc.set(CHURCH_FIELD, doc.get(SHARED_BY_FIELD) or default_church())
	if not doc.get(CHURCH_FIELD):
		frappe.throw(_("Church could not be determined for {0} {1}").format(_(doc.doctype), doc.name))

	if unshared:
		restamp_dependents(doc)


def extend_bootinfo(bootinfo):
	"""Tell the desk whether multi-church is on and whether the user can include branches."""
	from churchit.cit_foundations.church_access import include_branches_state

	multi_church = is_multi_church()
	allowed = allowed_churches()
	bootinfo.churchit = {
		"multi_church": multi_church,
		"church": default_church() if multi_church else None,
		# Every church reads the people directory, so Person and Family show whose they are.
		"shared_people": multi_church and not is_people_directory_private(),
		"include_branches": include_branches_state(frappe.session.user),
		# One church to deal with: the church field and its filter would only ever
		# name that one church. Always true with the switch off, which is the case
		# every `!single_church` field reads. The per-church rows of a settings page
		# show whenever the switch is on, so a branch can keep its own row.
		"single_church": not multi_church or (allowed is not None and len(allowed) == 1),
		# Which churches are the reader's own, so the form can tell a record shared
		# with them from one they shared. None means unrestricted.
		"churches": allowed,
		"expand_church_filters": church_filter_includes_branches(),
		# The user menu offers the member portal, which needs a Person.
		"has_person": bool(session_person()),
	}
