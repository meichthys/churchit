# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Apps on other websites, such as Evangelizeit, that members connect to this church site.

The app's server registers its site (`register_site`) and gets a site key that only that answer gives
out; it signs every later call with the key (`get_signed_site`). A member signs in on Frappe's own Allow
screen, and the app calls `connect` once with the member's token. An approver
(`cit_ai_settings.can_loosen`) approves the site, in the desk or by signing in with `ibt.church`. Then the
app sends the replies of people who asked for contact as Connection Cards, and can withdraw them. The
OAuth rules near the end keep the power of an `ibt.` token inside `connect`.
"""

import hashlib
import hmac
import json
import re
import secrets
import time
from datetime import datetime

import frappe
from frappe import N_, _
from frappe.core.doctype.role.role import get_info_based_on_role
from frappe.integrations.utils import get_oauth_settings
from frappe.rate_limiter import rate_limit
from frappe.utils import (
	add_to_date,
	escape_html,
	get_link_to_form,
	now_datetime,
	strip_html_tags,
	today,
	validate_email_address,
	validate_phone_number,
)
from frappe.utils.password import get_decrypted_password

from churchit.ai.switch import tell_system_managers
from churchit.church_scope import root_church
from churchit.cit_people import people_provider
from churchit.cit_people.doctype.cit_connected_site.cit_connected_site import (
	APPROVED,
	MEMBER,
	REFUSED,
	REGISTERED,
	STOPPED,
	STOPPED_BY_APP,
	WAITING,
)
from churchit.cit_people.membership import INACTIVE
from churchit.cit_setup.doctype.cit_ai_settings.cit_ai_settings import can_loosen

SITE = "Cit Connected Site"
CARD = "Cit Connection Card"
# The apps that may register, by the name they send, and the name that people see. Evangelizeit was once
# spelled EvangelizeIT, and a site that is not updated yet still sends that.
APPS = {"Evangelizeit": "Evangelizeit", "EvangelizeIT": "Evangelizeit"}
INTERFACE = 1
# The church roles whose holders may connect their account to an app: not the check-in kiosk.
CONNECT_ROLES = (
	"Church User",
	"Church Staff",
	"Church People Editor",
	"Church Pastoral Care",
	"Church Finance",
	"Church Check-In",
	"Church Follow-up",
	"Church Discipline",
	"Church Prayer Team",
	"Church Manager",
	"System Manager",
)
MEMBER_SCOPE, CHURCH_SCOPE = "ibt.member", "ibt.church"
SCOPE_PREFIX = "ibt."
# The Allow screen shows _(scope.title()); en.csv gives the English sentences.
SCOPE_TITLES = (N_("Ibt.Member"), N_("Ibt.Church"))
CONNECT_PATH = "/api/method/ibt_people.connect"
OAUTH_METHODS = "frappe.integrations.oauth2."
MAX_BODY = 64 * 1024
MAX_WAITING_PER_USER = 3
MOST_RECORDS = 100
NAME_LENGTH = 140
# The most characters that another app takes of a title or a contact line that this site sends.
TITLE_LENGTH, CONTACT_LINE_LENGTH = 80, 140
# The seconds that the app's clock may differ from this site's, and the seconds Redis keeps a nonce.
CLOCK_SKEW = 300
NONCE_SECONDS = 600
DAY_SECONDS = 24 * 60 * 60
TIME = re.compile(r"[0-9]{1,12}")
NONCE = re.compile(r"[A-Za-z0-9_-]{16,64}")
SIGNATURE = re.compile(r"v1=[0-9a-f]{64}")
MEMBER_KEY = re.compile(r"[A-Za-z0-9_-]{22,64}")
REFERENCE = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", re.IGNORECASE)
# Where Frappe sends a member with the sign-in code: https to a host name whose last label starts with a
# letter, so never an IP address or localhost, with no user, port, query or fragment.
REDIRECT = re.compile(
	r"(?P<origin>https://(?P<host>(?:[A-Za-z0-9-]+\.)+[A-Za-z][A-Za-z0-9-]*))(?P<path>/[A-Za-z0-9._~/-]*)?"
)
# A development or test site also takes http, a port and a local host, such as another site of the bench.
TEST_REDIRECT = re.compile(
	r"(?P<origin>https?://(?P<host>[A-Za-z0-9.-]+)(?::[0-9]{1,5})?)(?P<path>/[A-Za-z0-9._~/-]*)?"
)
# The free texts of a contact, which lose their HTML tags as the card takes them.
CONTACT_TEXTS = ("first_name", "last_name", "address", "message", "how_heard", "consent_wording")
# The keys of a contact that lose the space around them; an empty one counts as no value.
EMPTY_AS_NONE = ("email", "phone", "consented_at")


class CallRefused:
	"""The errors of the calls of an app on another website, each with its fixed text.

	The app reads the class name from exc_type and shows its own text. Frappe takes no Error Log snapshot
	of an error with skip_error_log, also in developer_mode, where a snapshot keeps the call's locals.
	"""

	skip_error_log = True
	text = ""


class ConnectedSitesOff(CallRefused, frappe.PermissionError):
	text = N_("This church site does not take connections from apps now.")


class NotAConnectToken(CallRefused, frappe.PermissionError):
	text = N_("This sign-in cannot connect an app.")


class SiteWaiting(CallRefused, frappe.PermissionError):
	text = N_("A Church Manager has not approved this app yet.")


class SiteStopped(CallRefused, frappe.PermissionError):
	text = N_("The church stopped this app.")


class SiteRefused(CallRefused, frappe.PermissionError):
	text = N_("The church did not approve this app.")


class NotInChurch(CallRefused, frappe.PermissionError):
	text = N_("This account cannot connect an app.")


class UnknownSite(CallRefused, frappe.AuthenticationError):
	text = N_("This church site does not know this connected app.")


class SignatureRefused(CallRefused, frappe.AuthenticationError):
	text = N_("The signature of the call is not valid.")


class UnknownApp(CallRefused, frappe.ValidationError):
	text = N_("This church site does not know this app.")


class InvalidRedirect(CallRefused, frappe.ValidationError):
	text = N_("The return address of the app is not valid.")


class InvalidCall(CallRefused, frappe.ValidationError):
	text = N_("The call is not valid.")


class ContactRefused(CallRefused, frappe.ValidationError):
	text = N_("The church site did not take this reply.")


class ChurchNotInConnection(CallRefused, frappe.ValidationError):
	text = N_("This app cannot send replies to this church.")


class AppNotAllowed(CallRefused, frappe.ValidationError):
	text = N_("Only a connected site can use this scope.")


class CardOfAnotherSite(CallRefused, frappe.ValidationError):
	http_status_code = 409
	text = N_("Another app sent this reply.")


class TooManyWaiting(CallRefused, frappe.RateLimitExceededError):
	text = N_("Too many apps wait for approval. Please try again later.")


class DailyCapReached(CallRefused, frappe.RateLimitExceededError):
	text = N_("This app has reached its limit of replies for today.")


def refuse(error: type[CallRefused], text: str | None = None) -> None:
	"""Raise *error* with its fixed text, or *text*, which never holds a value that the app sent."""
	frappe.throw(text or _(error.text), error)


def is_connected_sites_on() -> bool:
	"""People Settings > Take Connections from Apps on Other Sites."""
	return bool(frappe.db.get_single_value("Cit People Settings", "allow_connected_sites"))


def has_member_permission(doc, ptype=None, user=None) -> bool:
	"""has_permission hook for Connected Site Member: each row names a login of any church, so only an
	approver reaches the rows."""
	return can_loosen(user)


def member_query_conditions(user=None, doctype=None) -> str:
	"""permission_query_conditions for Connected Site Member: only an approver lists the rows."""
	return "" if can_loosen(user) else "1 = 0"


@frappe.whitelist(allow_guest=True, methods=["GET"])
@rate_limit(limit=60, seconds=60 * 60)
def get_site_info() -> dict:
	"""Whether this church site takes connections from apps, and its title. Reads only.

	Returns {"interface", "title", "accepts"}. An app asks it before it registers.
	"""
	return {"interface": INTERFACE, "title": get_title(), "accepts": is_connected_sites_on()}


@frappe.whitelist(allow_guest=True, methods=["POST"])
@rate_limit(limit=10, seconds=60 * 60)
def register_site(app: str, redirect_uri: str) -> dict:
	"""Register the site of an app on another website, which an approver then approves. Changes data.

	Makes a public OAuth Client with the ibt. scopes and a Connected Site that waits for its first sign-in.
	Returns {"site", "key", "title", "interface"}: this answer is the only one that gives out the key.
	"""
	if not is_connected_sites_on():
		refuse(ConnectedSitesOff)
	if app not in APPS:
		refuse(UnknownApp)

	app = APPS[app]
	redirect = get_redirect(redirect_uri)
	host = redirect["host"].lower()
	client = frappe.get_doc(
		{
			"doctype": "OAuth Client",
			"app_name": _("{0} at {1}").format(app, host),
			"scopes": f"{MEMBER_SCOPE} {CHURCH_SCOPE}",
			"redirect_uris": redirect_uri,
			"default_redirect_uri": redirect_uri,
			"grant_type": "Authorization Code",
			"response_type": "Code",
			"skip_authorization": 0,
			"token_endpoint_auth_method": "None",
			"client_uri": redirect["origin"],
			"allowed_roles": [{"role": role} for role in CONNECT_ROLES if frappe.db.exists("Role", role)],
		}
	)
	client.flags.connected_site_client = True
	client.insert(ignore_permissions=True)

	key = secrets.token_urlsafe(32)
	site = frappe.get_doc(
		{
			"doctype": SITE,
			"oauth_client": client.name,
			"app_title": app,
			"site_host": host,
			"status": REGISTERED,
			"site_key": key,
		}
	).insert(ignore_permissions=True)
	return {"site": site.name, "key": key, "title": get_title(), "interface": INTERFACE}


def get_redirect(redirect_uri: str) -> re.Match:
	"""The parts of the address that Frappe sends the member back to with the code, else InvalidRedirect."""
	if frappe.conf.developer_mode or frappe.conf.allow_tests:
		redirect = TEST_REDIRECT.fullmatch(redirect_uri)
	else:
		redirect = REDIRECT.fullmatch(redirect_uri)
		if redirect and redirect["host"].lower().endswith(".localhost"):
			redirect = None

	if not redirect or len(redirect["host"]) > 100 or len(redirect["path"] or "") > 200:
		refuse(InvalidRedirect)
	return redirect


def get_title() -> str:
	"""This church site as the app names it: the main church's name, else the site's app name."""
	church = root_church()
	title = (church and frappe.db.get_value("Cit Church", church, "church_name")) or (
		frappe.db.get_single_value("Website Settings", "app_name") or ""
	)
	return clean_text(title, TITLE_LENGTH)


def clean_text(text: str | None, most: int) -> str | None:
	"""*text* as another app takes it: with no < or >, and at most *most* characters; None stays None."""
	return text and re.sub("[<>]", "", text)[:most]


@frappe.whitelist(methods=["POST"])
@rate_limit(limit=10, seconds=60 * 60, user_based=True)
def connect() -> dict:
	"""Link the member of this sign-in to the app that signed the call. Changes data.

	The app calls it once, with the bearer token of Frappe's Allow screen. That token, and every other Active
	token of the app and member, is revoked and committed first. An approver's ibt.church approves the app;
	another member's sign-in asks the approvers. Returns the answer of get_connection with "member",
	which holds the member's facts once the app is approved.
	"""
	token = get_connect_token()
	revoke_tokens(token.client, token.user)
	site, body = get_signed_site()
	if site.name != token.client:
		refuse(SignatureRefused)
	if not is_connected_sites_on():
		refuse(ConnectedSitesOff)

	site = frappe.get_doc(SITE, site.name, for_update=True)
	if site.status in (REFUSED, STOPPED):
		refuse_status(site.status)
	if not can_connect(token.user):
		refuse(NotInChurch)

	member_key = get_member_key(body)
	set_status(site, token.user, token.scopes.split())
	link_member(site.name, token.user, member_key)
	member = get_facts(site, token.user) if site.status == APPROVED else None
	return {**get_connection_answer(site), "member": member}


def get_connect_token() -> frappe._dict:
	"""The Active OAuth Bearer Token that signed in this call, when its app is a connected site, else
	NotAConnectToken. A session cookie next to a dead token does not count."""
	name = get_bearer_token()
	token = name and frappe.db.get_value(
		"OAuth Bearer Token", name, ["client", "user", "scopes", "status"], as_dict=True
	)
	if not (
		token
		and token.status == "Active"
		and token.user == frappe.session.user
		and frappe.db.exists(SITE, token.client)
	):
		refuse(NotAConnectToken)
	return token


def get_bearer_token() -> str | None:
	"""The token of the Authorization header, read as frappe.auth.validate_auth reads it: split on one
	space, with the scheme word in any case."""
	parts = frappe.get_request_header("Authorization", "").split(" ")
	if len(parts) == 2 and parts[0].lower() == "bearer" and parts[1]:
		return parts[1]
	return None


def revoke_tokens(client: str, user: str) -> None:
	"""Revoke every Active token of the app and member, for good: the app keeps no token of a member."""
	frappe.db.set_value(
		"OAuth Bearer Token", {"client": client, "user": user, "status": "Active"}, "status", "Revoked"
	)
	frappe.db.commit()  # nosemgrep: frappe-manual-commit (the tokens stay revoked when a later check fails)


def can_connect(user: str) -> bool:
	"""True for an enabled login of a church role whose Person is neither Inactive nor deceased."""
	if user in ("Administrator", "Guest") or not frappe.db.get_value("User", user, "enabled"):
		return False
	if not set(CONNECT_ROLES) & set(frappe.get_roles(user)):
		return False
	return not (
		frappe.db.exists("Cit Person", {"user": user, "membership_status": INACTIVE})
		or frappe.db.exists("Cit Person", {"user": user, "is_deceased": 1})
	)


def set_status(site, user: str, scopes: list[str]) -> None:
	"""Approve the site when an approver allowed ibt.church; else let a new or app-stopped site wait.

	A sign-in approves nothing when Frappe may have skipped the Allow screen, which asks the approver.
	The first sign-in names who asked and gives the site every church, which an approver can narrow. A new
	status tells the approvers, so a second member of a waiting site asks nobody again.
	"""
	before = site.status
	if CHURCH_SCOPE in scopes and can_loosen(user) and is_allow_screen_shown(site.oauth_client):
		if site.status != APPROVED:
			site.update({"status": APPROVED, "approved_by": user, "approved_on": now_datetime()})
	elif site.status in (REGISTERED, STOPPED_BY_APP):
		# church-scope: the registrations that one login asked for, which serve every church
		if frappe.db.count(SITE, {"requested_by": user, "status": WAITING}) >= MAX_WAITING_PER_USER:
			refuse(TooManyWaiting)
		site.status = WAITING

	if not site.requested_by:
		site.requested_by = user
		site.set("churches", [{"church": church["name"]} for church in people_provider.get_churches()])
	site.save(ignore_permissions=True)
	if site.status != before:
		tell_approvers_of_status(site, user)


def is_allow_screen_shown(client: str) -> bool:
	"""False when Frappe can skip the Allow screen: for this app, or for a user with an Active token of it."""
	return not (
		get_oauth_settings().skip_authorization == "Auto"
		or frappe.db.get_value("OAuth Client", client, "skip_authorization")
	)


def link_member(site_name: str, user: str, member_key: str) -> None:
	"""Make the member row of the site and user, or give it the new member key."""
	name = frappe.db.get_value(MEMBER, {"connected_site": site_name, "user": user})
	if frappe.db.get_value(MEMBER, {"member_key": member_key}) not in (None, name):
		refuse(InvalidCall)

	member = frappe.get_doc(MEMBER, name) if name else frappe.new_doc(MEMBER)
	member.update(
		{"connected_site": site_name, "user": user, "member_key": member_key, "linked_on": now_datetime()}
	)
	member.save(ignore_permissions=True)


def get_facts(site, user: str) -> dict:
	"""What the app may know of a member: the church, when the site serves it, the age group, and the
	site's churches whose replies the member may see as a leader."""
	churches = get_site_churches(site)
	church = people_provider.get_member_church(user)
	return {
		"church": church if church in churches else None,
		"age_status": people_provider.get_age_status(user),
		"leader_churches": get_reply_churches(user, churches),
	}


def get_reply_churches(user: str, churches: list[str]) -> list[str]:
	"""The churches of *churches* whose Connection Cards *user* may read."""
	if not frappe.has_permission(CARD, "read", user=user):
		return []
	allowed = people_provider.get_leader_churches(user)
	return [church for church in churches if allowed is None or church in allowed]


def get_site_churches(site) -> list[str]:
	return [row.church for row in site.churches]


@frappe.whitelist(allow_guest=True, methods=["GET"])
@rate_limit(limit=600, seconds=60 * 60)
def get_connection() -> dict:
	"""The status of the signed app's registration, and its churches once approved. Reads only.

	Returns {"status", "accepts", "title", "adult_age", "churches": [{"church", "title", "contact_line"}]}.
	"""
	site, _body = get_signed_site()
	return get_connection_answer(site)


def get_connection_answer(site) -> dict:
	"""The registration as the app shows it. Only an approved site gets its churches."""
	churches = get_site_churches(site) if site.status == APPROVED else []
	return {
		"status": site.status,
		"accepts": is_connected_sites_on(),
		"title": get_title(),
		"adult_age": people_provider.get_adult_age(),
		"churches": [
			{
				"church": church,
				"title": clean_text(frappe.db.get_value("Cit Church", church, "church_name"), TITLE_LENGTH),
				"contact_line": clean_text(people_provider.get_contact_line(church), CONTACT_LINE_LENGTH),
			}
			for church in churches
		],
	}


@frappe.whitelist(allow_guest=True, methods=["POST"])
@rate_limit(limit=600, seconds=60 * 60)
def get_members() -> dict:
	"""The facts of up to 100 members linked to the signed app, by member key. Reads only.

	Returns {"members": {key: {"church", "age_status", "leader_churches"} or null}}. A key with no link, or
	of a login that can no longer connect, is null.
	"""
	site, body = get_signed_site()
	require_approved(site)
	keys = get_texts(body, "member_keys", MEMBER_KEY.fullmatch)
	# church-scope: the member links of one connected site, whatever church each member is in
	links = frappe.get_all(
		MEMBER,
		filters={"connected_site": site.name, "member_key": ("in", keys)},
		fields=["member_key", "user"],
		as_list=True,
	)
	users = dict(links)
	return {
		"members": {
			key: get_facts(site, users[key]) if key in users and can_connect(users[key]) else None
			for key in keys
		}
	}


@frappe.whitelist(allow_guest=True, methods=["POST"])
@rate_limit(limit=600, seconds=60 * 60)
def receive_contact() -> dict:
	"""Make the Connection Card of a reply that the signed app sends. Changes data.

	Returns {"doctype", "name"}. The same reference gives the same card, so the app can send it again.
	"""
	site, body = get_signed_site()
	site = frappe.get_doc(SITE, site.name, for_update=True)  # calls at once take turns at the daily limit
	require_approved(site)
	contact = check_contact(body.get("contact"))
	if contact["church"] not in get_site_churches(site):
		refuse(ChurchNotInConnection)

	if not get_card(site.name, {"reference": contact["reference"]}):
		count_new_card(site)
	return {"doctype": CARD, "name": make_card(site.name, contact)}


def count_new_card(site) -> None:
	"""Count one more card toward the site's Cards a Day, or refuse it with DailyCapReached.

	Redis also counts the cards that were withdrawn since, and those of a call that held the site's row
	until now, which this transaction cannot see yet. The cards themselves count when the cache was cleared.
	"""
	key = frappe.cache.make_key(f"ibt_cards:{site.name}:{today()}")
	# church-scope: the cards of one connected site, which serves the churches its approver listed
	kept = frappe.db.count(CARD, {"connected_site": site.name, "creation": (">=", today())})
	taken = max(kept, int(frappe.cache.get(key) or 0))
	if taken >= site.cards_per_day:
		refuse(DailyCapReached)
	frappe.cache.set(key, taken + 1, ex=DAY_SECONDS)


def check_contact(contact) -> dict:
	"""*contact* after the contact check, with the tags taken out of its free texts.

	The rules are those of the Connection Card, with Frappe's own phone and email rules, so the card cannot
	fail later with a message that holds a value. Each message names the field, never its value.
	"""
	invalid = get_invalid_key(contact)
	if invalid:
		refuse(ContactRefused, _("The field {0} is not valid.").format(invalid))

	contact = {**dict.fromkeys(CONTACT_RULES), **contact}
	contact.update({key: (contact[key] or "").strip() or None for key in EMPTY_AS_NONE})
	return {
		key: strip_html_tags(value) if key in CONTACT_TEXTS and value else value
		for key, value in contact.items()
	}


def get_invalid_key(contact) -> str | None:
	"""The first key of *contact* that breaks its rule; "contact" for a contact with a key of its own."""
	if not isinstance(contact, dict) or set(contact) - set(CONTACT_RULES):
		return "contact"
	invalid = next((key for key, is_valid in CONTACT_RULES.items() if not is_valid(contact.get(key))), None)
	last_name = contact.get("last_name")
	if not invalid and last_name and len(f"{contact['first_name']} {last_name}") > NAME_LENGTH:
		return "last_name"  # the card's full name
	return invalid


def is_text(value, most: int, least: int = 0) -> bool:
	return isinstance(value, str) and least <= len(value) <= most


def is_optional_text(value, most: int) -> bool:
	return value is None or is_text(value, most)


def is_email(value) -> bool:
	"""Null, or one plain address: Frappe's own check gives it back unchanged."""
	return value in (None, "") or (
		is_text(value, NAME_LENGTH) and "," not in value and validate_email_address(value) == value
	)


def is_phone(value) -> bool:
	"""Null, or Frappe's own phone rule. Never with throw=True, whose message holds the number."""
	return value in (None, "") or (isinstance(value, str) and validate_phone_number(value))


def is_moment(value) -> bool:
	"""Null, or an ISO date and time that the card can keep. get_datetime alone guesses a date from "monday"."""
	if value in (None, ""):
		return True
	try:
		return isinstance(value, str) and bool(
			datetime.fromisoformat(value) and people_provider.get_site_time(value)
		)
	except (ValueError, OverflowError):
		return False


# The keys of a contact (interface 1) and their rules. A missing key counts as null.
CONTACT_RULES = {
	"reference": lambda value: isinstance(value, str) and bool(REFERENCE.fullmatch(value)),
	"source_app": lambda value: is_text(value, 40),
	"first_name": lambda value: is_text(value, NAME_LENGTH, 1),
	"last_name": lambda value: is_optional_text(value, NAME_LENGTH),
	"email": is_email,
	"phone": is_phone,
	"address": lambda value: is_optional_text(value, 500),
	"message": lambda value: is_optional_text(value, 2000),
	"wants": lambda value: (
		isinstance(value, list)
		and len(value) <= len(people_provider.REPLY_KINDS)
		and all(isinstance(code, str) and code in people_provider.REPLY_KINDS for code in value)
	),
	"how_heard": lambda value: is_optional_text(value, NAME_LENGTH),
	"church": lambda value: is_optional_text(value, NAME_LENGTH),
	"language": lambda value: is_optional_text(value, 10),
	"church_news": lambda value: isinstance(value, bool),
	"consent_method": lambda value: (
		value in (None, "") or (isinstance(value, str) and value in people_provider.CONSENT_METHODS)
	),
	"consent_wording": lambda value: is_optional_text(value, 2000),
	"consented_at": is_moment,
	"is_adult": lambda value: value is None or (type(value) in (bool, int) and value in (0, 1)),
}


def get_card(site_name: str, filters: dict, for_update: bool = False) -> str | None:
	"""The card that *filters* find, when the site sent it; CardOfAnotherSite for a card that another app
	or this church site's own form made."""
	card = frappe.db.get_value(CARD, filters, ["name", "connected_site"], as_dict=True, for_update=for_update)
	if card and card.connected_site != site_name:
		refuse(CardOfAnotherSite)
	return card.name if card else None


def make_card(site_name: str, contact: dict) -> str:
	"""The people provider's card for *contact*, marked as sent by the site.

	A provider error becomes the fixed text, because Frappe's messages can hold the value that failed.
	When another call made the card of this reference first, its row is committed by now, and a locking
	read sees it.
	"""
	try:
		name = people_provider.receive_contact(contact)["name"]
	except frappe.UniqueValidationError:
		frappe.clear_messages()
		name = get_card(site_name, {"reference": contact["reference"]}, for_update=True)
	except frappe.ValidationError:
		frappe.clear_messages()
		name = None
	if not name:
		refuse(ContactRefused)

	frappe.db.set_value(CARD, name, "connected_site", site_name, update_modified=False)
	return name


@frappe.whitelist(allow_guest=True, methods=["POST"])
@rate_limit(limit=600, seconds=60 * 60)
def get_contact_statuses() -> dict:
	"""The statuses of up to 100 cards that the signed app sent, by card name. Reads only.

	Returns {"statuses": {name: "waiting", "done" or "gone"}}. A card of another app is gone.
	"""
	site, body = get_signed_site()
	names = get_texts(body, "names", lambda name: is_text(name, NAME_LENGTH, 1))
	# church-scope: the cards of one connected site, which serves the churches its approver listed
	own = frappe.get_all(CARD, filters={"name": ("in", names), "connected_site": site.name}, pluck="name")
	return {
		"statuses": {
			name: people_provider.get_contact_status(CARD, name) if name in own else people_provider.GONE
			for name in names
		}
	}


@frappe.whitelist(allow_guest=True, methods=["POST"])
@rate_limit(limit=600, seconds=60 * 60)
def withdraw_contact() -> dict:
	"""Withdraw a card that the signed app sent, by its name or by the reference of its reply. Changes data.

	A card not processed yet is deleted; a processed one loses the Church News that it gave. It works while
	stopped and with the switch off. Returns {"withdrawn": true}, also when there is no such card.
	"""
	site, body = get_signed_site()
	filters = get_card_filters(body)
	if not site.approved_on:
		# It never sent a card, and the answer for another app's card would tell a stranger which exist.
		refuse_status(site.status)
	card = get_card(site.name, filters)
	if card:
		people_provider.withdraw_contact(CARD, card)
	return {"withdrawn": True}


def get_card_filters(body: dict) -> dict:
	"""{"name"} or {"reference"} of a withdrawal: one of the two, never both."""
	name, reference = body.get("name"), body.get("reference")
	if name and not reference and is_text(name, NAME_LENGTH):
		return {"name": name}
	if reference and not name and CONTACT_RULES["reference"](reference):
		return {"reference": reference}
	refuse(InvalidCall)


@frappe.whitelist(allow_guest=True, methods=["POST"])
@rate_limit(limit=600, seconds=60 * 60)
def unlink_member() -> dict:
	"""End the link of one member to the signed app, by member key. Changes data.

	Returns {"unlinked": true}, also when the key has no link.
	"""
	site, body = get_signed_site()
	name = frappe.db.get_value(MEMBER, {"connected_site": site.name, "member_key": get_member_key(body)})
	if name:
		# A Deleted Document would keep the member key.
		frappe.delete_doc(MEMBER, name, ignore_permissions=True, delete_permanently=True)
	return {"unlinked": True}


@frappe.whitelist(allow_guest=True, methods=["POST"])
@rate_limit(limit=600, seconds=60 * 60)
def disconnect() -> dict:
	"""Stop the registration of the signed app, at the app's own wish. Changes data.

	Stopped and Refused stay, because they are the church's own decision. The approvers hear when an
	approved app stops. Returns {"status"}.
	"""
	site, _body = get_signed_site()
	site = frappe.get_doc(SITE, site.name, for_update=True)
	if site.status in (REGISTERED, WAITING, APPROVED):
		was_approved = site.status == APPROVED
		site.status = STOPPED_BY_APP
		site.save(ignore_permissions=True)
		if was_approved:
			tell_approvers_of_status(site)
	return {"status": site.status}


def get_signed_site() -> tuple:
	"""The Connected Site that signed this call, and the JSON object of the call's body.

	The checks run in the order of the interface: the headers, the site, the signature, a nonce used once,
	then the body. The raw Redis set raises while Redis is down, so a nonce never passes unchecked. No
	local holds the headers or the body until the checks pass, so a developer_mode traceback of a Redis
	error shows neither.
	"""
	site, moment, nonce, signature = (
		frappe.request.headers.get(f"X-Ibt-{part}") for part in ("Site", "Time", "Nonce", "Signature")
	)
	if not (
		site and is_recent(moment) and NONCE.fullmatch(nonce or "") and SIGNATURE.fullmatch(signature or "")
	):
		refuse(SignatureRefused)
	# The database finds a name in any letter case, which would give the same call a second nonce.
	if frappe.db.get_value(SITE, site, "name") != site:
		refuse(UnknownSite)
	if not is_signed_by(site, moment, nonce, signature):
		refuse(SignatureRefused)
	if not frappe.cache.set(frappe.cache.make_key(f"ibt_nonce:{site}:{nonce}"), 1, ex=NONCE_SECONDS, nx=True):
		refuse(SignatureRefused)

	return frappe.get_doc(SITE, site), read_body(frappe.request.get_data())


def is_signed_by(site: str, moment: str, nonce: str, signature: str) -> bool:
	"""True when the key of *site* made *signature* for this request's method, path, query and body."""
	request = frappe.request
	key = get_decrypted_password(SITE, site, "site_key", raise_exception=False)
	query = request.query_string.decode(errors="replace")
	expected = get_signature(
		key or "", moment, nonce, request.method, request.path, query, request.get_data()
	)
	return bool(key) and hmac.compare_digest(expected, signature)


def is_recent(moment: str | None) -> bool:
	"""True for whole Unix seconds within CLOCK_SKEW of now."""
	return bool(moment and TIME.fullmatch(moment)) and abs(int(moment) - time.time()) <= CLOCK_SKEW


def get_signature(key: str, moment: str, nonce: str, method: str, path: str, query: str, body: bytes) -> str:
	"""The X-Ibt-Signature of a call: "v1=" and the hex HMAC-SHA256, with the site key, of the signed text.

	The text joins with line breaks: v1, the time, the nonce, the method, the path, the query without "?",
	and the hex SHA-256 of the body. The other app signs the same way: keep the test vector passing.
	"""
	text = "\n".join(("v1", moment, nonce, method.upper(), path, query, hashlib.sha256(body).hexdigest()))
	return "v1=" + hmac.new(key.encode(), text.encode(), hashlib.sha256).hexdigest()


def read_body(body: bytes) -> dict:
	"""The JSON object of a signed call's body, of MAX_BODY bytes or fewer. An empty body is {}."""
	if len(body) > MAX_BODY:
		refuse(InvalidCall)
	try:
		data = json.loads(body) if body else {}
		json.dumps(data, ensure_ascii=False).encode()  # half a surrogate pair fits no text field
	except (ValueError, RecursionError):
		data = None
	if not isinstance(data, dict):
		refuse(InvalidCall)
	return data


def require_approved(site) -> None:
	"""Refuse cards and facts unless the switch is on and the site is approved."""
	if not is_connected_sites_on():
		refuse(ConnectedSitesOff)
	if site.status != APPROVED:
		refuse_status(site.status)


def refuse_status(status: str) -> None:
	"""Refuse a call that the site's status does not allow, with the error that says why."""
	if status == REFUSED:
		refuse(SiteRefused)
	if status in (STOPPED, STOPPED_BY_APP):
		refuse(SiteStopped)
	refuse(SiteWaiting)


def get_member_key(body: dict) -> str:
	key = body.get("member_key")
	if not (isinstance(key, str) and MEMBER_KEY.fullmatch(key)):
		refuse(InvalidCall)
	return key


def get_texts(body: dict, key: str, is_valid) -> list[str]:
	"""The 1 to MOST_RECORDS texts under *key* of a call's body, each valid, else InvalidCall."""
	values = body.get(key)
	if not (
		isinstance(values, list)
		and 1 <= len(values) <= MOST_RECORDS
		and all(isinstance(value, str) and is_valid(value) for value in values)
	):
		refuse(InvalidCall)
	return values


def limit_connected_site_tokens() -> None:
	"""auth_hooks: a token with an ibt. scope can only POST ibt_people.connect, with no cmd.

	Frappe runs a cmd field before it looks at /api/, and v1 sets its own cmd only after this hook, so a
	cmd here means another method. A request without a bearer token passes with no read.
	"""
	token = get_bearer_token()
	if not (token and has_ibt_scope(frappe.db.get_value("OAuth Bearer Token", token, "scopes"))):
		return
	request = frappe.request
	if request.method != "POST" or request.path != CONNECT_PATH or frappe.form_dict.get("cmd"):
		refuse(NotAConnectToken)


def refuse_other_ibt_tokens(doc, method=None) -> None:
	"""OAuth Bearer Token before_insert: an ibt. token comes only from the code exchange of a registration.

	Frappe saves the token of every grant with new_doc and save, so a refresh comes through here too. The
	token request is a form POST, so its grant_type is in form_dict, and oauthlib refuses a query string
	on it.
	"""
	if has_ibt_scope(doc.scopes) and not (
		frappe.form_dict.get("grant_type") == "authorization_code" and frappe.db.exists(SITE, doc.client)
	):
		refuse(NotAConnectToken)


def check_oauth_client(doc, method=None) -> None:
	"""OAuth Client validate: only register_site gives the ibt. scopes, and no name or scope holds markup.

	Members read both on the Allow screen, so both stay plain text.
	"""
	if has_ibt_scope(doc.scopes) and not (
		doc.flags.connected_site_client or frappe.db.exists(SITE, doc.name)
	):
		refuse(AppNotAllowed)
	if any(mark in f"{doc.app_name}{doc.scopes}" for mark in "<>"):
		refuse(AppNotAllowed, _("An app name or a scope cannot hold < or >."))


def has_ibt_scope(scopes: str | None) -> bool:
	"""True when *scopes* hold a scope that the Allow screen shows as an ibt. scope.

	The screen shows _(scope.title()), so "IBT.Member" reads as "ibt.member" does.
	"""
	return any(scope.title().lower().startswith(SCOPE_PREFIX) for scope in (scopes or "").split())


def refuse_framing_of_sign_in(response, request) -> None:
	"""after_request: no other site may frame Frappe's OAuth pages, where an approver's Allow approves an app.

	It covers /api/method/, /api/v2/method/ and the cmd branch, and the Allow screen of every app.
	"""
	command = frappe.form_dict.get("cmd")
	# API v2 also takes a path that ends in a slash.
	methods = (command if isinstance(command, str) else "", request.path.rstrip("/").rpartition("/")[2])
	if response is not None and any(method.startswith(OAUTH_METHODS) for method in methods):
		response.headers["Content-Security-Policy"] = "frame-ancestors 'none'"
		response.headers["X-Frame-Options"] = "DENY"


def forget_user(user, method=None) -> None:
	"""doc_events on_trash of User: the user's links to connected sites go with the user."""
	if frappe.flags.in_migrate and not frappe.db.table_exists(MEMBER):
		return  # another app's patch deleted a User before migrate made the table
	# church-scope: the links of one user, whatever church the user is in
	for name in frappe.get_all(MEMBER, filters={"user": user.name}, pluck="name"):
		# A Deleted Document would keep the member key.
		frappe.delete_doc(MEMBER, name, ignore_permissions=True, delete_permanently=True)


def tell_approvers_of_status(site, user: str | None = None) -> None:
	"""Tell the approvers that *user*'s sign-in approved the site or made it wait, or that the app stopped
	itself. Only a site that waits for them also gets an email."""
	app = escape_html(_("{0} at {1}").format(site.app_title, site.site_host))
	link = get_link_to_form(SITE, site.name, escape_html(_("Connected Sites")))
	if site.status == APPROVED:
		subject = _("{0} connected {1} to your church site").format(escape_html(user), app)
		message = _("{0} approved {1} when they signed in. You can stop it in {2}.").format(
			escape_html(user), app, link
		)
	elif site.status == WAITING:
		subject = _("{0} asks to connect to your church site").format(app)
		message = _("{1} signed in on {0} and asked to connect it. Approve or refuse it in {2}.").format(
			app, escape_html(user), link
		)
	else:
		subject = _("{0} stopped its connection").format(app)
		message = _(
			"{0} will send no more replies. Churchit still takes back a reply that a friend withdraws."
		).format(app)
	tell_approvers(subject, message, site.name, email=site.status == WAITING)


def tell_approvers(subject: str, message: str, site: str, email: bool = False) -> None:
	"""Leave each approver a bell notice about *site*, and with *email* an email too. *subject* and *message*
	are HTML.

	The email needs an outgoing email account. Without one it is logged, because the app's call must not
	fail, and the app does not get Frappe's message about the account.
	"""
	approvers = get_approvers()
	tell_system_managers(subject, message, SITE, site, users=approvers)
	if not email:
		return
	try:
		frappe.sendmail(
			recipients=[
				frappe.db.get_value("User", user, "email") for user in approvers if user != "Administrator"
			],
			subject=subject,
			message=message,
			reference_doctype=SITE,
			reference_name=site,
		)
	except frappe.OutgoingEmailError as error:
		frappe.clear_last_message()
		frappe.log_error(_("Could not email the approvers of a connected site"), str(error))


def get_approvers() -> list[str]:
	"""Each enabled login that approves a connected site (can_loosen): each System Manager, and each Church
	Manager who can see every church."""
	users = {
		user
		for role in ("System Manager", "Church Manager")
		for user in get_info_based_on_role(role, "name", ignore_permissions=True)
	}
	return sorted(user for user in users if can_loosen(user))


def remove_unused_registrations() -> None:
	"""Daily job: delete each registration that no member signed in to for a day, and end each sign-in that
	no app finished within an hour.

	Any guest can register a site and disconnect it, so a disconnected one that nobody asked for goes too.
	connect revokes a sign-in's token at once, so an ibt. token that is still Active after an hour was never
	used, whatever app it belongs to. Unused codes of the registrations go too. Frappe deletes revoked
	tokens every hour.
	"""
	a_day_ago, an_hour_ago = add_to_date(now_datetime(), days=-1), add_to_date(now_datetime(), hours=-1)
	# church-scope: the registrations that no member signed in to, which serve no church yet
	for name in frappe.get_all(
		SITE,
		filters={
			"status": ("in", (REGISTERED, STOPPED_BY_APP)),
			"requested_by": ("is", "not set"),
			"creation": ("<", a_day_ago),
		},
		pluck="name",
	):
		frappe.delete_doc(SITE, name, ignore_permissions=True, delete_permanently=True)

	# church-scope: the sign-ins of any app, which belong to a login and not to a church
	tokens = frappe.get_all(
		"OAuth Bearer Token",
		filters={"status": "Active", "scopes": ("like", f"%{SCOPE_PREFIX}%"), "creation": ("<", an_hour_ago)},
		fields=["name", "scopes"],
	)
	if unused := [token.name for token in tokens if has_ibt_scope(token.scopes)]:
		frappe.db.set_value("OAuth Bearer Token", {"name": ("in", unused)}, "status", "Revoked")

	# church-scope: the sign-in apps of the connected sites, which belong to no church
	if clients := frappe.get_all(SITE, pluck="name"):
		frappe.db.delete(
			"OAuth Authorization Code", {"client": ("in", clients), "creation": ("<", an_hour_ago)}
		)
