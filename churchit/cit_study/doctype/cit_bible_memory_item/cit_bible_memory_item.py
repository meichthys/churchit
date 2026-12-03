# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

import json
from urllib.parse import quote

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import escape_html, today

from churchit.church_scope import has_church_access, is_multi_church
from churchit.portal.realtime import notify
from churchit.scripture import (
	format_reference,
	get_default_translation,
	get_readable_translations,
	is_readable,
)

ASSIGNING_ROLES = {"Church Manager", "System Manager", "Administrator"}


class CitBibleMemoryItem(Document):
	def before_insert(self):
		if not self.user:
			self.user = frappe.session.user

	def validate(self):
		self.refuse_what_the_user_may_not_assign()
		self.bible_reference = format_reference(self.bible_reference)
		duplicate = frappe.db.exists(
			"Cit Bible Memory Item",
			{
				"user": self.user,
				"bible_reference": self.bible_reference,
				"translation": self.translation,
				"name": ("!=", self.name or ""),
			},
		)
		if duplicate:
			frappe.throw(_("This passage is already in your memory list."))

		# Remove Memorized status if progress falls below 100%
		if (self.progress or 0) < 100 and self.memorized:
			self.memorized = 0
			self.memorized_on = None

	def refuse_what_the_user_may_not_assign(self):
		"""Apply the `assign_memory` checks to a save through the desk or REST."""
		if self.flags.ignore_permissions:
			return
		before = self.get_doc_before_save()
		if self.group != (before.group if before else None):
			frappe.throw(_("Only a group assignment sets the group."), frappe.PermissionError)
		if self.has_value_changed("translation") and not is_readable(self.translation):
			frappe.throw(
				_("{0} has no Bible text on this site yet. Pick another translation.").format(
					self.translation
				),
				frappe.PermissionError,
			)
		# The stored owner counts: a caller can set `user` to themselves on another user's item.
		if self.user == (before.user if before else frappe.session.user):
			return
		if not set(frappe.get_roles()) & ASSIGNING_ROLES:
			frappe.throw(_("Not permitted."), frappe.PermissionError)
		refuse_users_of_another_church([self.user])

	def on_trash(self):
		frappe.db.delete("Cit Memory Session", {"bible_memory_item": self.name})

	@frappe.whitelist(methods=["POST"])
	def record_mistake(self, word_index: int) -> dict:
		"""Count a mistake on word *word_index* and lower the item's progress. Changes data.

		Only the item's own user may. Returns the new progress and word mistakes.
		"""
		self._require_self()
		mistakes = self.load_word_mistakes()
		key = str(int(word_index))
		mistakes[key] = mistakes.get(key, 0) + 1
		self.word_mistakes = json.dumps(mistakes)
		self.progress = max(0, (self.progress or 0) - 2)
		self.save(ignore_permissions=False)
		return {"progress": self.progress, "word_mistakes": mistakes}

	@frappe.whitelist(methods=["POST"])
	def complete_session(
		self, mode: str, mistakes: int = 0, correct_word_indices: str | list[int] | None = None
	) -> dict:
		"""Score a finished practice session in *mode* (type or blur), and log it. Changes data.

		Only the item's own user may. Returns the new progress, whether the passage is memorized, and the
		word mistakes.
		"""
		self._require_self()
		if mode not in ("type", "blur"):
			frappe.throw(_("Invalid mode for completion"))

		mistakes = int(mistakes or 0)
		correct_word_indices = self._parse_indices(correct_word_indices)

		if mode == "blur":
			current = self.progress or 0
			bonus = 0 if current >= 100 else 5
			self.progress = min(99, current + bonus) if current < 100 else 100
		else:
			wm = self.load_word_mistakes()
			for idx in correct_word_indices:
				k = str(int(idx))
				if k in wm:
					wm[k] = max(0, wm[k] - 1)
					if wm[k] == 0:
						del wm[k]
			self.word_mistakes = json.dumps(wm)

			bonus = 50 if mistakes == 0 else (10 if mistakes < 3 else 0)
			self.progress = min(100, (self.progress or 0) + bonus)

			if mistakes == 0:
				self.times_memorized = (self.times_memorized or 0) + 1
			if self.progress >= 100 and not self.memorized:
				self.memorized = 1
				self.memorized_on = today()

		self.save(ignore_permissions=False)

		session = frappe.get_doc(
			{
				"doctype": "Cit Memory Session",
				"bible_memory_item": self.name,
				"user": self.user,
				"mode": "Type" if mode == "type" else "Blur",
				"mistakes": mistakes if mode == "type" else 0,
				"progress_delta": bonus,
				"completed": 1,
			}
		)
		session.insert(ignore_permissions=False)

		return {
			"progress": self.progress,
			"memorized": int(self.memorized or 0),
			"memorized_on": str(self.memorized_on) if self.memorized_on else None,
			"times_memorized": self.times_memorized or 0,
			"word_mistakes": self.load_word_mistakes(),
			"bonus": bonus,
		}

	def _require_self(self):
		if self.user != frappe.session.user:
			frappe.throw(_("Not allowed"), frappe.PermissionError)

	def load_word_mistakes(self):
		if not self.word_mistakes:
			return {}
		if isinstance(self.word_mistakes, dict):
			return dict(self.word_mistakes)
		try:
			return json.loads(self.word_mistakes)
		except (ValueError, TypeError):
			return {}

	@staticmethod
	def _parse_indices(raw):
		if raw is None or raw == "":
			return []
		if isinstance(raw, str):
			try:
				raw = json.loads(raw)
			except (ValueError, TypeError):
				return []
		if not isinstance(raw, list):
			return []
		out = []
		for v in raw:
			try:
				out.append(int(v))
			except (TypeError, ValueError):
				continue
		return out


@frappe.whitelist(methods=["POST"])
def assign_memory(
	reference: str, translation: str, users: str | list[str] | None = None, group: str | None = None
) -> dict:
	"""Add a passage to the memory lists of *users* and of *group*'s members with a portal login. Changes data.

	Only managers may assign, and a user who already has the passage is skipped.
	The items made for the group's members keep the group.
	"""
	# Before the group is read: its members' names come back in the result.
	if not set(frappe.get_roles()) & ASSIGNING_ROLES:
		frappe.throw(_("Not permitted."), frappe.PermissionError)
	if not is_readable(translation):
		frappe.throw(
			_("{0} has no Bible text on this site yet. Pick another translation.").format(translation),
			frappe.PermissionError,
		)
	users = as_list(users)
	refuse_users_of_another_church(users)
	group_users, missing_users = get_group_users(group) if group else ([], [])
	users += group_users
	if not users:
		frappe.throw(_("Choose a user, or a group with members who have a portal login."))

	reference = format_reference(reference)
	created = skipped = 0
	for user in dict.fromkeys(users):
		if frappe.db.exists(
			"Cit Bible Memory Item", {"user": user, "bible_reference": reference, "translation": translation}
		):
			skipped += 1
			continue
		assigned_by = frappe.session.user if frappe.session.user != user else None
		item = frappe.get_doc(
			{
				"doctype": "Cit Bible Memory Item",
				"user": user,
				"bible_reference": reference,
				"translation": translation,
				"assigned_by": assigned_by,
				"group": group if user in group_users else None,
			}
		).insert(ignore_permissions=True)
		notify(user, "memory", item.name)
		created += 1
	return {"created": created, "skipped": skipped, "missing_users": missing_users}


def refuse_users_of_another_church(users):
	"""Refuse a user whose Person is in a church the caller cannot see, or who has no Person on a multi-church site."""
	# church-scope: each user's church is checked against the caller's below
	churches = dict(
		frappe.get_all("Cit Person", filters={"user": ["in", users]}, fields=["user", "church"], as_list=True)
	)
	for user in users:
		allowed = (
			has_church_access(frappe.session.user, churches[user])
			if user in churches
			else not is_multi_church()
		)
		if not allowed:
			frappe.throw(_("{0} belongs to another church.").format(user), frappe.PermissionError)


def get_group_users(group):
	"""The portal logins of a group's members, and a link to each member who has none."""
	frappe.has_permission("Cit Group", doc=group, throw=True)
	GroupMember = frappe.qb.DocType("Cit Group Member")
	# church-scope: the members of one group the caller may read
	Person = frappe.qb.DocType("Cit Person")
	members = (
		frappe.qb.from_(GroupMember)
		.join(Person)
		.on(Person.name == GroupMember.person)
		.select(Person.name, Person.full_name, Person.user)
		.where((GroupMember.parent == group) & (GroupMember.parenttype == "Cit Group"))
		.run(as_dict=True)
	)
	missing = [
		f'<a href="/desk/cit-person/{quote(member.name)}">{escape_html(member.full_name or member.name)}</a>'
		for member in members
		if not member.user
	]
	return [member.user for member in members if member.user], missing


@frappe.whitelist(methods=["GET"])
def get_translation_choices() -> dict:
	"""The translations the form may offer and the church's default among them. Reads only."""
	names = [translation["name"] for translation in get_readable_translations()]
	default = get_default_translation()
	return {"names": names, "default": default if default in names else None}


def clear_group(doc, method=None):
	"""Group on_trash: keep the members' items, so the link to the group does not block its deletion."""
	frappe.db.set_value("Cit Bible Memory Item", {"group": doc.name}, "group", None, update_modified=False)


def as_list(value):
	"""A JSON list, one value or nothing, as a list."""
	if isinstance(value, str):
		return frappe.parse_json(value) if value.startswith("[") else [value]
	return list(value or [])


def has_own_item_permission(doc, ptype=None, user=None) -> bool:
	"""has_permission hook: only a manager reaches another user's memory item, so a passage assigned to a member is theirs.

	An assigned item is owned by the manager who made it, so `if_owner` would shut the member out.
	"""
	user = user or frappe.session.user
	if set(frappe.get_roles(user)) & ASSIGNING_ROLES:
		return True
	return not doc.get("user") or doc.get("user") == user


def own_items_query_conditions(user=None, doctype=None) -> str:
	"""permission_query_conditions: anyone but a manager lists only their own memory items."""
	user = user or frappe.session.user
	if set(frappe.get_roles(user)) & ASSIGNING_ROLES:
		return ""
	return f"`tabCit Bible Memory Item`.`user` = {frappe.db.escape(user)}"


@frappe.whitelist(methods=["POST"])
def record_mistake(name: str, word_index: int) -> dict:
	"""Count a mistake on word *word_index* of memory item *name*, for its own user. Changes data."""
	# Locked: two quick wrong letters send two calls, and the later save would fail as stale.
	doc = frappe.get_doc("Cit Bible Memory Item", name, for_update=True)
	return doc.record_mistake(word_index)


@frappe.whitelist(methods=["POST"])
def complete_session(
	name: str, mode: str, mistakes: int = 0, correct_word_indices: str | list[int] | None = None
) -> dict:
	"""Score a finished practice session of memory item *name*, for its own user. Changes data."""
	doc = frappe.get_doc("Cit Bible Memory Item", name, for_update=True)
	return doc.complete_session(mode, mistakes, correct_word_indices)
