# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

import json

import frappe
from frappe import _
from frappe.desk.doctype.desktop_icon.desktop_icon import clear_every_users_desktop_icons
from frappe.desk.doctype.dock.dock import get_app_dock
from frappe.model.document import Document
from frappe.utils import cint
from frappe.website.utils import clear_website_cache

from churchit.church_scope import root_church
from churchit.cit_foundations import church_access
from churchit.cit_people.position_profiles import SYSTEM_MANAGER, sync_switched_profiles
from churchit.cit_setup import multi_church
from churchit.cit_setup.doctype.cit_features.user_dock import (
	add_shipped_entry,
	get_sidebars_of_modules,
	set_dock_flags,
	sync_every_user,
	sync_user_dock,
)
from churchit.cit_website.pages import sync_page_switches

# Check fieldname on Church Features -> the churchit modules it switches. Setup
# leaves out Church Setup, whose Settings page holds these switches.
MODULE_FIELDS = {
	"enable_people": ("Cit People",),
	"enable_foundations": ("Cit Foundations",),
	"enable_ministries": ("Cit Ministries",),
	"enable_prayers": ("Cit Prayers",),
	"enable_study": ("Cit Study",),
	"enable_communications": ("Cit Communications",),
	"enable_missions": ("Cit Missions",),
	"enable_operations": ("Cit Operations",),
	"enable_finances": ("Cit Finances",),
	"enable_payroll": ("Cit Payroll", "Cit Payroll US"),
	"enable_website": ("Cit Website",),
	"enable_setup": ("Cit Summary", "Cit Help"),
}
# Modules that no switch turns off -> the reason.
ALWAYS_ON_MODULES = {
	"Cit Setup": "Its Settings workspace holds Church Features, so turning it off would hide these switches.",
	"Cit Customizations": "It changes Frappe's own doctypes, which every module uses, and has no workspace.",
}


class CitFeatures(Document):
	def onload(self):
		self.set_onload("has_every_church", church_access.has_every_church(frappe.session.user))

	def validate(self):
		church_access.refuse_changing_shared_settings(self)
		if cint(self.enable_multi_church) and not root_church():
			frappe.throw(_("Create the Church record before enabling Multi-Church."))
		if self.multi_church_changed_to(False) and frappe.db.count("Cit Church") > 1:
			frappe.throw(_("Multi-Church cannot be turned off while branch churches exist."))
		self.refuse_payroll_switch_by_others()

	def on_update(self):
		self.apply()
		if self.multi_church_changed_to(True):
			self.start_multi_church()
		if self.is_switched("enable_payroll"):
			self.clear_cache()  # the positions read the new value from the cache
			sync_switched_profiles("enable_payroll")
			sync_every_user()

	def is_switched(self, fieldname):
		"""True when this save ticks or unticks the box *fieldname*."""
		before = self.get_doc_before_save()
		return bool(cint(self.get(fieldname))) != bool(cint(before and before.get(fieldname)))

	def multi_church_changed_to(self, enabled):
		return self.is_switched("enable_multi_church") and bool(cint(self.enable_multi_church)) == enabled

	def refuse_payroll_switch_by_others(self):
		"""Turning payroll on gives people access to pay, and only a System Manager gives roles."""
		if self.is_switched("enable_payroll") and SYSTEM_MANAGER not in frappe.get_roles():
			frappe.throw(_("Only a System Manager can turn payroll on or off."), frappe.PermissionError)

	def apply(self):
		"""Hide the desk surfaces of every disabled module, restore the enabled ones.

		Nothing is deleted and no permission changes: this only flips the
		visibility flags Frappe already honours.
		"""
		disabled = self.get_disabled_modules()
		managed = self.get_managed_records()

		managed["workspaces"] = self.sync_workspaces(disabled, managed.get("workspaces") or [])
		managed["dock"] = self.sync_dock(disabled, managed.get("dock") or [])
		multi_church.apply_field_visibility(cint(self.enable_multi_church))
		multi_church.apply_people_privacy(cint(self.private_people))

		self.db_set("managed_records", json.dumps(managed, indent=1), update_modified=False)
		# Not frappe.clear_cache(): that also drops the metadata of every doctype,
		# and the field setters above already clear the doctypes they change.
		clear_every_users_desktop_icons()
		clear_website_cache()

	def start_multi_church(self):
		"""Move to multi-church: stamp the root on every record, scope every user to it.

		Runs on each off-to-on transition, never on migrate, so a Church permission an
		administrator deleted afterwards stays deleted. The switch can go off again while
		only the root exists, so both steps must be safe to repeat.
		"""
		root = root_church()
		multi_church.backfill_root_church(root)
		church_access.grant_root_permission_to_users(root)

	def get_disabled_modules(self):
		"""Return the modules whose box is unchecked."""
		return {
			module
			for field, modules in MODULE_FIELDS.items()
			if not cint(self.get(field))
			for module in modules
		}

	def get_managed_records(self):
		"""Return the records this page hid on an earlier save.

		Only these are ever un-hidden again, so a workspace or dock entry
		someone hid by hand stays hidden when its module is on.
		"""
		if not self.managed_records:
			return {}
		try:
			return json.loads(self.managed_records)
		except ValueError:
			# Corrupt bookkeeping should not block the toggles; start over.
			return {}

	def sync_workspaces(self, disabled_modules, previously_hidden):
		"""Set is_hidden on the disabled modules' workspaces.

		Hidden public workspaces drop out of get_workspaces() for everyone
		except Workspace Managers, and with it out of every sidebar.
		"""
		should_hide = set()
		if disabled_modules:
			should_hide = set(
				frappe.get_all(
					"Workspace", filters={"module": ("in", sorted(disabled_modules))}, pluck="name"
				)
			)

		return self.set_flag("Workspace", "is_hidden", should_hide, previously_hidden)

	def sync_dock(self, disabled_modules, previously_hidden):
		"""Hide the dock entries of the disabled modules, for the site and in each user's own dock.

		A user's own arrangement is laid over the site's and wins, so every
		Churchit layer gets the flag. Each user's layer also keeps the entries that user cannot
		use hidden (`user_dock`). Returns the entries this page hid.
		"""
		should_hide = get_sidebars_of_modules(disabled_modules)
		previously_hidden = set(previously_hidden)
		reveal = previously_hidden - should_hide

		managed = (previously_hidden & should_hide) | self.sync_site_dock(should_hide, reveal)
		by_roles = {}
		for user in frappe.get_all(
			"Dock", filters={"app": "churchit", "standard": 0, "user": ("!=", "")}, pluck="user"
		):
			sync_user_dock(user, should_hide, reveal, by_roles)

		return sorted(managed)

	def sync_site_dock(self, should_hide, reveal):
		"""Lay the flags over the site's arrangement of the Churchit dock, made when something needs hiding.

		A saved arrangement is the whole rail, so it also gets each entry
		Churchit ships that it does not name yet. Returns the entries it hid.
		"""
		name = frappe.db.get_value("Dock", {"app": "churchit", "standard": 0, "user": ""})
		if not name and not should_hide:
			return set()

		dock = (
			frappe.get_doc("Dock", name) if name else frappe.get_doc({"doctype": "Dock", "app": "churchit"})
		)
		named = {row.link_to for row in dock.items if row.link_type == "Sidebar"}
		missing = [entry for entry in get_app_dock("churchit") if entry["link_to"] not in named]
		for entry in missing:
			add_shipped_entry(dock, entry["link_to"])

		return set_dock_flags(dock, should_hide, reveal, save=bool(missing) or dock.is_new())

	def set_flag(self, doctype, fieldname, should_hide, previously_hidden):
		"""Hide `should_hide`, reveal what we hid before and no longer need to.

		Returns the records this page is now responsible for. A record that was
		already hidden before we touched it never enters that set, so one hidden
		by hand is not revealed when its module is on.
		"""
		previously_hidden = set(previously_hidden)
		managed = previously_hidden & should_hide

		for name in should_hide:
			if not cint(frappe.db.get_value(doctype, name, fieldname)):
				frappe.db.set_value(doctype, name, fieldname, 1)
				managed.add(name)

		for name in previously_hidden - should_hide:
			if frappe.db.exists(doctype, name):
				frappe.db.set_value(doctype, name, fieldname, 0)

		return sorted(managed)


def apply_on_migrate():
	"""after_migrate hook: put the church's choices back.

	Workspaces ship as standard records, so migrate re-imports them whenever
	churchit changes their JSON, resetting the visibility flags this page set.
	It also puts dock entries churchit added since on the site's arrangement, and a
	switch for each website page churchit added since.
	"""
	if not frappe.db.exists("DocType", "Cit Features"):
		return

	store_missing_defaults()
	if not sync_page_switches():
		frappe.get_single("Cit Features").apply()


def store_missing_defaults():
	"""Store the default of every field that has no stored value yet.

	Frappe gives a Single its defaults only while it stores nothing at all. Once
	apply() stores managed_records, a checkbox nobody saved loads as 0, so the
	next migrate would hide its module. This also covers a module field added
	by a later release.
	"""
	stored = frappe.db.get_singles_dict("Cit Features")
	missing = {
		field.fieldname: field.default
		for field in frappe.get_meta("Cit Features").fields
		if field.default is not None and field.fieldname not in stored
	}
	if missing:
		frappe.db.set_single_value("Cit Features", missing)
