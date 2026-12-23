# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The people provider that other IBTools apps on the site find through the `ibt_people_provider` hook.

Another app hands Churchit a person who asked the church to contact them, and asks about its own
members, without knowing Churchit's doctypes. Only server code calls these functions, so none is
whitelisted. Their names and signatures are a contract: a change that breaks it takes a new INTERFACE.
"""

import frappe
from frappe import N_, _
from frappe.utils import cint, convert_utc_to_system_timezone, get_datetime

from churchit.church_scope import allowed_churches, root_church
from churchit.cit_communications import push
from churchit.cit_communications.consent import latest_statuses
from churchit.cit_communications.doctype.cit_communication_consent.cit_communication_consent import (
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
from churchit.cit_people.derived import get_age
from churchit.cit_people.doctype.cit_connection_card.cit_connection_card import (
	CARD_WITHDRAWN,
	NEW,
	PROCESSED,
	tell_card_keepers,
)
from churchit.cit_people.privacy import empty_card

TITLE = "Churchit"
INTERFACE = 1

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
# The Communication Consent method of each way a contact says the person agreed.
CONSENT_METHODS = {"On the page": WEB_FORM, "Told a member": VERBAL}
# What the people who look after the cards read about a withdrawal. The first notice opens the card, and the
# second one the person.
TAKEN_BACK = N_("Somebody withdrew their request for contact, so their card is empty now.")
TAKEN_BACK_PERSON_STAYS = N_(
	"Somebody withdrew their request for contact. If your church knows them only from it, remove their personal data too."
)


def receive_contact(contact: dict) -> dict:
	"""Make the Connection Card of a person who asked the church to contact them, or find it by its reference.

	A card found that is still New queues its processing again, so the other app's Retry reaches a card whose
	job was lost or failed. Processing runs once, because it acts only on a New card.
	"""
	if not contact.get("reference"):
		frappe.throw(_("The contact has no reference."))
	card = get_card(contact["reference"])
	if not card:
		card = frappe.get_doc(get_card_values(contact)).insert(ignore_permissions=True)
	elif card.status == NEW:
		frappe.enqueue_doc(CARD, card.name, "process", enqueue_after_commit=True)
	return {"doctype": CARD, "name": card.name}


def get_card_values(contact: dict) -> dict:
	"""The Connection Card of *contact*. Its ticks say yes to Church News, so only church_news sets them.

	Someone counts as an adult unless is_adult is false. The card then shows the notice of a younger person.
	"""
	interests, other_kinds = get_reply_kinds(contact.get("wants") or [])
	wants_news = bool(contact.get("church_news"))
	return {
		"doctype": CARD,
		"reference": contact["reference"],
		"first_name": contact.get("first_name"),
		"last_name": contact.get("last_name"),
		"email": contact.get("email"),
		"phone": contact.get("phone"),
		"church": contact.get("church"),
		"under_adult_age": contact.get("is_adult") in (False, 0),
		"how_heard": (contact.get("how_heard") or "")[:140] or None,
		"interests": [{"interest": interest} for interest in interests],
		"message": get_message(contact, other_kinds),
		"email_consent": wants_news and bool(contact.get("email")),
		"sms_consent": wants_news and bool(contact.get("phone")),
		"consent_method": get_consent_method(contact.get("consent_method")),
		"consented_at": get_site_time(contact.get("consented_at")),
		"consent_wording": contact.get("consent_wording"),
	}


def get_reply_kinds(wants: list[str]) -> tuple[list[str], list[str]]:
	"""The names of the reply kinds in *wants*: those that are a Connection Card Interest, and the others."""
	unknown = [code for code in wants if code not in REPLY_KINDS]
	if unknown:
		frappe.throw(_("Churchit does not know the reply kind {0}.").format(", ".join(unknown)))
	names = [_(REPLY_KINDS[code]) for code in dict.fromkeys(wants)]
	interests = [name for name in names if frappe.db.exists("Cit Connection Card Interest", name)]
	return interests, [name for name in names if name not in interests]


def get_message(contact: dict, kinds: list[str]) -> str | None:
	"""The person's message, then the reply kinds that are no interest and the address the person gave."""
	lines = [
		contact.get("message"),
		kinds and _("Reply: {0}").format("; ".join(kinds)),
		contact.get("address") and _("Address: {0}").format(contact["address"]),
	]
	return "\n".join(filter(None, lines)) or None


def get_consent_method(method: str | None) -> str | None:
	"""The Communication Consent method of *method*; blank stays blank, which processing reads as Web Form."""
	if method and method not in CONSENT_METHODS:
		frappe.throw(_("Churchit does not know the consent method {0}.").format(method))
	return CONSENT_METHODS.get(method)


def get_site_time(value: str | None):
	"""*value*, an ISO date and time, as a Datetime field keeps it: site time, with no zone."""
	moment = get_datetime(value) if value else None
	if moment and moment.tzinfo:
		return convert_utc_to_system_timezone(moment).replace(tzinfo=None)
	return moment


def get_card(reference: str, for_update: bool = False) -> frappe._dict | None:
	"""The card of a contact. No reference finds none: the cards of the website's own form have none either."""
	if not reference:
		return None
	fields = ["name", "status", "person", "church"]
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

	A second call does nothing, and nor does one with a reference that no card has.
	"""
	card = get_card(reference, for_update=True)
	if not card or card.status == CARD_WITHDRAWN:
		return
	if card != get_card(reference):
		# The card's job ended while this call waited for the row. This transaction is older, so it does not see
		# the person and the follow-up that the job made. The other app calls again.
		raise frappe.DocumentLockedError
	notice, opens = TAKEN_BACK, (CARD, card.name)
	if card.person and frappe.db.exists("Cit Person", card.person):
		notice, opens = TAKEN_BACK_PERSON_STAYS, ("Cit Person", card.person)
		withdraw_consent(card)
	empty_card(card.name, _("Closed when the person withdrew their reply."))
	tell_card_keepers(card.church, notice, *opens)


def withdraw_consent(card: frappe._dict) -> None:
	"""Withdraw the yes to Church News that the card gave, on each of its channels. Other consents stay."""
	notes = _("The person withdrew the reply that made Connection Card {0}.").format(card.name)
	for channel in frappe.get_doc(CARD, card.name).get_consent_channels(card.person):
		if latest_statuses([card.person], channel, CHURCH_NEWS).get(card.person) != WITHDRAWN:
			record([card.person], channel, WITHDRAWN, CHURCH_NEWS, UNSUBSCRIBE_LINK, notes=notes)


def get_adult_age() -> int:
	"""The Adult Age in People Settings, for the question another app asks before it hands someone over."""
	return cint(frappe.db.get_single_value("Cit People Settings", "adult_age"))


def get_age_status(user: str) -> str | None:
	"""The user's age from the birth date on their Person: "adult", "minor", or None when it is not known."""
	person = frappe.db.get_value(
		"Cit Person", {"user": user}, ["birth_date", "is_deceased", "deceased_date"], as_dict=True
	)
	age = get_age(person.birth_date, person.is_deceased, person.deceased_date) if person else None
	if age is None:
		return None
	return ADULT if age >= get_adult_age() else MINOR


def get_member_church(user: str) -> str | None:
	"""The church of the user's Person, else the default one of the user's Church permissions, or None.

	frappe.defaults.get_user_default would read the permissions of the signed-in user instead.
	"""
	church = frappe.db.get_value("Cit Person", {"user": user}, "church")
	if church:
		return church

	permissions = frappe.permissions.get_user_permissions(user).get("Cit Church", [])
	return next((permission["doc"] for permission in permissions if permission["is_default"]), None)


def get_leader_churches(user: str) -> list[str] | None:
	"""The churches the user may see, as Churchit's church scoping reads them; None for every church."""
	return allowed_churches(user)


def get_churches() -> list[dict]:
	"""Every church, the main church first, as [{"name", "title"}]. Churchit has no inactive church."""
	return [
		{"name": church.name, "title": church.church_name}
		for church in frappe.get_all("Cit Church", fields=["name", "church_name"], order_by="lft asc")
	]


def send_push(user: str, title: str, body: str, url: str) -> bool:
	"""Queue a push notification to each browser of *user*; True when one was queued.

	A browser that the user subscribed is the user's yes: no Communication Purpose covers another app's notices.
	"""
	return push.send_push(user, title, body, url) > 0


def get_contact_line(church: str | None) -> str | None:
	"""The name, phone and email of *church* if it is published, else of the main church; None with neither."""
	if not (church and frappe.db.get_value("Cit Church", church, "publish")):
		church = root_church()
	if not church:
		return None
	doc = frappe.get_cached_doc("Cit Church", church)
	details = church_contact_details(doc)
	if not (details.phone or details.email):
		return None
	return " · ".join(filter(None, [doc.church_name, details.phone, details.email]))
