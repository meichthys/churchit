# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""How this site checks an app on another website: the signature of its calls, and the sign-in of a member.

`get_signed_site` checks the signature. A call that is refused gets one of the errors here, with a fixed
text. The OAuth rules keep the power of an `ibt.` token inside `ibt_people.connect`.

Two of the hooks run at every request (`limit_connected_site_tokens` and `refuse_framing_of_sign_in`), so
this module imports nothing but Frappe: a fault in the people provider must not close the whole site.
"""

import hashlib
import hmac
import json
import re
import time

import frappe
from frappe import N_, _
from frappe.utils.password import get_decrypted_password

SITE = "Cit Connected Site"
SCOPE_PREFIX = "ibt."
CONNECT_PATH = "/api/method/ibt_people.connect"
OAUTH_METHODS = "frappe.integrations.oauth2."
MAX_BODY = 64 * 1024
# The seconds that the app's clock may differ from this site's, and the seconds Redis keeps a nonce.
CLOCK_SKEW = 300
NONCE_SECONDS = 600
TIME = re.compile(r"[0-9]{1,20}")
NONCE = re.compile(r"[A-Za-z0-9_-]{16,64}")
SIGNATURE = re.compile(r"v1=[0-9a-f]{64}")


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


class WrongClock(CallRefused, frappe.AuthenticationError):
	text = N_("The clock of the app's server is wrong.")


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


def get_signed_site() -> tuple:
	"""The Connected Site that signed this call, and the JSON object of the call's body.

	The checks run in the order of the interface: the headers, the time, the site, the signature, a nonce used
	once, then the body. The raw Redis set raises while Redis is down, so a nonce never passes unchecked. No
	local holds the headers or the body until the checks pass, so a developer_mode traceback of a Redis
	error shows neither.
	"""
	# Frappe reads a body that is sent as JSON or as a form into it, and logs it when a call fails.
	frappe.local.form_dict.clear()
	site, moment, nonce, signature = (
		frappe.request.headers.get(f"X-Ibt-{part}") for part in ("Site", "Time", "Nonce", "Signature")
	)
	if not (
		site
		and TIME.fullmatch(moment or "")
		and NONCE.fullmatch(nonce or "")
		and SIGNATURE.fullmatch(signature or "")
	):
		refuse(SignatureRefused)
	if abs(int(moment) - time.time()) > CLOCK_SKEW:
		refuse(WrongClock)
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


def get_bearer_token() -> str | None:
	"""The token of the Authorization header, read as frappe.auth.validate_auth reads it: split on one
	space, with the scheme word in any case."""
	parts = frappe.get_request_header("Authorization", "").split(" ")
	if len(parts) == 2 and parts[0].lower() == "bearer" and parts[1]:
		return parts[1]
	return None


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
