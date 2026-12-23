# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

import frappe
from frappe import _
from frappe.model.naming import make_autoname
from frappe.utils.nestedset import NestedSet, NestedSetMultipleRootsError, get_ancestors_of

from churchit.church_scope import (
	document_church,
	is_multi_church,
	requested_church,
	root_church,
	session_church,
)
from churchit.cit_foundations import church_access
from churchit.cit_people.merge import refuse_all_but_a_merge
from churchit.contacts import format_phone_number
from churchit.utils import validate_https_url

ADDRESS_FIELDS = ["address_title", "address_line1", "address_line2", "city", "state", "pincode", "country"]


class CitChurch(NestedSet):
	nsm_parent_field = "parent_church"
	allow_root_deletion = False

	def onload(self):
		from churchit.ai.opt_outs import get_staff_ai_state  # opt_outs reads modules that import this one

		self.set_onload("ai_state", get_staff_ai_state(self.name))

	def autoname(self):
		"""CHR-01 and on. Another app can hold the number of a church that went, so it never comes back.

		With this series as the Auto Name of the DocType, Frappe would give the last number to the next church
		after a delete.
		"""
		self.name = make_autoname("CHR-.##", doc=self)

	def before_insert(self):
		# The tree view's Add Child names the parent after the doctype, not after nsm_parent_field.
		self.parent_church = self.parent_church or self.get("parent_cit_church")

	def validate(self):
		from churchit.scripture import format_reference  # scripture reads the church tree from here

		self.church_verse = format_reference(self.church_verse)
		self.phone = format_phone_number(self.phone)
		if self.live_stream_url and self.has_value_changed("live_stream_url"):
			self.live_stream_url = validate_https_url(self.live_stream_url, "Live Stream Link")
		if not is_multi_church():
			self.validate_single_church()
			return
		self.validate_single_root()
		self.validate_parent_is_group()

	def validate_single_church(self):
		"""Refuse a second church while the switch is off; existing records stay editable."""
		existing = frappe.db.get_value("Cit Church", {"name": ("!=", self.name)}, "name")
		if self.is_new() and existing:
			frappe.throw(
				_(
					"Only one Church record is allowed. "
					"Enable Multi-Church in Church Features to add branches."
				)
			)

	def validate_single_root(self):
		other_root = frappe.db.exists(
			"Cit Church", {"parent_church": ("is", "not set"), "name": ("!=", self.name)}
		)
		if not self.parent_church and other_root:
			frappe.throw(
				_(
					"{0} is already the main church. Choose it, or another church, as the Parent Church."
				).format(frappe.db.get_value("Cit Church", other_root, "church_name")),
				NestedSetMultipleRootsError,
			)

	def after_insert(self):
		super().after_insert()
		if self.parent_church:
			self.show_next_steps_for_a_branch()

	def show_next_steps_for_a_branch(self):
		"""Say what a new branch needs before its staff can work in it."""
		steps = [
			_("Add a Fund for it, or tick Shared with all churches on a Fund it may use."),
			_("Set its Address, and tick Publish to show it on the website."),
			_(
				"On the Person of each staff member of {0}, set Portal User to their login. If the form "
				"then says that the login works in another church, click Actions > Limit Login to {0}."
			).format(self.church_name),
		]
		frappe.msgprint(
			steps, title=_("Next Steps for {0}").format(self.church_name), as_list=True, indicator="green"
		)

	def before_rename(self, old, new, merge=False):
		"""A church's ID goes only by a merge into another church, because other apps hold it."""
		kept = frappe.get_doc("Cit Church", new) if merge else None
		refuse_all_but_a_merge(self, kept)
		self.refuse_merging_into_a_branch(kept)
		# Frappe would also refuse to merge a church without branches into one that has some, such as its parent.
		if self.is_group:
			super().before_rename(old, new, merge)

	def refuse_merging_into_a_branch(self, kept: NestedSet) -> None:
		"""Refuse to merge this church into a branch under it, which would become its own parent.

		That branch and those under it would leave the tree, and a login of another church could reach them.
		"""
		if self.name in get_ancestors_of("Cit Church", kept.name):
			frappe.throw(
				_(
					"{0} is a branch under {1}, so write down the details of {0} that you need, merge {0} into {1} "
					"instead, and then enter them on {1}."
				).format(frappe.bold(kept.church_name), frappe.bold(self.church_name)),
				title=_("Not Merged"),
			)

	def on_trash(self):
		"""Move everyone scoped to this church up to its parent as the tree forgets it.

		The parent is read first: ``NestedSet.on_trash`` refuses the root and a
		church that still has branches, and clears ``parent_church`` as it goes.
		"""
		parent = self.parent_church
		super().on_trash()
		church_access.move_church_permissions(self.name, parent)

	@property
	def printed_website(self):
		"""This church's website, else its nearest parent's, without the scheme or a trailing slash."""
		website = inherited_value(self.name, "website")
		return website.split("://", 1)[-1].rstrip("/") if website else None

	def validate_parent_is_group(self):
		"""The main church becomes a group with its first branch, since a first branch can have no other parent."""
		if not self.parent_church or frappe.db.get_value("Cit Church", self.parent_church, "is_group"):
			return
		if self.parent_church == root_church():
			frappe.db.set_value("Cit Church", self.parent_church, "is_group", 1)
			return
		frappe.throw(
			_("Check Is Group on {0} before adding branches under it.").format(
				frappe.db.get_value("Cit Church", self.parent_church, "church_name")
			)
		)


def get_church():
	"""The church a page is about: the ?church= selection, else the visitor's own, else the root."""
	name = selected_church_name()
	return frappe.get_cached_doc("Cit Church", name) if name else None


def selected_church_name():
	"""Resolve the church name for the current request; None before setup creates one.

	An unknown or unpublished ``?church=`` falls back to the main church rather
	than failing, since the navbar and footer resolve it on every page.
	"""
	if not is_multi_church():
		return root_church()
	return requested_church() or session_church() or root_church()


def get_church_address(church=None):
	"""Return the Church's linked Address as a dict of its postal fields, or None when none is linked."""
	church = church or get_church()
	if not church or not church.address:
		return None
	return frappe.db.get_value("Address", church.address, ADDRESS_FIELDS, as_dict=True)


def address_line(address):
	"""Join the street, city, state and postal code into one comma-separated line."""
	if not address:
		return None
	region = " ".join(filter(None, [address.state, address.pincode]))
	return ", ".join(filter(None, [address.address_line1, address.address_line2, address.city, region]))


def church_of(doc=None):
	"""The church a document belongs to, for printing it or writing to its people.

	The document's own church, a child row's through its parent, and for a
	doctype that carries none, or a record shared with every church, the church
	the reader is in.
	"""
	return (doc and document_church(doc)) or selected_church_name()


def church_name(doc=None):
	"""The name of the church a document belongs to, as a notification signs itself.

	Exposed to templates through the ``jinja`` hook: a greeting to a branch's
	member is signed by that branch, not by the main church.
	"""
	church = church_of(doc)
	return frappe.db.get_value("Cit Church", church, "church_name") if church else None


def get_letterhead_church(doc=None):
	"""Name and one-line contact details for a printed letterhead, or None before setup.

	Takes the church of the document being printed, so a branch's statement
	carries its own name; print rendering passes that document in.
	"""
	name = church_of(doc)
	church = frappe.get_cached_doc("Cit Church", name) if name else None
	if not church:
		return None
	details = church_contact_details(church)
	contact = [address_line(get_church_address(church)), details.phone, details.email]
	return frappe._dict(name=church.church_name, contact=" · ".join(filter(None, contact)))


def church_contact_details(church=None):
	"""A church's phone and email, falling back to the site-wide Contact Us Settings.

	Contact Us Settings holds one number for the whole site, so a branch that
	fills in its own is the one the website and its letterhead should show.
	"""
	church = church or get_church()
	phone = church and church.get("phone")
	email = church and church.get("email")
	if not (phone and email):
		# Every website page asks; the cached document saves a query for each field.
		settings = frappe.get_cached_doc("Contact Us Settings")
		phone = phone or settings.phone
		email = email or settings.email_id
	return frappe._dict(phone=phone, email=email)


def inherited_value(church, fieldname):
	"""The church's own value for `fieldname`, else the nearest ancestor's."""
	value = frappe.db.get_value("Cit Church", church, fieldname)
	if value:
		return value
	for ancestor in get_ancestors_of("Cit Church", church):
		value = frappe.db.get_value("Cit Church", ancestor, fieldname)
		if value:
			return value
	return None
