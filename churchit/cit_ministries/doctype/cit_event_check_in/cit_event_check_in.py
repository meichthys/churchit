# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

import secrets

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint, today

from churchit.church_scope import default_church, refuse_another_churches_parent
from churchit.cit_ministries.attendance import record, record_many, refuse_a_template, remove
from churchit.cit_ministries.check_in_limits import refuse_a_full_room
from churchit.cit_people import household
from churchit.cit_people.doctype.cit_pickup_restriction.cit_pickup_restriction import get_restrictions
from churchit.cit_people.list_actions import parse_names

CHECKED_IN = "Checked-In"
REGULAR = "Regular"
VOLUNTEER = "Volunteer"
# Set only by add_check_ins (the code), checkout.check_out and check_in.release (who took a person).
CHECKOUT_FIELDS = (
	"collected_at",
	"collected_by",
	"collected_by_name",
	"released_by",
	"override_reason",
	"overridden_by",
	"security_code",
)

# Letters and digits that are hard to confuse on a printed tag.
SECURITY_CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


class CitEventCheckIn(Document):
	def before_insert(self):
		# A form or REST insert passes the room limit here; add_check_ins checked it for its whole group.
		if self.event and not self.flags.ignore_permissions:
			frappe.db.get_value("Cit Event", self.event, "name", for_update=True)
			refuse_a_full_room(self.event, 0 if self.check_in_kind == VOLUNTEER else 1)

	def validate(self):
		refuse_another_churches_parent(
			self,
			"event",
			_("{0} belongs to another church, so only that church can check people in to it."),
		)
		if self.event and self.has_value_changed("event"):
			refuse_a_template(
				frappe.db.get_value(
					"Cit Event", self.event, ["name", "event_name", "auto_repeat"], as_dict=True
				)
			)
		# Prevent duplicate check-ins for the same event and person
		if frappe.db.exists(
			"Cit Event Check-In", {"event": self.event, "person": self.person, "name": ("!=", self.name)}
		):
			frappe.throw(_("This person has already been checked in to this event."))
		# Frappe does not enforce read_only on insert, so a form or REST insert could forge a code or release.
		if self.is_new():
			is_untrusted = not self.flags.ignore_permissions and any(
				self.get(field) for field in CHECKOUT_FIELDS
			)
		else:
			is_untrusted = not self.flags.checkout and any(
				self.has_value_changed(field) for field in CHECKOUT_FIELDS
			)
		if is_untrusted:
			frappe.throw(
				_("The security code and the checkout are set only at the Check-In Station."),
				frappe.PermissionError,
			)

	def before_save(self):
		event_label = frappe.db.get_value("Cit Event", self.event, "event_name") if self.event else ""
		person_label = frappe.db.get_value("Cit Person", self.person, "full_name") if self.person else ""
		parts = [event_label or "", person_label or ""]
		self.title = " - ".join(p for p in parts if p)

		# add_check_ins records its whole group in one save of the Event.
		if not self.flags.attendance_by_caller:
			record(self.person, self.event, CHECKED_IN)

	def after_insert(self):
		household.notify_check_in(self.person, self.name)

	def on_trash(self):
		# A checked-out check-in records who took the person. Only system code deletes it.
		if self.collected_at and not self.flags.ignore_permissions:
			frappe.throw(_("This person has been checked out, so their check-in cannot be undone."))
		if remove(self.person, self.event, CHECKED_IN):
			frappe.msgprint(_("The associated attendance record has been removed."), alert=True)


def is_shared_event(event_name):
	"""True when the event is shared with every church."""
	return bool(cint(frappe.db.get_value("Cit Event", event_name, "is_shared")))


def new_security_code():
	return "".join(secrets.choice(SECURITY_CODE_ALPHABET) for _ in range(4))


@frappe.whitelist(methods=["POST"])
def check_in_persons(event_name: str, persons: str | list[str], kind: str | None = None) -> list[str]:
	"""Check *persons* in to *event_name* as *kind* (Regular when not given). Changes data.

	Returns the check-ins in the order of *persons*.
	"""
	frappe.has_permission("Cit Event Check-In", "create", throw=True)
	# The inserts below ignore permissions, so the event and every person are checked here.
	frappe.has_permission("Cit Event", doc=event_name, throw=True)
	persons = frappe.parse_json(persons)
	# A shared event is a joint service: any church's people may come.
	if not is_shared_event(event_name):
		for person in persons:
			frappe.has_permission("Cit Person", doc=person, throw=True)

	return add_check_ins(event_name, persons, kind or REGULAR)


def add_check_ins(event: str, persons: list[str], kind: str = REGULAR) -> list[str]:
	"""Check *persons* in to *event* and return their check-ins in order. The caller checks permissions.

	A person already checked in keeps their check-in, and their attendance is Checked-In again.
	"""
	# The Event row, then the code lock, then check-in rows: the order of every writer, so none deadlock.
	frappe.db.get_value("Cit Event", event, "name", for_update=True)
	is_coded = frappe.db.get_single_value("Cit Check-In Settings", "security_codes", for_update=True)

	unique = list(dict.fromkeys(persons))
	# A locking read: a plain one answers from the request's older snapshot and misses another station's row.
	names = dict(
		frappe.db.get_values(
			"Cit Event Check-In",
			{"event": event, "person": ("in", unique)},
			["person", "name"],
			for_update=True,
		)
	)
	new = [person for person in unique if person not in names]
	refuse_a_full_room(event, 0 if kind == VOLUNTEER else len(new))
	# Adults alone get no code: it would become the household's, and whoever checked them in holds the pickup tag.
	needs_code = is_coded and kind != VOLUNTEER and set(new) - household.get_known_adults(new)
	code = get_security_code(new) if needs_code else None
	for person in new:
		check_in = frappe.get_doc(
			{
				"doctype": "Cit Event Check-In",
				"event": event,
				"person": person,
				"check_in_kind": kind,
				"security_code": code,
			}
		)
		check_in.flags.attendance_by_caller = True
		names[person] = check_in.insert(ignore_permissions=True).name

	record_many(event, dict.fromkeys(unique, CHECKED_IN))
	return [names[person] for person in persons]


def has_restricted_child(people: list[str]) -> bool:
	"""True when an active Pickup Restriction is on one of *people* who is not a known adult."""
	restricted = {row.child for row in get_restrictions(people)}
	return bool(restricted - household.get_known_adults(list(restricted)))


def get_security_code(persons: list[str]) -> str:
	"""The oldest code a check-in of *persons* or their households got today, else a code no check-in has today.

	A household with a restricted child never gets a code twice: the restricted person may hold the pickup tag of
	an earlier check-in, and it must not find the child.

	Verify Pickup finds a code at any church, so a code is unique on the site for the day. The Check-In
	Settings row lock holds to commit, so a second station waits and then sees this code. The reads after it
	lock too: a plain read answers from the request's older snapshot.
	"""
	frappe.db.get_single_value("Cit Check-In Settings", "security_codes", for_update=True)

	people = set(persons)
	for person in persons:
		if family := frappe.db.get_value("Cit Person", person, "family"):
			people.update(household.members(family))

	# church-scope: codes are unique across the whole site each day, and a household keeps one at any church
	held = frappe.db.get_values(
		"Cit Event Check-In",
		{"creation": (">=", today()), "security_code": ("is", "set")},
		["person", "security_code"],
		order_by="creation asc",
		for_update=True,
	)
	household_code = next((code for person, code in held if person in people), None)
	if household_code and not has_restricted_child(list(people)):
		return household_code

	used = {code for _person, code in held}
	code = new_security_code()
	while code in used:
		code = new_security_code()
	return code


@frappe.whitelist(methods=["POST"])
def print_name_tags(check_ins: str | list[str] | None = None, persons: str | list[str] | None = None) -> dict:
	"""Name tags for saved check-ins, or plain tags for people not checked in, for the printer. Sends messages.

	A Network Printer station prints them from the server; otherwise the browser prints the returned
	content. The tags carry pickup codes.
	"""
	docs = [frappe.get_doc("Cit Event Check-In", name) for name in parse_names(check_ins or [])]
	for doc in docs:
		doc.check_permission("read")
	for person in parse_names(persons or []):
		frappe.has_permission("Cit Person", doc=person, throw=True)
		docs.append(frappe.get_doc({"doctype": "Cit Event Check-In", "person": person}))
	if not docs:
		frappe.throw(_("Nothing to print."))
	# The operator prints at their own campus, so their church's printer is the one.
	settings = frappe.get_single("Cit Check-In Settings").for_church(default_church())
	return settings.print_name_tags(docs)
