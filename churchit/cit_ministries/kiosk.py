# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The self check-in kiosk: a household finds itself by its phone number and checks itself in.

A kiosk is a User whose one role is Church Check-In Kiosk, with one Church permission and a fixed IP
(Restrict IP). The role has no DocPerms, so the reads here run past permissions and send only what a
kiosk may show: the church's open self check-in Events and the names, photos and grades of the
household of one whole phone number.
"""

import frappe
from frappe import _
from frappe.rate_limiter import rate_limit
from frappe.utils import getdate, today

from churchit.church_scope import (
	allowed_churches,
	church_filters,
	is_multi_church,
	is_people_directory_private,
	root_church,
)
from churchit.cit_ministries.check_in_limits import get_bound_problem, is_check_in_open
from churchit.cit_ministries.doctype.cit_event_check_in.cit_event_check_in import (
	add_check_ins,
	has_restricted_child,
)
from churchit.cit_ministries.page.check_in.check_in import group_by_family
from churchit.cit_people import household
from churchit.cit_people.directory import is_public
from churchit.contacts import phone_digits

KIOSK_ROLE = "Church Check-In Kiosk"
# A whole phone number, so a kiosk cannot walk the directory a few digits at a time.
MIN_PHONE_DIGITS = 7
# A whole national number, which also finds the same number stored with its country code.
NATIONAL_PHONE_DIGITS = 10
# Every kiosk behind one church IP shares this, so it allows a busy Sunday morning.
REQUESTS_PER_HOUR = 600


@frappe.whitelist(methods=["POST"])
@rate_limit(limit=REQUESTS_PER_HOUR, seconds=60 * 60)
def find_household(phone: str) -> dict:
	"""The open Events, and *phone*'s households with the Events each person may check in to. Reads only.

	Only a Church Check-In Kiosk login may ask.
	"""
	frappe.only_for(KIOSK_ROLE)
	return get_households(phone, get_church())


@frappe.whitelist(methods=["POST"])
@rate_limit(limit=REQUESTS_PER_HOUR, seconds=60 * 60)
def check_in(phone: str, choices: str | dict) -> dict:
	"""Check each person of *choices* ({person: event}) in, and print the new check-ins' tags. Sends messages.

	The households are found again from *phone*, so a kiosk checks in only whom it was offered, and where.
	Only new check-ins print, and never with a code an earlier check-in holds: a phone number is no credential.
	"""
	frappe.only_for(KIOSK_ROLE)
	church = get_church()
	choices = frappe.parse_json(choices)
	chosen = (
		{(person, str(event)) for person, event in choices.items()} if isinstance(choices, dict) else set()
	)
	offered = {
		(member["name"], event)
		for household in get_households(phone, church)["households"]
		for member in household["members"]
		for event in member["events"]
	}
	if not chosen or not chosen <= offered:
		frappe.throw(
			_("Check-in is not open for these people here. Ask at the welcome desk."), frappe.PermissionError
		)

	return print_new_check_ins(*add_household_check_ins(dict(chosen)), church)


@frappe.whitelist(methods=["POST"])
@rate_limit(limit=REQUESTS_PER_HOUR, seconds=60 * 60)
def check_in_code(payload: str) -> dict:
	"""Check in the people of a scanned pre check-in code, and print the new check-ins' tags. Sends messages.

	Only at an open self check-in Event of the kiosk's church.
	"""
	from churchit.cit_ministries.pre_check_in import read_payload, redeem  # it imports this module

	frappe.only_for(KIOSK_ROLE)
	church = get_church()
	event, persons = read_payload(payload)
	if event not in {row.name for row in get_open_events(church)}:
		frappe.throw(
			_("Check-in is not open for these people here. Ask at the welcome desk."), frappe.PermissionError
		)
	return print_new_check_ins(*redeem(event, persons), church)


def print_new_check_ins(names: list[str], new: list[str], church: str | None) -> dict:
	"""The kiosk's answer for check-ins *names*: the tags of the *new* ones, through *church*'s printer."""
	if not new:
		return {"count": len(names), "print": None}

	docs = [frappe.get_doc("Cit Event Check-In", name) for name in new]
	has_earlier_code = hide_earlier_codes(docs)
	# A network printer can take seconds, so the check-in locks must not wait for it.
	frappe.db.commit()  # nosemgrep: frappe-manual-commit
	settings = frappe.get_single("Cit Check-In Settings").for_church(church)
	return {
		"count": len(names),
		"print": settings.print_name_tags(docs),
		"has_earlier_code": has_earlier_code,
	}


def get_church() -> str | None:
	"""The kiosk's one church. With several or none, a request could name the church it reads."""
	if not is_multi_church():
		return root_church()
	churches = allowed_churches()
	if len(churches or ()) != 1:
		frappe.throw(
			_("This kiosk needs exactly one church. Ask an administrator to set it up."),
			frappe.PermissionError,
		)
	return churches[0]


def hide_earlier_codes(check_ins: list) -> bool:
	"""Clear, in memory only, each code of *check_ins* that an earlier check-in holds. True when one did.

	A household's new check-ins get its code, and the tags must not hand it to whoever typed the phone.
	"""
	codes = {doc.security_code for doc in check_ins if doc.security_code}
	if not codes:
		return False

	# church-scope: codes are unique across the site for the day; get_security_code locked these rows
	earlier = set(
		frappe.db.get_values(
			"Cit Event Check-In",
			{
				"security_code": ("in", list(codes)),
				"name": ("not in", [doc.name for doc in check_ins]),
				"creation": (">=", getdate(check_ins[0].creation)),
			},
			"security_code",
			for_update=True,
			pluck=True,
		)
	)
	for doc in check_ins:
		if doc.security_code in earlier:
			doc.security_code = None
	return bool(earlier)


def get_kiosk_code_warning(check_ins: list[str]) -> str | None:
	"""A warning for the station when a kiosk already gave out the pickup code of *check_ins* today, or None.

	Anyone who knows the household's phone number could have taken that pickup tag.
	"""
	# church-scope: codes are unique across the site for the day, and only whether a kiosk gave one is told
	codes = frappe.get_all(
		"Cit Event Check-In",
		filters={"name": ("in", check_ins), "security_code": ("is", "set")},
		pluck="security_code",
	)
	if not codes:
		return None
	owners = frappe.get_all(
		"Cit Event Check-In",
		filters={"security_code": ("in", codes), "creation": (">=", getdate())},
		pluck="owner",
	)
	if not frappe.db.exists("Has Role", {"parenttype": "User", "parent": ("in", owners), "role": KIOSK_ROLE}):
		return None
	return _(
		"A kiosk printed this family's pickup tag today. If they don't have it, undo every check-in with this"
		" code and check them in again."
	)


def add_household_check_ins(choices: dict[str, str]) -> tuple[list[str], list[str]]:
	"""Check in each person of *choices* to their event: (every check-in, the new ones)."""
	persons_by_event = {}
	for person, event in choices.items():
		persons_by_event.setdefault(event, []).append(person)
	events = sorted(persons_by_event)
	# Every Event row before the code lock add_check_ins takes, in one order, so two kiosks cannot deadlock.
	for event in events:
		frappe.db.get_value("Cit Event", event, "name", for_update=True)
	# The code lock before the check-in rows, the station's order (add_check_ins), so the two cannot deadlock.
	frappe.db.get_single_value("Cit Check-In Settings", "security_codes", for_update=True)

	# church-scope: the check-ins of the people and Events this kiosk was offered.
	# Locking, after the Event locks: a plain read answers from the request's older snapshot.
	present = frappe.db.get_values(
		"Cit Event Check-In",
		{"event": ("in", events), "person": ("in", list(choices))},
		"name",
		for_update=True,
		pluck=True,
	)
	names = [name for event in events for name in add_check_ins(event, persons_by_event[event])]
	return names, [name for name in names if name not in present]


def get_households(phone: str, church: str) -> dict:
	"""*phone*'s households, each member with the open Events of *church* they may check in to.

	Only a whole number matches a Person's or a Family's phone. The people pass the station's rule:
	any church's, unless the directory is private and no open Event is shared. A member who may
	check in to nothing is left out, and so is a household with a restricted child.
	"""
	events = get_open_events(church)
	result = {
		"events": [
			{"name": row.name, "event_name": row.event_name, "start_time": row.start_time} for row in events
		],
		"households": [],
	}
	digits = phone_digits(phone)
	if not events or len(digits) < MIN_PHONE_DIGITS:
		return result

	private = is_people_directory_private()
	scope = church_filters(church) if private and not any(row.is_shared for row in events) else {}
	# The restricted person may know the phone number, and siblings share a pickup code.
	groups = [
		group
		for group in group_by_family(find_by_phone(digits, scope), scope)
		if not has_restricted_child(get_whole_household(group))
	]
	own = get_own_people(groups, church) if private else None
	checked_in = get_checked_in(groups, events)

	for group in groups:
		members = []
		for member in group["members"]:
			offered = get_offered_events(member.name, events, own)
			# Someone checked in to every Event they may join shows marked; otherwise only the rest is offered.
			still_open = [event for event in offered if (member.name, event) not in checked_in]
			members.append(
				{
					"name": member.name,
					"full_name": member.full_name,
					"photo": member.photo if is_public(member.photo) else None,
					"grade": member.grade,
					"events": still_open or offered,
					"checked_in": bool(offered) and not still_open,
				}
			)
		members = [member for member in members if member["events"]]
		if members:
			result["households"].append(
				{"family_name": get_household_title(group, members), "members": members}
			)
	return result


def get_whole_household(group: dict) -> list[str]:
	"""The people of *group* and the rest of their household, whom the kiosk may not show."""
	people = [member.name for member in group["members"]]
	return people + (household.members(group["family"]) if group["family"] else [])


def get_household_title(group: dict, offered: list[dict]) -> str | None:
	"""How the kiosk heads *group*: its salutation when an Adult is among the *offered* members, else "Smith household"."""
	if not group["family"]:
		return None
	adults = household.members(group["family"], [household.ADULT])
	if any(member["name"] in adults for member in offered):
		return household.salutation(group["family"])
	last_name = group["members"][0].last_name
	return _("{0} household").format(last_name) if last_name else group["family_name"]


def get_checked_in(groups: list[dict], events: list[dict]) -> set[tuple[str, str]]:
	"""Each (person, event) of the people of *groups* already checked in to one of *events*."""
	names = [member.name for group in groups for member in group["members"]]
	if not names:
		return set()
	# church-scope: the check-ins of the people found, at the kiosk's own open Events
	check_ins = frappe.get_all(
		"Cit Event Check-In",
		filters={"event": ("in", [row.name for row in events]), "person": ("in", names)},
		fields=["person", "event"],
	)
	return {(row.person, row.event) for row in check_ins}


def get_own_people(groups: list[dict], church: str) -> set[str]:
	"""The people of *groups* who belong to *church*: with a private directory, only they join its unshared Events."""
	names = [member.name for group in groups for member in group["members"]]
	if not names:
		return set()
	# church-scope: the people the kiosk found, narrowed to its own church
	return set(
		frappe.get_all("Cit Person", filters={"name": ("in", names), **church_filters(church)}, pluck="name")
	)


def get_offered_events(person: str, events: list[dict], own: set[str] | None) -> list[str]:
	"""The *events* *person* may check in to: within its bounds, and shared or theirs when *own* is given."""
	return [
		row.name
		for row in events
		if (own is None or row.is_shared or person in own) and not get_bound_problem(row.name, person)
	]


def get_open_events(church: str) -> list[dict]:
	"""Today's Events of *church* whose type allows self check-in while their check-in is open."""
	types = frappe.get_all("Cit Event Type", filters={"allow_self_check_in": 1}, pluck="name")
	if not types:
		return []
	events = frappe.get_all(
		"Cit Event",
		filters=church_filters(church, start_date=today(), type=("in", types), auto_repeat=0),
		fields=["name", "event_name", "start_time", "is_shared"],
		order_by="start_time asc, event_name asc",
	)
	return [row for row in events if is_check_in_open(row.name)]


def find_by_phone(digits: str, scope: dict) -> list[str]:
	"""The people whose own or whose family's phone is exactly *digits*.

	A whole national number also finds the number stored with a country code before it, as "+1 202-555-0301"
	for 2025550301.
	"""
	match = ("like", f"%{digits}") if len(digits) >= NATIONAL_PHONE_DIGITS else digits
	# church-scope: one whole phone number; group_by_family applies *scope* to everyone found
	phones = frappe.get_all(
		"Cit Phone Number",
		filters={"digits": match, "parenttype": ("in", ["Cit Person", "Cit Family"])},
		fields=["parent", "parenttype"],
	)
	persons = [row.parent for row in phones if row.parenttype == "Cit Person"]
	families = [row.parent for row in phones if row.parenttype == "Cit Family"]
	if families:
		# church-scope: *scope* is the station's rule for this kiosk
		persons += frappe.get_all("Cit Person", filters={"family": ("in", families), **scope}, pluck="name")
	return persons
