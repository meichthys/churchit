# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

from collections import Counter

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.permissions import is_system_user
from frappe.utils import cint, cstr, escape_html, get_link_to_form, today

from churchit.church_scope import has_church_access, is_multi_church, is_people_directory_private
from churchit.cit_communications import newsletter
from churchit.cit_foundations import church_access
from churchit.cit_ministries.attendance import COUNTED_TYPES
from churchit.cit_ministries.doctype.cit_ministry_team_assignment.cit_ministry_team_assignment import (
	can_send_email,
)
from churchit.cit_ministries.member_ministry_team import stop_links_after_merge
from churchit.cit_people import events, followup, household, matching, membership, summaries, weddings
from churchit.cit_people.date_rules import refuse_impossible_dates
from churchit.cit_people.derived import (
	BIRTH,
	DEATH,
	sync_derived,
)
from churchit.cit_people.doctype.cit_authorized_pickup.cit_authorized_pickup import set_pickups_church
from churchit.cit_people.doctype.cit_inactive_reason.cit_inactive_reason import DECEASED
from churchit.cit_people.doctype.cit_marital_status.cit_marital_status import MARRIED, WIDOWED, WITH_SPOUSE
from churchit.cit_people.doctype.cit_pickup_restriction.cit_pickup_restriction import get_restrictions
from churchit.cit_people.doctype.cit_position_type.cit_position_type import (
	refuse_second_holders,
	refuse_unqualified,
)
from churchit.cit_people.family_relations import INVERSE_ROLES, ROLE_OF_TYPE, get_display_type
from churchit.cit_people.imports.record import add_contacts
from churchit.cit_people.member_access import (
	is_member_only,
	refuse_member_edits_beyond_personal_details,
)
from churchit.cit_people.membership import INACTIVE, MEMBER
from churchit.cit_people.merge import (
	adopt_contact_rows,
	adopt_rows,
	drop_deleted_document,
	fill_blanks,
	refuse_all_but_a_merge,
	remove_repeated_roster_rows,
	take_import_id,
	typed_fields,
)
from churchit.cit_people.position_profiles import (
	refuse_giving_a_role_profile,
	refuse_linking_a_holder,
	sync_role_profiles,
	take_role_profiles,
)
from churchit.contacts import (
	DEFAULT_EMAIL_TYPE,
	DEFAULT_PHONE_TYPE,
	EMAIL_DOCTYPE,
	EMAIL_FIELD,
	PHONE_DOCTYPE,
	PHONE_FIELD,
	contact_key,
	format_phone_number,
	pick,
	primary_email,
	stop_sharing_from,
	validate_contact_tables,
)

# How a Person was first created; Desk is the field's default.
SOURCE_IMPORT = "Import"
SOURCE_CHECK_IN = "Check-In"
UNVERIFIED_GENDER = "Unverified"
# The giving (2) and care (3) summaries, which count one church's records.
CHURCH_ONLY_PERMLEVELS = (2, 3)


def life_event_key(row) -> tuple:
	"""A person is born once and dies once; any other life event matches on its type and date."""
	if row.event_type in (BIRTH, DEATH):
		return (row.event_type,)
	return (row.event_type, cstr(row.date))


# The tables besides contact details that a merge carries over, by what makes two rows the same.
MERGED_TABLES = {
	"life_events": life_event_key,
	"positions": lambda row: (row.position, cstr(row.start_date)),
	"letters": lambda row: (cstr(row.date), row.file, row.content),
	"skills": lambda row: row.skill,
	"relationships": lambda row: (row.relation_type, row.person),
}


def get_email_problem() -> str | None:
	"""Why this site cannot send an email yet, in words for the user's role, or None."""
	if can_send_email():
		return None
	if frappe.has_permission("Email Account", "create"):
		return _("Outgoing email is not configured. Set up a default {0} first.").format(
			"<a href='/desk/email-account'>" + _("Email Account") + "</a>"
		)
	# Frappe lets only a System Manager create an Email Account (a Church Manager cannot).
	return _("Ask a System Manager to set up outgoing email.")


def get_display_name(first_name, last_name=None, nickname=None, suffix=None) -> str:
	"""The name a person goes by: the nickname or first name, the last name and the suffix ("Bob Smith Jr.")."""
	return " ".join(filter(None, (nickname or first_name, last_name, suffix)))


class CitPerson(Document):
	def onload(self):
		# opt_outs reads churchit.cit_people.privacy, which imports this module.
		from churchit.ai.opt_outs import get_staff_ai_state

		self.set_onload("is_primary_contact", self.is_primary_contact)
		self.set_onload("has_unsubscribed", newsletter.has_unsubscribed(self))
		self.set_onload("ai_state", get_staff_ai_state(self.church))
		self.set_onload("login_church_note", self.login_church_note)
		self.set_onload("email_problem", get_email_problem())
		self.set_onload("bounced_email", self.bounced_email)
		self.set_onload("household_contacts", self.family and household.get_contact_details(self.family))
		self.set_onload(
			"household_relationships", self.family and household.get_relationships(self.family, self.name)
		)
		self.set_onload("relationships_recorded_by_others", self.relationships_recorded_by_others)

	def on_update(self):
		self.sync_church_permission()
		self.sync_family_church()
		self.sync_family_members()
		events.emit_changes(self)
		membership.record_changes(self)
		sync_role_profiles(self)

	def sync_family_members(self):
		"""Put this person on their family's roster, bringing a newly linked or moving spouse along.

		The rosters follow the person, so the right to edit this person is the one
		that counts, not a right to the Family. Leave the old family before the new
		one is saved, so the new one's labels see who its members are.
		"""
		before = self.get_doc_before_save()
		spouse = self.spouse_moving_along or self.spouse_without_family
		if before and before.family and before.family != self.family:
			self.remove_from_family(before.family, spouse)
		if self.family:
			family = frappe.get_doc("Cit Family", self.family)
			for person in filter(None, (self.name, spouse)):
				if not any(member.member == person for member in family.members):
					family.append("members", {"member": person})
			if self.flags.pop("leads_new_family", False):
				family.primary_contact = self.name
			family.save(ignore_permissions=True)

	def remove_from_family(self, family_name, spouse=None):
		"""Drop this person, and *spouse* when given, from *family_name*'s members, when that family still exists."""
		if not frappe.db.exists("Cit Family", family_name):
			return
		family = frappe.get_doc("Cit Family", family_name)
		for member in [member for member in family.members if member.member in (self.name, spouse)]:
			family.remove(member)
		if family.primary_contact in (self.name, spouse):
			family.primary_contact = None
		family.save(ignore_permissions=True)

	def get_permlevel_access(self, permission_type="write"):
		"""The user's permlevels, less giving and care when they cannot see this person's church.

		Permlevels follow roles, not churches, and every church reads the shared directory, so another
		church's finance or care role would otherwise read this church's figures.
		"""
		levels = super().get_permlevel_access(permission_type)
		if has_church_access(frappe.session.user, self.get("church")):
			return levels
		return [level for level in levels if level not in CHURCH_ONLY_PERMLEVELS]

	def save_version(self):
		"""Save the Version without fields above permlevel 0: the form timeline shows it to every reader."""
		before = self.get_doc_before_save()
		if not before:
			return super().save_version()
		private = [df.fieldname for df in self.meta.fields if df.permlevel]
		stored = {fieldname: before.get(fieldname) for fieldname in private}
		for fieldname in private:
			setattr(before, fieldname, self.get(fieldname))
		try:
			super().save_version()
		finally:
			for fieldname, value in stored.items():
				setattr(before, fieldname, value)

	@property
	def bounced_email(self) -> str | None:
		"""The primary email address when it bounced, which Church Emails skip."""
		return primary_email(self) if pick(self.get(EMAIL_FIELD), "is_bounced") else None

	@property
	def is_primary_contact(self):
		return (
			bool(self.family)
			and frappe.db.get_value("Cit Family", self.family, "primary_contact") == self.name
		)

	@property
	def relationships_recorded_by_others(self) -> list[dict]:
		"""Each person the reader may see who records a relationship with this person, and what they are to them.

		A relation type that churchit does not know has no reverse, so its relationship is None.
		"""
		rows = frappe.get_list(
			"Cit Person",
			filters=[["Cit Person Relationship", "person", "=", self.name]],
			fields=["name", "full_name", "gender", "`tabCit Person Relationship`.relation_type"],
			limit=0,
		)
		return [
			{
				"person": row.name,
				"full_name": row.full_name,
				"relationship": get_display_type(
					INVERSE_ROLES.get(ROLE_OF_TYPE.get(row.relation_type)), row.gender
				),
			}
			for row in rows
		]

	def sync_church_permission(self):
		"""Keep the linked user's Church permission pointed at this person's church.

		Only a change of user or church re-points it, so an administrator's
		edits to the permission survive unrelated saves. A staff login that a
		user links by hand keeps its churches, which an administrator sets: the
		link would otherwise change them silently. A change of church still
		moves them, and so do the app's own links (`ignore_permissions`).
		"""
		if not is_multi_church() or not self.user or not self.church:
			return
		before = self.get_doc_before_save()
		if before and before.user == self.user and before.church == self.church:
			return
		is_new_link = not before or before.user != self.user
		if is_new_link and not self.flags.ignore_permissions and is_system_user(self.user):
			return
		church_access.set_user_church(self.user, self.church)

	@property
	def login_church_note(self) -> dict | None:
		"""Where the linked login works, when this person's church is not one of its churches.

		A login made in the desk starts in the church of whoever made it, the main church for
		Administrator, and a staff login linked by hand keeps its churches. The form warns on
		the save that links it and offers `church_access.limit_login_to_church`.
		"""
		if not is_multi_church() or not self.user or not self.church:
			return None
		held = [permission.for_value for permission in church_access.user_church_permissions(self.user)]
		if not held or self.church in held:
			return None
		names = dict(
			frappe.get_all(
				"Cit Church",
				filters={"name": ("in", [*held, self.church])},
				fields=["name", "church_name"],
				as_list=True,
			)
		)
		return frappe._dict(
			works_in=", ".join(names.get(church, church) for church in held),
			church=names.get(self.church, self.church),
			can_limit=church_access.can_limit_logins(),
		)

	def sync_family_church(self):
		"""Move the family with its primary contact when they change church."""
		if not is_multi_church() or not self.is_primary_contact:
			return
		if frappe.db.get_value("Cit Family", self.family, "church") != self.church:
			frappe.db.set_value("Cit Family", self.family, "church", self.church)
			set_pickups_church(self.family, self.church)

	def before_insert(self):
		if frappe.flags.in_import:
			self.source = SOURCE_IMPORT

	def _validate_links(self):
		# Frappe checks links before any controller method runs, so the stored summary rows must be back first.
		summaries.keep_stored_values(self)
		super()._validate_links()

	def before_save(self):
		# We set this here since virtual fields do not work with
		#   View Settings -> Title Field as of 2025-08-26
		self.full_name = f"{self.first_name}" + ((" " + self.last_name) if self.last_name else "")
		self.display_name = get_display_name(self.first_name, self.last_name, self.nickname, self.suffix)
		self.sync_birthday()
		refuse_impossible_dates(self)
		sync_derived(self)
		self.update_membership_from_life_events()
		self.update_inactive_details()

	@property
	def birthday(self):
		"""The virtual Birthday field on the Personal Details page: the birth date."""
		return self.birth_date

	def sync_birthday(self):
		"""Record a Birthday typed on the Personal Details page on the first Birth life event, adding one if needed.

		`derived` keeps the birth date from that event. A blank Birthday changes nothing, since a Birth event
		whose year is unknown shows as blank; a typed one gives the event its full date.
		"""
		typed = self.get("birthday")
		if not typed or cstr(typed) == cstr(self.birth_date):
			return
		birth = next((row for row in self.life_events if row.event_type == BIRTH), None)
		if not birth:
			birth = self.append("life_events", {"event_type": BIRTH})
		birth.date = typed
		birth.year_unknown = 0

	def update_membership_from_life_events(self):
		"""Make a person with a new Membership event a Member, and one with a new Death event Inactive.

		Only an added row counts, so a former member keeps the type the office gives them.
		"""
		added = self.added_life_event_types
		if "Membership" in added:
			self.membership = MEMBER
		if "Death" in added:
			self.membership_status = INACTIVE
			self.inactive_reason = self.inactive_reason or DECEASED
			self.widow_spouse()

	def update_inactive_details(self):
		"""Date the change to Inactive, and clear the reason and the date once the person is not Inactive."""
		if self.membership_status != INACTIVE:
			self.inactive_reason = None
			self.inactive_since = None
		elif self.has_value_changed("membership_status"):
			self.inactive_since = today()

	def widow_spouse(self):
		"""Make the spouse of a person who has died Widowed, when they are still married to them."""
		if not self.spouse:
			return
		spouse = frappe.db.get_value("Cit Person", self.spouse, ["spouse", "marital_status"], as_dict=True)
		if spouse and spouse.spouse == self.name and spouse.marital_status == MARRIED:
			frappe.db.set_value("Cit Person", self.spouse, "marital_status", WIDOWED)

	@property
	def added_life_event_types(self):
		"""Life event types with more rows now than before this save."""
		before = self.get_doc_before_save()
		earlier = Counter(row.event_type for row in (before.life_events if before else []))
		now = Counter(row.event_type for row in self.life_events or [])
		return set(now - earlier)

	def on_trash(self):
		if self.spouse:
			self.unlink_spouse(self.spouse)
		# A bulk delete takes the Family out first, and then there is no member row left to remove.
		if self.family:
			self.remove_from_family(self.family)
		stop_sharing_from(self.doctype, self.name)
		remove_relationships_with(self.name)
		weddings.forget_spouse(self.name)
		# Milestones name the person in a Data field, so the next person given this number would show them.
		frappe.db.delete("Milestone", {"reference_type": self.doctype, "reference_name": self.name})
		take_role_profiles(self)

	def before_rename(self, old, new, merge=False):
		"""A person's ID changes only by a merge into another person, and the merge must lose no login or marriage."""
		kept = frappe.get_doc("Cit Person", new) if merge else None
		refuse_all_but_a_merge(self, kept)
		names = frappe.bold(self.full_name), frappe.bold(kept.full_name)
		if self.user and kept.user and self.user != kept.user:
			frappe.throw(
				_("{0} and {1} each have a Portal User. Remove one of them before you merge.").format(*names),
				title=_("Not Merged"),
			)
		if self.spouse == kept.name or kept.spouse == self.name:
			frappe.throw(
				_("{0} and {1} are married to each other, so they are two people.").format(*names),
				title=_("Not Merged"),
			)
		if self.spouse and kept.spouse and self.spouse != kept.spouse:
			frappe.throw(
				_("{0} and {1} have different spouses. Correct one of them before you merge.").format(*names),
				title=_("Not Merged"),
			)
		# The kept person takes the login, the positions and the Pickup Restrictions of both.
		if self.user and not kept.user:
			refuse_linking_a_holder(kept)
			refuse_giving_a_login_to_a_restricted_child(kept, self)
		if kept.user and not self.user:
			refuse_linking_a_holder(self)
			refuse_giving_a_login_to_a_restricted_child(self, kept)

	def after_rename(self, old, new, merge=False):
		"""Take over a merged person: blank fields, contact rows, life events, positions, letters, login and history.

		Frappe has pointed every link at this person already. The removed person is deleted next, and its
		on_trash finds its spouse and family pointing here, so it changes nothing.
		"""
		if not merge:
			return
		drop_deleted_document(self.doctype, old)
		removed = frappe.get_doc("Cit Person", old)
		# One login, one calendar link and one envelope number name one person, and the calendar link is unique.
		frappe.db.set_value(
			"Cit Person",
			old,
			{"user": None, "team_calendar_key": None, "envelope_number": None},
			update_modified=False,
		)
		adopt_contact_rows(self, removed)
		for fieldname, key in MERGED_TABLES.items():
			adopt_rows(self, removed, fieldname, key)
		remove_repeated_relationships(self.name)
		frappe.db.set_value(
			"Milestone",
			{"reference_type": "Cit Person", "reference_name": old},
			"reference_name",
			new,
			update_modified=False,
		)
		self.reload()
		self.take_details_from(removed)
		remove_repeated_roster_rows(self.name, self.family)
		self.save(ignore_permissions=True)
		if removed.team_calendar_key and not self.team_calendar_key:
			# Through the database, so no Version shows the key to every reader of the person.
			frappe.db.set_value("Cit Person", self.name, "team_calendar_key", removed.team_calendar_key)
		stop_links_after_merge(self.name)
		matching.resolve_merged(self.name)
		followup.close_repeated_cards(self.name)
		summaries.refresh([self.name])

	def take_details_from(self, removed):
		"""Fill this person's blank fields from *removed*. A spouse comes with the marital status that goes with them."""
		if not self.spouse and removed.spouse:
			self.spouse, self.marital_status = removed.spouse, removed.marital_status
		if self.gender == UNVERIFIED_GENDER:
			self.gender = removed.gender
		fill_blanks(self, removed, typed_fields(self))
		take_import_id(self, removed)

	def validate(self):
		refuse_member_edits_beyond_personal_details(self)
		self.refuse_clearing_another_ai_opt_out()
		self.refuse_linking_another_login()
		self.refuse_taking_off_ones_own_login()
		self.take_imported_email_and_phone()
		# Normalise the emails / phones / addresses tables before anything else
		# reads a primary value off them.
		validate_contact_tables(self)
		self.emergency_contact_phone = format_phone_number(self.emergency_contact_phone)

		self.refuse_another_churches_spouse()
		self.sync_anniversary_year()
		weddings.refuse_marrying_a_late_spouse(self)
		weddings.refuse_another_churches_partner(self)
		weddings.start_wedding(self)
		weddings.record_typed_anniversary(self)
		self.sync_spouse()
		self.share_family_with_spouse()
		self.refuse_another_churches_family()
		self.refuse_a_taken_envelope_number()
		refuse_second_holders(self)
		refuse_unqualified(self)
		refuse_giving_a_role_profile(self)
		self.validate_relationships()

	def sync_anniversary_year(self):
		"""Untick No Year when there is no anniversary, or when a member types one on the portal, as a typed
		Birthday has a known year."""
		if not self.anniversary or (frappe.flags.in_web_form and self.has_value_changed("anniversary")):
			self.anniversary_year_unknown = 0

	def refuse_clearing_another_ai_opt_out(self):
		"""Only the person, a parent of a child (household.can_edit) or a System Manager clears the person's
		Keep Out of Churchit's AI Features; anyone who may change the person can tick it."""
		before = self.get_doc_before_save()
		if self.exclude_from_ai or not (before and before.exclude_from_ai):
			return
		user = frappe.session.user
		if "System Manager" in frappe.get_roles(user) or household.can_edit(user, self.name):
			return
		frappe.throw(
			_("Only the person, a parent of a child, or a System Manager can clear {0}.").format(
				_(self.meta.get_label("exclude_from_ai"))
			),
			frappe.PermissionError,
		)

	def take_imported_email_and_phone(self):
		"""Make an email or phone from a Data Import's Email or Phone column the primary row of its table.

		Data Import matches those headers to the stored copies, which `sync_derived` rewrites from the tables.
		"""
		if not frappe.flags.in_import:
			return

		for copy_field, table_field, child_doctype, value_field, type_field, kind in (
			("primary_email", EMAIL_FIELD, EMAIL_DOCTYPE, "email_address", "email_type", DEFAULT_EMAIL_TYPE),
			("primary_phone", PHONE_FIELD, PHONE_DOCTYPE, "phone_number", "phone_type", DEFAULT_PHONE_TYPE),
		):
			value = cstr(self.get(copy_field)).strip()
			if not value or not self.has_value_changed(copy_field):
				continue

			add_contacts(self, table_field, child_doctype, value_field, type_field, [(value, kind)])
			key = contact_key(child_doctype, value)
			for row in self.get(table_field):
				row.is_primary = int(contact_key(child_doctype, cstr(row.get(value_field))) == key)

	def refuse_another_churches_spouse(self):
		"""Only a user who can see a new spouse's church links them: the spouse record changes and may join this family.

		Runs before `sync_spouse`, which writes to the spouse. The app's own links save with ignore_permissions.
		"""
		if self.flags.ignore_permissions or not self.has_new_spouse:
			return
		if not has_church_access(
			frappe.session.user, frappe.db.get_value("Cit Person", self.spouse, "church")
		):
			frappe.throw(
				_("{0} belongs to another church, so only that church can link them as a spouse.").format(
					frappe.bold(self.spouse)
				),
				frappe.PermissionError,
			)

	def refuse_another_churches_family(self):
		"""Only a user who can see a family's church puts someone in it, as for its primary contact.

		A household Adult may collect its children at Verify Pickup. The app's own links save with
		ignore_permissions and are not refused.
		"""
		if self.flags.ignore_permissions or not self.family or not self.has_value_changed("family"):
			return
		if not has_church_access(
			frappe.session.user, frappe.db.get_value("Cit Family", self.family, "church")
		):
			frappe.throw(
				_("{0} belongs to another church, so only that church can add people to it.").format(
					frappe.bold(self.family)
				),
				frappe.PermissionError,
			)

	def validate_relationships(self):
		"""Refuse a new relationship with this person, with someone in their household, whose roster records it,
		or, in a private directory, with a person of a church the user cannot see.
		"""
		before = self.get_doc_before_save()
		self.refuse_repeated_relationships(before.relationships if before else [])
		known = {row.person for row in before.relationships} if before else set()
		for row in self.relationships:
			if not row.person or row.person in known:
				continue
			if row.person == self.name:
				frappe.throw(
					_("Row {0}: a person cannot have a relationship with themselves.").format(row.idx)
				)
			other = frappe.db.get_value(
				"Cit Person", row.person, ["full_name", "family", "church"], as_dict=True
			)
			if self.family and other.family == self.family:
				frappe.throw(
					_(
						"{0} is in the same household. Record the relationship in the Family's Members table."
					).format(frappe.bold(other.full_name))
				)
			if (
				is_people_directory_private()
				and not self.flags.ignore_permissions
				and not has_church_access(frappe.session.user, other.church)
			):
				frappe.throw(
					_("{0} belongs to another church, so you cannot record a relationship with them.").format(
						frappe.bold(other.full_name)
					),
					frappe.PermissionError,
				)

	def refuse_repeated_relationships(self, stored: list) -> None:
		"""Refuse a second row with the same relationship and person, unless the stored record already had it."""
		pairs = [(row.relation_type, row.person) for row in self.relationships]
		was = [(row.relation_type, row.person) for row in stored]
		seen = set()
		for row, pair in zip(self.relationships, pairs, strict=True):
			if row.person and pair in seen and pairs.count(pair) > was.count(pair):
				frappe.throw(_("Row {0}: this relationship is already in the table.").format(row.idx))
			seen.add(pair)

	def refuse_a_taken_envelope_number(self):
		"""Staff find a giver by envelope number, so each number belongs to one person in a church."""
		if not self.envelope_number:
			return
		holder = frappe.db.exists(
			"Cit Person",
			{"church": self.church, "envelope_number": self.envelope_number, "name": ("!=", self.name)},
		)
		if holder:
			frappe.throw(
				_("Envelope number {0} already belongs to {1}.").format(
					frappe.bold(self.envelope_number), get_link_to_form("Cit Person", holder)
				)
			)

	def refuse_linking_another_login(self):
		"""A login linked by hand must belong to no other person, and hold only churches the user can see.

		Linking points a portal login's church at this person's, so another church's login would move here
		and its owner would read this person. The app's own links (a sign-in, a merge, a login Invite to
		Portal has just made) save with ignore_permissions and are not refused.
		"""
		if self.flags.ignore_permissions or not self.user or not self.has_value_changed("user"):
			return
		if frappe.db.exists("Cit Person", {"user": self.user, "name": ("!=", self.name)}):
			frappe.throw(
				_("{0} is already the Portal User of another person.").format(frappe.bold(self.user)),
				title=_("Not Linked"),
			)
		held = [permission.for_value for permission in church_access.user_church_permissions(self.user)]
		if not all(has_church_access(frappe.session.user, church) for church in held):
			frappe.throw(
				_(
					"{0} belongs to a church you cannot see, so only that church can link it to a person."
				).format(frappe.bold(self.user)),
				frappe.PermissionError,
			)

	def refuse_taking_off_ones_own_login(self):
		"""The login says whose Discipline Case a leader never sees, so they can't take it off their own person."""
		before = self.get_doc_before_save()
		is_own_save = self.flags.ignore_permissions and not frappe.flags.in_web_form
		if is_own_save or not before or before.user != frappe.session.user or self.user == before.user:
			return
		if "System Manager" not in frappe.get_roles():
			frappe.throw(
				_("Only a System Manager can take your own login off a person."), frappe.PermissionError
			)

	def sync_spouse(self):
		"""Mirror a marriage onto the spouse, and end it on both people when this person is no longer married.

		A widowed person still has the spouse and the anniversary, and the late spouse is left as they are.
		"""
		before = self.get_doc_before_save()
		previous = before.spouse if before else None
		if self.spouse and self.marital_status in WITH_SPOUSE:
			if previous and previous != self.spouse:
				self.unlink_spouse(previous)
			if self.marital_status == MARRIED:
				self.link_spouse()
			return
		if previous:
			self.unlink_spouse(previous, self.marital_status)
		self.spouse = None

	@property
	def has_new_spouse(self):
		before = self.get_doc_before_save()
		return bool(self.spouse) and (not before or before.spouse != self.spouse)

	@property
	def spouse_without_family(self):
		"""A newly linked spouse with no family yet, who joins this person's."""
		if self.has_new_spouse and not frappe.db.get_value("Cit Person", self.spouse, "family"):
			return self.spouse

	@property
	def spouse_moving_along(self):
		"""The spouse who shared this person's old family, and so moves with them to the new one."""
		before = self.get_doc_before_save()
		has_moved = self.family and before and before.family and before.family != self.family
		if (
			has_moved
			and self.spouse
			and frappe.db.get_value("Cit Person", self.spouse, "family") == before.family
		):
			return self.spouse

	@property
	def household_name(self):
		return f"{self.last_name} - {self.first_name}" if self.last_name else self.first_name

	def share_family_with_spouse(self):
		"""Give a newly linked couple one family: this person's, the spouse's, or a new one this person heads."""
		if self.family or not self.has_new_spouse:
			return
		self.family = frappe.db.get_value("Cit Person", self.spouse, "family")
		if self.family:
			return
		family = frappe.get_doc({"doctype": "Cit Family", "family_name": self.household_name})
		family.insert(ignore_permissions=True)
		self.family = family.name
		self.flags.leads_new_family = True
		if not frappe.flags.in_import:
			family_link = get_link_to_form("Cit Family", family.name, family.family_name)
			frappe.msgprint(_("New family created: {0}").format(family_link))

	def link_spouse(self):
		"""Point the spouse back at this person as Married, sharing the wedding.

		A spouse who already points here keeps their own marital status, so a widow stays Widowed.
		"""
		spouse = frappe.get_doc("Cit Person", self.spouse)
		values = {}
		if spouse.spouse != self.name:
			if spouse.spouse:
				spouse.unlink_spouse(spouse.spouse)
			values.update(spouse=self.name, marital_status=MARRIED)
			if not frappe.flags.in_import:
				frappe.msgprint(
					_("{0} is now recorded as the spouse of {1}.").format(
						escape_html(self.full_name), escape_html(spouse.full_name)
					)
				)
		values.update(weddings.share_with_spouse(self, spouse))
		if values:
			frappe.db.set_value("Cit Person", spouse.name, values)

	def unlink_spouse(self, spouse_name, marital_status=None):
		"""Clear the spouse and anniversary on the other person, if they still point here, and give them *marital_status*."""
		spouse = frappe.db.get_value("Cit Person", spouse_name, ["name", "spouse", "full_name"], as_dict=True)
		if not spouse or spouse.spouse != self.name:
			return
		frappe.db.set_value(
			"Cit Person",
			spouse.name,
			{
				"spouse": None,
				"marital_status": marital_status,
				"anniversary": None,
				"anniversary_year_unknown": 0,
				"marriage_years": 0,
				"next_anniversary": None,
			},
		)
		if not frappe.flags.in_import:
			frappe.msgprint(
				_("{0} is no longer recorded as the spouse of {1}.").format(
					escape_html(spouse.full_name), escape_html(self.full_name)
				)
			)

	@frappe.whitelist(methods=["POST"])
	def new_family_from_person(self) -> None:
		"""Put this person in a new Family named after their household, or in that Family if it exists. Changes data."""
		# The saved record, not the copy the browser sent, which the save below checks.
		frappe.get_doc(self.doctype, self.name).check_permission("write")
		# Check if a family with this person's name already exists in the person's own church
		filters = {"family_name": self.household_name}
		if is_multi_church():
			filters["church"] = frappe.db.get_value(self.doctype, self.name, "church")
		existing_family = frappe.db.exists("Cit Family", filters)

		if existing_family:
			# Set this person's family to the existing one
			self.family = existing_family
			self.save()
			family_link = get_link_to_form("Cit Family", existing_family, self.household_name)
			frappe.msgprint(
				_("The {0} family already exists. This person has been added to that family.").format(
					family_link
				)
			)

			return  # Don't create a new family

		doc = frappe.new_doc("Cit Family")
		doc.family_name = self.household_name
		doc.save()
		self.set("family", doc.name)
		self.flags.leads_new_family = True
		self.save()
		self.reload()
		family_link = get_link_to_form("Cit Family", doc.name, doc.family_name)
		frappe.msgprint(_("New family created: {0}").format(family_link))

	@frappe.whitelist(methods=["POST"])
	def resubscribe_to_church_emails(self) -> None:
		"""Undo this person's unsubscribe from Church Emails, when they ask the office. Changes data.

		Otherwise only the person's own portal login can do it.
		"""
		person = frappe.get_doc(self.doctype, self.name)  # the saved record, not the copy the browser sent
		person.check_permission("write")
		newsletter.resubscribe(person)

	@frappe.whitelist(methods=["POST"])
	def invite_to_portal(self) -> None:
		"""Give this person a portal login with a welcome email, or link the login their email has. Sends messages."""
		self.reload()  # the saved record, not the copy the browser sent
		self.check_permission("write")
		# An Adult writes their Children too, and the refusal below would tell them about a restriction.
		if is_member_only("Cit Person", frappe.session.user, "write"):
			frappe.throw(_("Not permitted"), frappe.PermissionError)
		if get_restrictions([self.name]):
			frappe.throw(
				_(
					"You can't invite a child with an active Pickup Restriction to the portal, because the restricted person might read the invitation."
				)
			)
		if problem := get_email_problem():
			frappe.throw(problem, title=_("Email Not Configured"))

		# The invitation goes to the address marked primary in the Emails table.
		email = primary_email(self)
		if not email:
			frappe.throw(
				_("Add an email address on the Details tab before inviting this person to the portal."),
				title=_("No Email Address"),
			)
		refuse_linking_a_holder(self)

		# Check if user already exists with this email
		user = frappe.db.exists("User", {"email": email})

		if not user:
			# Create a new portal user
			new_user = frappe.new_doc("User")
			new_user.email = email
			new_user.first_name = self.first_name
			new_user.last_name = self.last_name
			new_user.send_welcome_email = 1
			new_user.enabled = 1
			new_user.append("role_profiles", {"role_profile": "Church User"})
			new_user.save(ignore_permissions=True)

			# Update Person to mark as portal user
			self.user = new_user.name
			self.save(ignore_permissions=True)

			frappe.msgprint(
				_("{0} can now sign in to the portal. An invitation email was sent to {1}.").format(
					get_link_to_form("User", new_user.name, escape_html(self.full_name)), escape_html(email)
				),
				title=_("Invitation Sent"),
				indicator="green",
			)
		else:
			# Linking an existing login is the user's own edit, checked as on the Portal User field.
			self.user = user
			self.save()
			frappe.msgprint(
				_("{0} already had a portal login. It is now linked to this person.").format(
					get_link_to_form("User", user)
				)
			)


def refuse_giving_a_login_to_a_restricted_child(child: Document, holder: Document) -> None:
	"""Refuse a merge of *child*, who has an active Pickup Restriction, with *holder* of a login."""
	if get_restrictions([child.name]):
		frappe.throw(
			_(
				"{0} has an active Pickup Restriction, and the restricted person might use the login of {1}. Clear Portal User on {1} before you merge."
			).format(frappe.bold(child.full_name), frappe.bold(holder.full_name)),
			title=_("Not Merged"),
		)


def remove_repeated_relationships(person: str) -> None:
	"""After a merge into *person*, drop the relationships that now name *person* on their own record.

	Frappe points every row that named the removed person at *person*, so another person can also hold one
	relationship twice. The first row stays.
	"""
	rows = frappe.get_all(
		"Cit Person Relationship",
		filters={"parenttype": "Cit Person", "person": person},
		fields=["name", "parent", "relation_type"],
		order_by="parent, idx",
	)
	seen = set()
	for row in rows:
		key = (row.parent, row.relation_type)
		if row.parent == person or key in seen:
			frappe.db.delete("Cit Person Relationship", row.name)
		seen.add(key)


def remove_relationships_with(person: str) -> None:
	"""Delete the relationships other people recorded with *person*."""
	frappe.db.delete("Cit Person Relationship", {"parenttype": "Cit Person", "person": person})


def get_timeline_data(doctype: str, name: str) -> dict:
	"""The Person form's heatmap: {timestamp: events attended that day} for the last year.

	Attendance rather than Event Check-In: every check-in adds an attendance row, and staff who
	cannot open check-ins still read events. `get_list` keeps it to the events the reader may see.
	"""
	if not frappe.has_permission("Cit Event", "read"):
		return {}
	church_events = frappe.get_list(
		"Cit Event",
		filters=[
			["Cit Event Attendance", "person", "=", name],
			["Cit Event Attendance", "attendance_type", "in", COUNTED_TYPES],
			["start_date", "between", [frappe.utils.add_years(today(), -1), today()]],
			["auto_repeat", "=", 0],
		],
		fields=["name", "start_date"],
		distinct=True,
		order_by="start_date asc",
	)
	return dict(Counter(frappe.utils.get_timestamp(event.start_date) for event in church_events))


def get_user_dashboard_data(data):
	data["transactions"].append({"label": "Church", "items": ["Cit Person"]})
	data["non_standard_fieldnames"] = data.get("non_standard_fieldnames", {})
	data["non_standard_fieldnames"]["Cit Person"] = "user"
	return data


def get_list_context(context):
	# Only show documents related to the active user
	context.filters = {"user": frappe.session.user}
	# Sort the portal list view by status descending
	context.order_by = "modified desc"
	return context
