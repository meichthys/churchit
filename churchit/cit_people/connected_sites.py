# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Apps on other websites, such as Evangelizeit, that ask to connect to this church site.

The app's server registers its site (`register_site`) and gets a site key that only that answer gives
out; it signs every later call with the key. A member signs in on Frappe's own Allow screen, and the app
calls `connect` once with the member's token. An approver (`cit_ai_settings.can_loosen`) approves the site,
in the desk or by signing in with `ibt.church`. Then the app sends the replies of people who asked for
contact as Connection Cards, and can withdraw them. connected_site_access.py checks who calls.
"""

import re
import secrets
import unicodedata
from html import unescape

import frappe
from frappe import N_, _
from frappe.core.doctype.role.role import get_info_based_on_role
from frappe.integrations.utils import get_oauth_settings
from frappe.rate_limiter import rate_limit
from frappe.utils import add_to_date, escape_html, get_link_to_form, now_datetime, today

from churchit.ai.switch import tell_system_managers
from churchit.church_scope import root_church
from churchit.cit_people import people_provider
from churchit.cit_people.connected_site_access import (
	SCOPE_PREFIX,
	SITE,
	CardOfAnotherSite,
	ChurchNotInConnection,
	ConnectedSitesOff,
	ContactRefused,
	DailyCapReached,
	InvalidCall,
	InvalidRedirect,
	NotAConnectToken,
	NotInChurch,
	SignatureRefused,
	SiteRefused,
	SiteStopped,
	SiteWaiting,
	TooManyWaiting,
	get_bearer_token,
	get_signed_site,
	has_ibt_scope,
	refuse,
)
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
from churchit.cit_people.privacy import forget_deleted_cards
from churchit.cit_setup.doctype.cit_ai_settings.cit_ai_settings import can_loosen

CARD = "Cit Connection Card"
# It marks a church website for the app that asks, and stays 1 for good.
INTERFACE = 1
# Evangelizeit was once spelled EvangelizeIT, and a site that is not updated yet still sends that.
NEW_NAMES = {"EvangelizeIT": "Evangelizeit"}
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
# The Allow screen shows _(scope.title()); en.csv gives the English sentences.
SCOPE_TITLES = (N_("Ibt.Member"), N_("Ibt.Church"))
MAX_WAITING_PER_USER = 3
MOST_RECORDS = 100
# The most characters that another app takes of a title or a contact line that this site sends.
TITLE_LENGTH, CONTACT_LINE_LENGTH = 80, 140
DAY_SECONDS = 24 * 60 * 60
MEMBER_KEY = re.compile(r"[A-Za-z0-9_-]{22,64}")
# Where Frappe sends a member with the sign-in code: https to a host name whose last label starts with a
# letter, so never an IP address or localhost, with no user, port, query or fragment.
REDIRECT = re.compile(
	r"(?P<origin>https://(?P<host>(?:[A-Za-z0-9-]+\.)+[A-Za-z][A-Za-z0-9-]*))(?P<path>/[A-Za-z0-9._~/-]*)?"
)
# A development or test site also takes http, a port and a local host, such as another site of the bench.
TEST_REDIRECT = re.compile(
	r"(?P<origin>https?://(?P<host>[A-Za-z0-9.-]+)(?::[0-9]{1,5})?)(?P<path>/[A-Za-z0-9._~/-]*)?"
)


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

	Any app can register under a name of its own (`is_app_name`), because the approver decides by its address.
	Makes a public OAuth Client with the ibt. scopes and a Connected Site that waits for its first sign-in.
	Returns {"site", "key", "title", "interface"}: this answer is the only one that gives out the key.
	"""
	if not is_connected_sites_on():
		refuse(ConnectedSitesOff)
	if not is_app_name(app):
		refuse(InvalidCall)

	app = NEW_NAMES.get(app, app)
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


def is_app_name(name: str) -> bool:
	"""True for 1 to 40 letters and digits of any script, spaces, -, & and ', with a letter or a digit first.

	So a name never looks like a web address. The vowel signs of Hindi and other scripts (category M) belong to
	the letters. Frappe's Allow screen prints the name as HTML, so a name with a sign that HTML reads, such as
	"&middot", is refused.
	"""
	return (
		1 <= len(name) <= 40
		and (name[0].isalpha() or name[0].isdecimal())
		and all(
			character.isalpha()
			or character.isdecimal()
			or character in " -&'"
			or unicodedata.category(character).startswith("M")
			for character in name
		)
		and unescape(name) == name
	)


def get_redirect(redirect_uri: str) -> re.Match:
	"""The parts of the address that Frappe sends the member back to with the code, else InvalidRedirect."""
	if frappe.conf.developer_mode or frappe.conf.allow_tests:
		redirect = TEST_REDIRECT.fullmatch(redirect_uri)
	else:
		redirect = REDIRECT.fullmatch(redirect_uri)
		if redirect and redirect["host"].lower().endswith(".localhost"):
			redirect = None

	# The host stands behind the app's name in the name of the OAuth Client, a field of 140 characters.
	if not redirect or len(redirect["host"]) > 90 or len(redirect["path"] or "") > 200:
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
	"""Connect the app that signed the call by this sign-in, and link its member to the app. Changes data.

	The app calls it once, with the bearer token of Frappe's Allow screen. That token, and every other Active
	token of the app and member, is revoked and committed first. An approver's ibt.church approves the app;
	another member's sign-in asks the approvers. With no "member_key" in the body it links nobody, for an app
	that asks only the church office. Returns the answer of get_connection with "member", which holds the facts
	of the linked member once the app is approved.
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

	member_key = None if body.get("member_key") is None else get_member_key(body)
	set_status(site, token.user, token.scopes.split())
	if member_key:
		link_member(site.name, token.user, member_key)
	member = get_facts(site, token.user) if member_key and site.status == APPROVED else None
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
	own_church = people_provider.get_member_church(user)
	leads = people_provider.get_leader_churches(user)
	return {
		"church": own_church if own_church in churches else None,
		"age_status": people_provider.get_age_status(user),
		"leader_churches": [church for church in churches if church in leads],
	}


def get_site_churches(site) -> list[str]:
	"""The churches that the site serves, each one once: a merge of two churches leaves two rows for one."""
	return list(dict.fromkeys(row.church for row in site.churches))


@frappe.whitelist(allow_guest=True, methods=["GET"])
@rate_limit(limit=600, seconds=60 * 60)
def get_connection() -> dict:
	"""The status of the signed app's registration, and its churches once approved. Reads only.

	Returns {"status", "accepts", "title", "adult_age",
	"churches": [{"church", "title", "contact_line", "is_public"}]}. The app shows a guest only the public
	churches, and only these have a contact line.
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
				"church": church["name"],
				"title": clean_text(church["title"], TITLE_LENGTH),
				"contact_line": clean_text(
					people_provider.get_contact_line(church["name"]), CONTACT_LINE_LENGTH
				),
				"is_public": church["is_public"],
			}
			for church in people_provider.get_churches()
			if church["name"] in churches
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
	contact = people_provider.check_contact(body.get("contact"), ContactRefused)
	if contact["church"] not in get_site_churches(site):
		refuse(ChurchNotInConnection)

	if not get_card(site.name, contact["reference"]):
		count_new_card(site)
	return {"doctype": CARD, "name": make_card(site.name, contact)}


def count_new_card(site) -> None:
	"""Count one more card toward the site's Cards a Day, or refuse it with DailyCapReached.

	Redis also counts the cards of a call that held the site's row until now, which this transaction cannot
	see yet. The cards themselves count when the cache was cleared.
	"""
	key = frappe.cache.make_key(f"ibt_cards:{site.name}:{today()}")
	# church-scope: the cards of one connected site, which serves the churches its approver listed
	kept = frappe.db.count(CARD, {"connected_site": site.name, "creation": (">=", today())})
	taken = max(kept, int(frappe.cache.get(key) or 0))
	if taken >= site.cards_per_day:
		refuse(DailyCapReached)
	frappe.cache.set(key, taken + 1, ex=DAY_SECONDS)


def get_card(site_name: str, reference: str, for_update: bool = False) -> str | None:
	"""The card of *reference*, when the site sent it; CardOfAnotherSite for a card that another app sent."""
	filters = {"reference": reference}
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
		name = get_card(site_name, contact["reference"], for_update=True)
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
	"""The statuses of up to 100 contacts that the signed app sent, by their reference. Reads only.

	Returns {"statuses": {reference: "waiting", "done", "gone" or "unknown"}}. It leaves out a card that another
	app sent, which tells the app that there is one. So a site that was never approved gets no answer.
	"""
	site, body = get_signed_site()
	references = get_texts(body, "references", people_provider.is_reference)
	if not site.approved_on:
		refuse_status(site.status)
	# church-scope: which app sent these cards, whatever church each one is in
	cards = frappe.get_all(
		CARD, filters={"reference": ("in", references)}, fields=["reference", "connected_site"]
	)
	# The database finds a reference in any letter case.
	others = {card.reference.lower() for card in cards if card.connected_site != site.name}
	return {
		"statuses": {
			reference: people_provider.get_contact_status(reference)
			for reference in references
			if reference.lower() not in others
		}
	}


@frappe.whitelist(allow_guest=True, methods=["POST"])
@rate_limit(limit=600, seconds=60 * 60)
def withdraw_contact() -> dict:
	"""Take back a contact that the signed app sent, by its reference. Changes data.

	It works in every status of the card, while the app is stopped and with the switch off. Returns
	{"withdrawn": true}, also when there is no such card. When staff deleted the card by hand, the copy that Frappe
	keeps goes, and for one that another app sent, the answer is the same and the copy stays.
	"""
	site, body = get_signed_site()
	reference = body.get("reference")
	if not people_provider.is_reference(reference):
		refuse(InvalidCall)
	if not site.approved_on:
		# It never sent a card, and the answer for another app's card would tell a stranger which exist.
		refuse_status(site.status)
	if get_card(site.name, reference, for_update=True):
		people_provider.withdraw_contact(reference)
	else:
		forget_deleted_cards(reference, site.name)
	return {"withdrawn": True}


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
			subject=unescape(subject),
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
