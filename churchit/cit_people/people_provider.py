# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The people provider that other IBTools apps on the site find through the `ibt_people_provider` hook.

Another app hands Churchit a person who asked the church to contact them, and asks about its own
members, without knowing Churchit's doctypes. Only server code calls these functions, so none is
whitelisted. Their names, arguments and answers are the contract in contracts/README.md of the IBTools
repository ibit: a change that an older app cannot follow gets a new function name beside the old one.
An empty login is nobody: Frappe would take the signed-in user for it, or the first person who has none.
"""

import re
from datetime import datetime

import frappe
from frappe import N_, _
from frappe.utils import (
	add_to_date,
	cint,
	convert_utc_to_system_timezone,
	get_datetime,
	now_datetime,
	strip_html_tags,
	validate_email_address,
	validate_phone_number,
)

from churchit.church_scope import allowed_churches, root_church
from churchit.cit_communications import push
from churchit.cit_communications.consent import get_consent_rows
from churchit.cit_communications.doctype.cit_communication_consent.cit_communication_consent import (
	CLOCK_SKEW_MINUTES,
	GIVEN,
	UNSUBSCRIBE_LINK,
	VERBAL,
	WEB_FORM,
	WITHDRAWN,
	record,
)
from churchit.cit_communications.doctype.cit_communication_purpose.cit_communication_purpose import (
	CHURCH_NEWS,
)
from churchit.cit_foundations.doctype.cit_church.cit_church import church_contact_details
from churchit.cit_people.derived import is_minor
from churchit.cit_people.doctype.cit_connection_card.cit_connection_card import (
	CARD_WITHDRAWN,
	NEW,
	PROCESSED,
	tell_card_keepers,
)
from churchit.cit_people.doctype.cit_person.cit_person import get_display_name
from churchit.cit_people.privacy import empty_card, forget_deleted_cards

CARD = "Cit Connection Card"
WAITING = "waiting"
DONE = "done"
GONE = "gone"
UNKNOWN = "unknown"
ADULT = "adult"
MINOR = "minor"
# What the person asked for, by the code a contact gives in "wants", as the reply showed it.
REPLY_KINDS = {
	"trusted": N_("I trusted Christ"),
	"question": N_("I have a question"),
	"pray": N_("Please pray for me"),
	"visit": N_("Please visit me"),
}
ON_THE_PAGE = "On the page"
# The Communication Consent method of each way a contact says the person agreed.
CONSENT_METHODS = {ON_THE_PAGE: WEB_FORM, "Told a member": VERBAL}
# The most characters of a Data field.
DATA_LENGTH = 140
REFERENCE = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", re.IGNORECASE)
REPLY_CODE = re.compile(r"[a-z_]{1,40}")
# The texts of a contact, which lose their HTML tags and the space around them.
CONTACT_TEXTS = (
	"source_app",
	"first_name",
	"last_name",
	"email",
	"phone",
	"address",
	"message",
	"how_heard",
	"language",
	"consent_wording",
)
# What the people who look after the cards read about a withdrawal. The first notice opens the card, and the
# second one the person.
TAKEN_BACK = N_("Somebody withdrew their request for contact, so their card is empty now.")
TAKEN_BACK_PERSON_STAYS = N_(
	"Somebody withdrew their request for contact. If your church knows them only because of this request, remove their personal data too."
)


def receive_contact(contact: dict) -> dict:
	"""Make the Connection Card of a person who asked the church to contact them, or find it by its reference.

	A card found that is still New queues its processing again, so the other app's Retry reaches a card whose
	job was lost or failed. Processing runs once, because it acts only on a New card. A field that the church
	made mandatory refuses no contact, because the other app cannot fill it in.
	"""
	contact = check_contact(contact)
	card = get_card(contact["reference"])
	if not card:
		card = frappe.get_doc(get_card_values(contact)).insert(ignore_permissions=True, ignore_mandatory=True)
	elif card.status == NEW:
		frappe.enqueue_doc(CARD, card.name, "process", enqueue_after_commit=True)
	return {"doctype": CARD, "name": card.name}


def check_contact(contact: dict, error: type[Exception] = frappe.ValidationError) -> dict:
	"""*contact* as the card takes it, or a refusal with *error*, which names the key and never holds its value.

	The rules are those of the card, so the card cannot fail later with a message of Frappe that holds one. An app
	on this site and one on another website meet the same rules. Without a church, the contact belongs to the main
	church.
	"""
	invalid = "contact"
	if isinstance(contact, dict):
		contact = clean_contact(contact)
		invalid = get_invalid_key(contact)
	if invalid:
		frappe.throw(_("The field {0} is not valid.").format(invalid), error)
	return {**contact, "church": contact["church"] or root_church()}


def clean_contact(contact: dict) -> dict:
	"""The keys of *contact* that Churchit knows, with None for a missing or empty value."""
	values = {key: contact.get(key) for key in CONTACT_RULES}
	for key in CONTACT_TEXTS:
		if isinstance(values[key], str):
			values[key] = strip_html_tags(values[key]).strip()
	return {key: None if value == "" else value for key, value in values.items()}


def get_invalid_key(contact: dict) -> str | None:
	"""The first key of a cleaned *contact* that breaks its rule."""
	for key, is_valid in CONTACT_RULES.items():
		if not is_valid(contact[key]):
			return key
	if len(get_display_name(contact["first_name"], contact["last_name"])) > DATA_LENGTH:
		return "last_name"  # the card's full name
	if contact["consent_method"] == ON_THE_PAGE and not contact["consent_wording"]:
		return "consent_wording"
	return None


def is_reference(value) -> bool:
	return isinstance(value, str) and bool(REFERENCE.fullmatch(value))


def is_text(value, most: int) -> bool:
	return isinstance(value, str) and len(value) <= most


def is_optional_text(value, most: int) -> bool:
	return value is None or is_text(value, most)


def is_email(value) -> bool:
	"""One plain address: Frappe's own check gives it back unchanged."""
	return is_text(value, DATA_LENGTH) and "," not in value and validate_email_address(value) == value


def is_optional_tick(value) -> bool:
	"""True or false, also as the 1 or 0 of a Check field."""
	return value is None or (type(value) in (bool, int) and value in (0, 1))


def is_past_moment(value) -> bool:
	"""An ISO date and time that a consent record takes, so not one in the future."""
	latest = add_to_date(now_datetime(), minutes=CLOCK_SKEW_MINUTES)
	try:
		return isinstance(value, str) and get_site_time(value) <= latest
	except (ValueError, OverflowError):
		return False


# The rule of each key of a contact, for its value in a cleaned contact.
CONTACT_RULES = {
	"reference": is_reference,
	"source_app": lambda value: is_text(value, 40),
	"first_name": lambda value: is_text(value, DATA_LENGTH),
	"last_name": lambda value: is_optional_text(value, DATA_LENGTH),
	"email": lambda value: value is None or is_email(value),
	# Never with throw=True, whose message holds the number.
	"phone": lambda value: value is None or (isinstance(value, str) and validate_phone_number(value)),
	"address": lambda value: is_optional_text(value, 500),
	"message": lambda value: is_optional_text(value, 2000),
	"wants": lambda value: (
		value is None
		or (
			isinstance(value, list)
			and all(isinstance(code, str) and REPLY_CODE.fullmatch(code) for code in value)
		)
	),
	"how_heard": lambda value: is_optional_text(value, DATA_LENGTH),
	"church": lambda value: (
		value is None or (is_text(value, DATA_LENGTH) and frappe.db.exists("Cit Church", value))
	),
	"language": lambda value: is_optional_text(value, 10),
	"church_news": is_optional_tick,
	"consent_method": lambda value: isinstance(value, str) and value in CONSENT_METHODS,
	"consent_wording": lambda value: is_optional_text(value, 2000),
	"consented_at": is_past_moment,
	"is_adult": is_optional_tick,
}


def get_card_values(contact: dict) -> dict:
	"""The Connection Card of a checked *contact*. Its ticks say yes to Church News, so only church_news sets them.

	Someone counts as an adult unless is_adult is false. The card then shows the notice of a younger person.
	"""
	interests, other_kinds = get_reply_kinds(contact["wants"] or [])
	wants_news = bool(contact["church_news"])
	return {
		"doctype": CARD,
		"reference": contact["reference"],
		"source_app": contact["source_app"],
		"first_name": contact["first_name"],
		"last_name": contact["last_name"],
		"email": contact["email"],
		"phone": contact["phone"],
		"answer_language": get_language(contact["language"]),
		"church": contact["church"],
		"under_adult_age": contact["is_adult"] in (False, 0),
		"how_heard": contact["how_heard"],
		"interests": [{"interest": interest} for interest in interests],
		"message": get_message(contact, other_kinds),
		"email_consent": wants_news and bool(contact["email"]),
		"sms_consent": wants_news and bool(contact["phone"]),
		"consent_method": CONSENT_METHODS[contact["consent_method"]],
		"consented_at": get_site_time(contact["consented_at"]),
		"consent_wording": contact["consent_wording"],
	}


def get_language(code: str | None) -> str | None:
	"""The language as people read it, "Español (es)", or the *code* alone when Frappe does not know it."""
	name = code and frappe.db.get_value("Language", code, "language_name")
	return f"{name} ({code})" if name else code


def get_reply_kinds(wants: list[str]) -> tuple[list[str], list[str]]:
	"""The names of the reply kinds in *wants*: those that are a Connection Card Interest, and the others.

	A code that Churchit does not know, as a newer app may send it, has no name and is never an interest.
	"""
	names = {code: _(REPLY_KINDS[code]) for code in wants if code in REPLY_KINDS}
	interests = [name for name in names.values() if frappe.db.exists("Cit Connection Card Interest", name)]
	others = [names.get(code, code) for code in dict.fromkeys(wants) if names.get(code) not in interests]
	return interests, others


def get_message(contact: dict, kinds: list[str]) -> str | None:
	"""The person's message, then the reply kinds that are no interest and the address the person gave."""
	lines = [
		contact["message"],
		kinds and _("Reply: {0}").format("; ".join(kinds)),
		contact["address"] and _("Address: {0}").format(contact["address"]),
	]
	return "\n".join(filter(None, lines)) or None


def get_site_time(value: str) -> datetime:
	"""*value*, an ISO date and time, as a Datetime field keeps it: site time, with no zone."""
	moment = datetime.fromisoformat(value)
	return convert_utc_to_system_timezone(moment).replace(tzinfo=None) if moment.tzinfo else moment


def get_card(reference: str, for_update: bool = False) -> frappe._dict | None:
	"""The card of a contact. No reference finds none: the cards of the website's own form have none either."""
	if not reference:
		return None
	fields = ["name", "status", "person", "church", "consented_at", "connected_site"]
	return frappe.db.get_value(CARD, {"reference": reference}, fields, as_dict=True, for_update=for_update)


def get_contact_status(reference: str) -> str:
	"""Where a contact is: "waiting" until its card is processed, "done" while the person it made is there, "gone"
	when the church removed it on purpose, and "unknown" when no card has the reference."""
	card = get_card(reference)
	if not card:
		return UNKNOWN
	if card.status == NEW:
		return WAITING
	is_done = card.status == PROCESSED and card.person and frappe.db.exists("Cit Person", card.person)
	return DONE if is_done else GONE


def withdraw_contact(reference: str) -> None:
	"""Take a contact back, in every status: withdraw the Church News that it gave, empty its card with all that
	was made from it, and tell the people who look after the cards.

	A second call does nothing, and nor does one with a reference that no card has or had.
	"""
	wait_for_other_withdrawals()
	card = get_card(reference, for_update=True)
	if is_reference(reference):
		withdraw_deleted_cards(reference, card and card.connected_site)
	if not card or card.status == CARD_WITHDRAWN:
		return
	if card != get_card(reference):
		# The card's job ended while this call waited for the row. This transaction is older, so it does not see
		# the person and the follow-up that the job made. The other app calls again.
		raise frappe.DocumentLockedError
	empty_card(card.name, _("Closed when the person withdrew their request for contact."))
	if not withdraw_from_person(card):
		tell_card_keepers(card.church, TAKEN_BACK, CARD, card.name)


def withdraw_deleted_cards(reference: str, connected_site: str | None) -> None:
	"""The same for a card that staff deleted by hand. Frappe keeps a copy of it, and the person whom the card added
	stays, with the Church News that it gave. The copy goes (`forget_deleted_cards`)."""
	wait_for_other_withdrawals()
	for card in forget_deleted_cards(reference, connected_site):
		withdraw_from_person(card)


def withdraw_from_person(card: frappe._dict) -> bool:
	"""Withdraw the Church News that the card gave its person, and ask the church where they are now to remove them
	if it knows them only because of the card. False when the card has no person."""
	person = card.person and frappe.db.get_value("Cit Person", card.person, ["name", "church"], as_dict=True)
	if not person:
		return False
	withdraw_consent(card)
	tell_card_keepers(person.church, TAKEN_BACK_PERSON_STAYS, "Cit Person", person.name)
	return True


def wait_for_other_withdrawals() -> None:
	"""One withdrawal at a time. Each deletes the notices about its card and so locks the place where another one
	leaves its own: two at once would end in a deadlock."""
	frappe.db.get_value("DocType", CARD, "name", for_update=True)


def withdraw_consent(card: frappe._dict) -> None:
	"""Withdraw the yes to Church News that the card gave, on each of its channels. Other consents stay, and so does
	a channel on which the person said yes again later.

	Its time finds it, because the church can change the person's address or number later.
	"""
	# The copy of a card that staff deleted holds the time as text.
	consented_at = get_datetime(card.consented_at)
	given = {"person": card.person, "purpose": CHURCH_NEWS, "status": GIVEN, "recorded_on": consented_at}
	# The newest consent counts, and the clock of the other app can have dated the yes ahead.
	recorded_on = max(now_datetime(), consented_at)
	notes = _("The person withdrew the request that made Connection Card {0}.").format(card.name)
	# church-scope: what one card recorded, whichever church holds it
	for channel in frappe.get_all("Cit Communication Consent", filters=given, pluck="channel"):
		newest = get_consent_rows([card.person], channel, CHURCH_NEWS)[-1]
		if newest.recorded_on == consented_at:
			record([card.person], channel, WITHDRAWN, CHURCH_NEWS, UNSUBSCRIBE_LINK, recorded_on, notes)


def get_adult_age() -> int:
	"""The Adult Age in People Settings, for the question another app asks before it hands someone over."""
	return cint(frappe.db.get_single_value("Cit People Settings", "adult_age"))


def get_age_status(user: str) -> str | None:
	"""What the church knows of the user's age: "adult", "minor", or None when it cannot tell (`is_minor`)."""
	person = user and frappe.db.get_value("Cit Person", {"user": user})
	return {True: MINOR, False: ADULT}.get(is_minor(person)) if person else None


def get_member_church(user: str) -> str | None:
	"""The church of the user's Person, else the default one of the user's Church permissions, or None.

	frappe.defaults.get_user_default would read the permissions of the signed-in user instead.
	"""
	if not user:
		return None

	church = frappe.db.get_value("Cit Person", {"user": user}, "church")
	if church:
		return church

	permissions = frappe.permissions.get_user_permissions(user).get("Cit Church", [])
	return next((permission["doc"] for permission in permissions if permission["is_default"]), None)


def get_leader_churches(user: str) -> list[str]:
	"""The churches whose Connection Cards the user may see. [] for a login whose roles do not read them, also
	when Frappe shared a card with it, as it does for an assignment."""
	if not user or not frappe.has_permission(CARD, "read", user=user, ignore_share_permissions=True):
		return []
	allowed = allowed_churches(user)
	return [church["name"] for church in get_churches() if allowed is None or church["name"] in allowed]


def get_churches() -> list[dict]:
	"""Every church, the main church first, as [{"name", "title", "is_public"}]. Churchit has no inactive church."""
	fields = ["name", "church_name", "publish"]
	return [
		{"name": church.name, "title": church.church_name, "is_public": bool(church.publish)}
		for church in frappe.get_all("Cit Church", fields=fields, order_by="lft asc")
	]


def send_push(user: str, title: str, body: str, url: str) -> bool:
	"""Queue a push notification to each browser of *user*; True when one was queued.

	A browser that the user subscribed is the user's yes: no Communication Purpose covers another app's notices.
	"""
	return push.send_push(user, title, body, url) > 0


def get_contact_line(church: str | None) -> str | None:
	"""The name, phone and email of *church*, else of the main church, for a public page. None for a church that
	is not public, and for one with no phone and no email."""
	church = church or root_church()
	if not (church and frappe.db.get_value("Cit Church", church, "publish")):
		return None
	doc = frappe.get_cached_doc("Cit Church", church)
	details = church_contact_details(doc)
	if not (details.phone or details.email):
		return None
	return " · ".join(filter(None, [doc.church_name, details.phone, details.email]))
