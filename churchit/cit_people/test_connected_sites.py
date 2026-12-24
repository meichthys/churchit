# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Connected sites: the signed calls of an app on another website, a member's sign-in through Frappe's own
OAuth endpoints, and the rules that keep an ibt. token inside connect.

Each call goes through Frappe's own request function (frappe.app.application): the form dict,
validate_auth with the auth hooks, the cmd branch or the API router, the error answer, the commit or
rollback, and the after_request hooks. Only the start differs, so the request keeps the test's site
connection, and a commit or rollback inside it moves a savepoint of the test's transaction.
"""

import hashlib
import hmac
import inspect
import json
import secrets
import subprocess
import sys
import time
import uuid
from contextlib import contextmanager
from datetime import datetime
from email import message_from_string, policy
from unittest.mock import patch
from urllib.parse import parse_qs, quote, urlencode, urlsplit

import frappe
import frappe.app
import redis
from frappe.app import make_form_dict
from frappe.integrations.utils import OAuth2DynamicClientMetadata, create_new_oauth_client
from frappe.permissions import clear_user_permissions_for_doctype
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_to_date, cint, now_datetime
from frappe.utils.password import get_decrypted_password
from werkzeug.datastructures import Headers
from werkzeug.test import EnvironBuilder
from werkzeug.wrappers import Request, Response

from churchit.cit_communications.consent import allowed
from churchit.cit_communications.doctype.cit_communication_consent.cit_communication_consent import EMAIL
from churchit.cit_communications.doctype.cit_communication_purpose.cit_communication_purpose import (
	CHURCH_NEWS,
)
from churchit.cit_people import connected_site_access, connected_sites, people_provider
from churchit.cit_people.connected_site_access import (
	CONNECT_PATH,
	MAX_BODY,
	SITE,
	AppNotAllowed,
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
	UnknownSite,
	WrongClock,
	get_signature,
	has_ibt_scope,
)
from churchit.cit_people.connected_sites import (
	CARD,
	CHURCH_SCOPE,
	CONNECT_ROLES,
	MAX_WAITING_PER_USER,
	MEMBER_SCOPE,
	get_redirect,
	remove_unused_registrations,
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
from churchit.cit_people.doctype.cit_connected_site.test_cit_connected_site import (
	TEST_KEY,
	make_approver,
	make_branch_manager,
	make_connected_site,
	make_member_link,
)
from churchit.cit_people.doctype.cit_connection_card.cit_connection_card import CARD_WITHDRAWN, NEW
from churchit.cit_people.doctype.cit_person.test_cit_person import ensure_outgoing_email_account
from churchit.cit_people.membership import INACTIVE
from churchit.cit_people.test_people_provider import make_contact
from churchit.patches.v2_0 import write_the_name_evangelizeit
from churchit.patches.v2_0.allow_connected_sites import execute as allow_connected_sites
from churchit.tests.helpers import RollbackEachTest, ensure_user, make_person, make_two_churches

SETTINGS = "Cit People Settings"
TOKEN = "OAuth Bearer Token"
CODE = "OAuth Authorization Code"
METHOD_PATH = "/api/method/"
REGISTER_PATH = METHOD_PATH + "ibt_people.register_site"
APPROVE_PATH = METHOD_PATH + "frappe.integrations.oauth2.approve"
AUTHORIZE = "frappe.integrations.oauth2.authorize"
GET_TOKEN = "frappe.integrations.oauth2.get_token"
LOGGED_USER = METHOD_PATH + "frappe.auth.get_logged_user"
REDIRECT_URI = "https://evangelize.example.org/evangelize/church-connected"
MEMBER_USER = "_test_connected_member@example.com"
LEADER = "_test_connected_leader@example.com"
WRONG_KEY = "_test-wrong-site-key-0123456789abcdefghijk"
# The test vector of the interface, which the other app's suite checks too.
VECTOR_TIME, VECTOR_NONCE = "1766217600", "Zm9vYmFyYmF6cXV4cXV1eA"
VECTOR_BODY = b'{"name":"CONN-00042"}'
VECTOR_BODY_SHA256 = "0a7a785ef242e44c5f193acbb6bf91e77b3edb751470cfff5924b972f5aa40f2"
VECTOR_POST = "v1=4f851d10bbafdd93e27fa3a6c5d99023b2df17334576f9f738205a3539282ee6"
VECTOR_GET = "v1=0360d6d1a95ffdecb3bcdbca7845ce21dbc8b7b850f10d80fe7c1ba64b1abee5"
VERIFIER = "dBjftJeZ4CVP-mB92K27uhbUJU1p1r_wW1gFWFOEjXk"
CHALLENGE = "E9Melhoa2OwvFrEMTJguCHaoeK1t8URWbuGJSstw-cM"
APPLICATION = inspect.unwrap(frappe.app.application)
REQUEST_LOCALS = (
	"request",
	"request_ip",
	"is_ajax",
	"login_manager",
	"response",
	"response_headers",
	"form_dict",
	"message_log",
)
REQUEST_SAVEPOINT = "_test_connected_request"


def sign(site: str, key: str, method: str, path: str, body: bytes, moment=None, nonce=None) -> dict:
	"""The X-Ibt- headers of a call with no query, made as the app on the other website makes them."""
	moment = str(int(time.time()) if moment is None else moment)
	nonce = nonce or secrets.token_urlsafe(16)
	text = "\n".join(("v1", moment, nonce, method, path, "", hashlib.sha256(body).hexdigest()))
	signature = hmac.new(key.encode(), text.encode(), hashlib.sha256).hexdigest()
	return {
		"X-Ibt-Site": site,
		"X-Ibt-Time": moment,
		"X-Ibt-Nonce": nonce,
		"X-Ibt-Signature": f"v1={signature}",
	}


def read(response: Response) -> dict:
	return json.loads(response.get_data(as_text=True))


def get_messages(response: Response) -> list[str]:
	"""The texts of the answer's _server_messages."""
	return [
		json.loads(message)["message"] for message in json.loads(read(response).get("_server_messages", "[]"))
	]


def new_reference() -> str:
	return str(uuid.uuid4())


def new_member_key() -> str:
	return secrets.token_urlsafe(16)


def make_ai_client() -> str:
	"""An OAuth Client that an admin makes for an AI app, as a member may sign in."""
	return (
		frappe.get_doc(
			{
				"doctype": "OAuth Client",
				"app_name": "_Test Connected AI App",
				"scopes": "all",
				"redirect_uris": "https://app.example.org/callback",
				"default_redirect_uri": "https://app.example.org/callback",
				"allowed_roles": [{"role": "Church User"}],
			}
		)
		.insert(ignore_permissions=True)
		.name
	)


def make_dcr_client(**metadata) -> str:
	"""An OAuth Client that an app registers itself, through dynamic client registration."""
	values = {
		"client_name": "_Test Connected DCR App",
		"redirect_uris": ["https://app.example.org/callback"],
		"token_endpoint_auth_method": "none",
		**metadata,
	}
	return create_new_oauth_client(OAuth2DynamicClientMetadata(**values)).name


def insert_token(client: str, user: str, scopes: str = "all") -> str:
	"""A token stored as Frappe's token code stores one; its name is the access token."""
	return (
		frappe.get_doc(
			{
				"doctype": TOKEN,
				"client": client,
				"user": user,
				"scopes": scopes,
				"access_token": frappe.generate_hash(),
				"refresh_token": frappe.generate_hash(),
				"expires_in": 3600,
			}
		)
		.insert(ignore_permissions=True)
		.name
	)


@contextmanager
def form_dict(**values):
	"""The form dict of a request, such as the form POST of Frappe's token endpoint."""
	saved = frappe.local.form_dict
	frappe.local.form_dict = frappe._dict(values)
	try:
		yield
	finally:
		frappe.local.form_dict = saved


class ConnectedSitesTestCase(RollbackEachTest):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.root, cls.branch_a, cls.branch_b = make_two_churches()
		cls.addClassCleanup(frappe.clear_cache)
		cls.approver = make_approver()
		cls.member = ensure_user(MEMBER_USER, "ConnectedMember")
		# A new token's AI-app notice emails the System Managers; with no account it writes an Error Log.
		ensure_outgoing_email_account()

	def setUp(self):
		super().setUp()
		frappe.db.set_single_value(SETTINGS, "allow_connected_sites", 1)
		self.ip = f"_test-connected-{frappe.generate_hash(length=8)}"
		self.form_dicts, self.error_logs = [], []
		self.addCleanup(lambda: self.assertEqual(self.error_logs, [], "only an outage writes an Error Log"))
		for prefix in ("rl:churchit.cit_people.connected_sites", "ibt_nonce:", "ibt_cards:"):
			frappe.cache.delete_keys(prefix)
			self.addCleanup(frappe.cache.delete_keys, prefix)
		enqueue = patch("frappe.enqueue_doc")
		enqueue.start()
		self.addCleanup(enqueue.stop)

	def send(self, path: str, method: str = "POST", user: str = "Guest", ip: str | None = None, **environ):
		"""Frappe's answer to one request, from a browser signed in as *user* or from another server."""
		request = Request(
			EnvironBuilder(
				path=path, method=method, base_url=f"https://{frappe.local.site}", **environ
			).get_environ()
		)
		saved = {name: getattr(frappe.local, name) for name in REQUEST_LOCALS if hasattr(frappe.local, name)}
		rollback = frappe.db.rollback

		def start(request):
			frappe.local.request = request
			frappe.local.request_ip = ip or self.ip
			frappe.local.is_ajax = False
			frappe.local.login_manager = frappe._dict(user=user, clear_cookies=lambda: None)
			frappe.local.response = frappe._dict({"docs": []})
			frappe.local.response_headers = Headers()
			frappe.flags.pop("oauth_credentials", None)
			frappe.clear_messages()
			frappe.set_user(user)
			make_form_dict(request)

		frappe.db.savepoint(REQUEST_SAVEPOINT)
		try:
			with (
				patch("frappe.app.init_request", start),
				patch.object(
					frappe.db, "commit", side_effect=lambda *a, **k: frappe.db.savepoint(REQUEST_SAVEPOINT)
				),
				patch.object(
					frappe.db,
					"rollback",
					side_effect=lambda *a, save_point=None, **k: rollback(
						save_point=save_point or REQUEST_SAVEPOINT
					),
				),
				patch("frappe.utils.error.log_error", side_effect=self.record_error_log),
				patch("frappe.log_error", side_effect=self.record_error_log),
			):
				response = APPLICATION(request)
			self.form_dicts.append(frappe._dict(frappe.local.form_dict))
		finally:
			for name in REQUEST_LOCALS:
				if name in saved:
					setattr(frappe.local, name, saved[name])
				elif hasattr(frappe.local, name):
					delattr(frappe.local, name)
			frappe.flags.pop("oauth_credentials", None)
			frappe.set_user("Administrator")
		return response

	def record_error_log(self, *args, **kwargs) -> None:
		"""Keep what Frappe writes to an Error Log: the title, and the traceback with the locals in
		developer_mode."""
		self.error_logs.append(f"{args} {kwargs} {frappe.get_traceback(with_context=True)}")

	def call(self, site: str, function: str, payload=None, method="POST", key=TEST_KEY, **options):
		"""A call of the app's server to ibt_people.<function>, signed with *key* as the app signs it.

		*options* can give the signed body and its type, the time or nonce of the signature, an unsigned query,
		more headers, and the user or IP of the request.
		"""
		path = METHOD_PATH + f"ibt_people.{function}"
		body = options.pop("body", None)
		if body is None:
			body = json.dumps(payload or {}, separators=(",", ":")).encode() if method == "POST" else b""
		headers = sign(site, key, method, path, body, options.pop("moment", None), options.pop("nonce", None))
		headers.update({"Accept": "application/json", **options.pop("headers", {})})
		return self.send(
			path,
			method=method,
			headers=headers,
			data=body,
			content_type=options.pop("content_type", "application/octet-stream"),
			query_string=options.pop("query", ""),
			**options,
		)

	def get_message(self, response: Response):
		self.assertEqual(response.status_code, 200, response.get_data(as_text=True))
		return read(response)["message"]

	def assertRefused(self, response: Response, error: type) -> None:
		answer = read(response)
		self.assertEqual(answer.get("exc_type") or answer["errors"][0]["type"], error.__name__, answer)
		self.assertEqual(response.status_code, error.http_status_code)

	def register(self, redirect_uri: str = REDIRECT_URI, app: str = "Evangelizeit", **send) -> frappe._dict:
		"""register_site, as the app's server calls it: {"site", "key", "title", "interface"}."""
		response = self.send(REGISTER_PATH, json={"app": app, "redirect_uri": redirect_uri}, **send)
		return frappe._dict(self.get_message(response))

	def get_sign_in_query(self, site: str, **values) -> str:
		query = {
			"client_id": site,
			"redirect_uri": REDIRECT_URI,
			"response_type": "code",
			"scope": MEMBER_SCOPE,
			"state": "_test-state",
			"code_challenge": CHALLENGE,
			"code_challenge_method": "S256",
			**values,
		}
		return urlencode({key: value for key, value in query.items() if value is not None}, quote_via=quote)

	def get_code(self, site: str, user: str, **query) -> str:
		"""The code that Frappe's Allow gives *user* for the app of *site*, as the browser posts it."""
		response = self.send(APPROVE_PATH, query_string=self.get_sign_in_query(site, **query), user=user)
		self.assertEqual(response.status_code, 302, response.get_data(as_text=True))
		return parse_qs(urlsplit(response.headers["Location"]).query)["code"][0]

	def get_token(self, site: str, code: str, verifier: str | None = VERIFIER) -> Response:
		"""Frappe's token endpoint, as the app's server posts the code."""
		form = {
			"grant_type": "authorization_code",
			"code": code,
			"redirect_uri": REDIRECT_URI,
			"client_id": site,
		}
		return self.send(
			METHOD_PATH + GET_TOKEN, data={**form, "code_verifier": verifier} if verifier else form
		)

	def sign_in(self, site: str, user: str, scope: str = MEMBER_SCOPE) -> dict:
		"""The token answer that the app gets for *user* through Frappe's own Allow and token endpoints."""
		answer = read(self.get_token(site, self.get_code(site, user, scope=scope)))
		self.assertIn("access_token", answer)
		return answer

	def connect(
		self, site: frappe._dict, token: str, member_key=None, scheme="Bearer", **options
	) -> Response:
		return self.call(
			site.site,
			"connect",
			{"member_key": member_key or new_member_key()},
			key=site.key,
			headers={"Authorization": f"{scheme} {token}", **options.pop("headers", {})},
			**options,
		)


class TestSignature(ConnectedSitesTestCase):
	def setUp(self):
		super().setUp()
		self.site = make_connected_site(status=WAITING)

	def test_the_vector_of_the_interface_signs_byte_for_byte(self):
		self.assertEqual(hashlib.sha256(VECTOR_BODY).hexdigest(), VECTOR_BODY_SHA256)
		withdraw, connection = (
			METHOD_PATH + f"ibt_people.{name}" for name in ("withdraw_contact", "get_connection")
		)
		self.assertEqual(
			get_signature(TEST_KEY, VECTOR_TIME, VECTOR_NONCE, "POST", withdraw, "", VECTOR_BODY), VECTOR_POST
		)
		self.assertEqual(
			get_signature(TEST_KEY, VECTOR_TIME, VECTOR_NONCE, "GET", connection, "", b""), VECTOR_GET
		)

	def test_calls_signed_as_the_vector_pass_at_the_vectors_time(self):
		other = make_connected_site(host="_test-vector.example.com")
		headers = {"X-Ibt-Time": VECTOR_TIME, "X-Ibt-Nonce": VECTOR_NONCE, "Accept": "application/json"}

		with patch.object(connected_site_access, "time") as clock:
			clock.time.return_value = int(VECTOR_TIME)
			connection = self.send(
				METHOD_PATH + "ibt_people.get_connection",
				method="GET",
				headers={**headers, "X-Ibt-Site": self.site.name, "X-Ibt-Signature": VECTOR_GET},
			)
			withdrawal = self.send(
				METHOD_PATH + "ibt_people.withdraw_contact",
				headers={**headers, "X-Ibt-Site": other.name, "X-Ibt-Signature": VECTOR_POST},
				data=VECTOR_BODY,
				content_type="application/octet-stream",
			)

		self.assertEqual(self.get_message(connection)["status"], WAITING)
		self.assertRefused(withdrawal, InvalidCall)  # its signature is right, and its body has no reference

	def test_each_missing_header_is_refused(self):
		for part in ("Site", "Time", "Nonce", "Signature"):
			response = self.call(
				self.site.name, "get_connection", method="GET", headers={f"X-Ibt-{part}": ""}
			)
			self.assertRefused(response, SignatureRefused)

	def test_a_time_more_than_five_minutes_away_means_a_wrong_clock(self):
		"""It has an error of its own, because a new registration does not help the app there."""
		now = int(time.time())
		for moment in (now - 301, now + 301, 0, now * 1000):
			response = self.call(self.site.name, "get_connection", method="GET", moment=moment)
			self.assertRefused(response, WrongClock)
			self.assertEqual(get_messages(response), ["The clock of the app's server is wrong."])
		self.get_message(self.call(self.site.name, "get_connection", method="GET", moment=now - 290))

	def test_a_time_that_is_not_in_whole_seconds_is_refused(self):
		now = int(time.time())
		for moment in ("now", f"-{now}", f"{now}.5", "\u0661\u0667", "9" * 5000):
			response = self.call(self.site.name, "get_connection", method="GET", moment=moment)
			self.assertRefused(response, SignatureRefused)

	def test_a_wrong_key_an_unknown_site_and_an_added_query_are_refused(self):
		self.assertRefused(
			self.call(self.site.name, "get_connection", method="GET", key=WRONG_KEY), SignatureRefused
		)
		self.assertRefused(self.call("_test-no-such-site", "get_connection", method="GET"), UnknownSite)
		self.assertRefused(
			self.call(self.site.name, "get_connection", method="GET", query="x=1"), SignatureRefused
		)

	def test_the_site_header_is_the_exact_name(self):
		"""The database finds a name in any letter case, and each spelling would take the nonce again."""
		path = METHOD_PATH + "ibt_people.get_connection"
		headers = {**sign(self.site.name, TEST_KEY, "GET", path, b""), "Accept": "application/json"}

		for name in (self.site.name.upper(), self.site.name + " "):
			self.assertTrue(frappe.db.exists(SITE, name), name)
			response = self.send(path, method="GET", headers={**headers, "X-Ibt-Site": name})
			self.assertRefused(response, UnknownSite)
		self.get_message(self.send(path, method="GET", headers=headers))

	def test_a_nonce_is_taken_once(self):
		path = METHOD_PATH + "ibt_people.get_connection"
		headers = {**sign(self.site.name, TEST_KEY, "GET", path, b""), "Accept": "application/json"}

		self.get_message(self.send(path, method="GET", headers=headers))
		self.assertRefused(self.send(path, method="GET", headers=headers), SignatureRefused)

	def test_a_body_over_64_kb_or_not_a_json_object_is_refused(self):
		too_big = b'{"references":["' + b"x" * MAX_BODY + b'"]}'
		half_a_pair = rb'{"references":["\ud800"]}'
		for body in (too_big, b'["CONN-00042"]', b"not json", b"[" * 60000, half_a_pair):
			self.assertRefused(self.call(self.site.name, "get_contact_statuses", body=body), InvalidCall)

	def test_a_redis_outage_refuses_every_call(self):
		"""The raw Redis set raises while Redis is down, so a nonce never passes unchecked. The Error Log
		of the outage holds no key and no contact, also with the locals of developer_mode."""
		reference = new_reference()
		card = people_provider.receive_contact(make_contact(reference=reference))["name"]
		frappe.db.set_value(CARD, card, "connected_site", self.site.name)
		contact = make_contact(email="_test_connected_outage@example.com")
		set_key = frappe.cache.set

		def lose_the_nonce(name, *args, **kwargs):
			"""Frappe's rate limiter sets its own key first, and must not be what refuses the call here."""
			if "ibt_nonce:" in str(name):
				raise redis.exceptions.ConnectionError
			return set_key(name, *args, **kwargs)

		with (
			patch.dict(frappe.conf, {"developer_mode": 1}),
			patch.object(frappe.cache, "set", side_effect=lose_the_nonce),
		):
			withdrawal = self.call(self.site.name, "withdraw_contact", {"reference": reference})
			reply = self.call(self.site.name, "receive_contact", {"contact": contact})

		self.assertEqual((withdrawal.status_code, reply.status_code), (500, 500))
		self.assertEqual(frappe.db.get_value(CARD, card, "status"), NEW)
		self.assertFalse(frappe.db.exists(CARD, {"reference": contact["reference"]}))

		self.assertEqual(len(self.error_logs), 2)
		self.assertIn(f"site = '{self.site.name}'", self.error_logs[1])  # the log shows the locals
		for value in (TEST_KEY, contact["reference"], contact["email"]):
			self.assertNotIn(value, str(self.error_logs))
		self.error_logs.clear()


class TestRegisterSite(ConnectedSitesTestCase):
	def test_a_registration_is_a_public_client_with_the_ibt_scopes(self):
		answer = self.register()

		client = frappe.get_doc("OAuth Client", answer.site)
		self.assertEqual(client.scopes, f"{MEMBER_SCOPE} {CHURCH_SCOPE}")
		self.assertTrue(client.is_public_client())
		self.assertFalse(client.skip_authorization)
		self.assertEqual(
			(client.app_name, client.redirect_uris), ("Evangelizeit at evangelize.example.org", REDIRECT_URI)
		)

		site = frappe.get_doc(SITE, answer.site)
		self.assertEqual(
			(site.status, site.site_host, site.app_title),
			(REGISTERED, "evangelize.example.org", "Evangelizeit"),
		)
		self.assertEqual(get_decrypted_password(SITE, answer.site, "site_key"), answer.key)
		self.assertEqual(answer.interface, 1)

	def test_the_old_spelling_of_the_app_connects_under_the_new_one(self):
		answer = self.register(app="EvangelizeIT")

		self.assertEqual(frappe.db.get_value(SITE, answer.site, "app_title"), "Evangelizeit")
		self.assertEqual(
			frappe.db.get_value("OAuth Client", answer.site, "app_name"),
			"Evangelizeit at evangelize.example.org",
		)

	def test_the_patch_shows_the_new_spelling_of_the_app(self):
		site = make_connected_site()
		frappe.db.set_value(SITE, site.name, "app_title", "EvangelizeIT")
		frappe.db.set_value("OAuth Client", site.name, "app_name", "EvangelizeIT at _test-app.example.com")

		write_the_name_evangelizeit.execute()

		self.assertEqual(frappe.db.get_value(SITE, site.name, "app_title"), "Evangelizeit")
		self.assertEqual(
			frappe.db.get_value("OAuth Client", site.name, "app_name"),
			"Evangelizeit at _test-app.example.com",
		)

	def test_any_app_registers_with_a_name_that_cannot_look_like_an_address(self):
		"""The church office decides by the address, which stands behind the name everywhere."""
		longest = f"https://{'a' * 78}.example.org/evangelize"
		for index, (app, redirect_uri) in enumerate(
			(
				("A", REDIRECT_URI),
				("5 Loaves & 2 Fish", REDIRECT_URI),
				("Children's Help-Desk", REDIRECT_URI),
				("हिन्दी सेवा", REDIRECT_URI),
				("x" * 40, longest),
			)
		):
			# Each name from its own IP, so that the rate limit of 10 an hour does not answer first.
			site = self.register(redirect_uri, app, ip=f"{self.ip}-{index}").site
			title, host = frappe.db.get_value(SITE, site, ["app_title", "site_host"])
			self.assertEqual((title, host), (app, urlsplit(redirect_uri).hostname))
			self.assertEqual(frappe.db.get_value("OAuth Client", site, "app_name"), f"{app} at {host}")

		bad = (
			"",
			"x" * 41,
			*(first + "Church" for first in " -&'\u0301"),
			*(f"church{mark}org" for mark in ".:/@_<\n\u00a0\u202e\u2488\u3002"),
			"church&middotorg",  # Frappe's Allow screen prints the name as HTML: church·org
		)
		for index, app in enumerate(bad):
			body = {"app": app, "redirect_uri": REDIRECT_URI}
			response = self.send(REGISTER_PATH, json=body, ip=f"{self.ip}-bad-{index}")
			self.assertRefused(response, InvalidCall)

	def test_the_switch_is_checked(self):
		frappe.db.set_single_value(SETTINGS, "allow_connected_sites", 0)
		self.assertRefused(
			self.send(REGISTER_PATH, json={"app": "Evangelizeit", "redirect_uri": REDIRECT_URI}),
			ConnectedSitesOff,
		)

	def test_a_live_site_takes_only_an_https_address_of_a_host_name(self):
		bad = (
			"http://evangelize.example.org/evangelize",
			"https://192.0.2.10/evangelize",
			"https://localhost/evangelize",
			"https://evangelize.localhost/evangelize",
			"https://member@evangelize.example.org/evangelize",
			"https://evangelize.example.org:8443/evangelize",
			"https://evangelize.example.org/evangelize?next=1",
			"https://evangelize.example.org/evangelize#top",
			"https://evangelize.example.org/church%2Dconnected",
			"https://" + "a" * 79 + ".example.org/evangelize",
			"https://evangelize.example.org/" + "a" * 200,
			"evangelize.example.org/evangelize",
			"",
		)
		with patch.dict(frappe.conf, {"developer_mode": 0, "allow_tests": 0}):
			for index, redirect_uri in enumerate(bad):
				# Each address from its own IP, so that the rate limit of 10 an hour does not answer first.
				body = {"app": "Evangelizeit", "redirect_uri": redirect_uri}
				response = self.send(REGISTER_PATH, json=body, ip=f"{self.ip}-{index}")
				self.assertRefused(response, InvalidRedirect)
			self.register()
			# Frappe takes the tags out of a guest's form values first (is_whitelisted); the rule refuses them too.
			self.assertRaises(InvalidRedirect, get_redirect, "https://evangelize.example.org/<script>")

	def test_a_test_site_also_takes_http_a_port_and_a_local_host(self):
		answer = self.register("http://evangelizeit-s6.localhost:8000/evangelize/church-connected")
		self.assertEqual(frappe.db.get_value(SITE, answer.site, "site_host"), "evangelizeit-s6.localhost")

	def test_one_ip_meets_the_rate_limit_and_the_site_has_no_cap(self):
		for _attempt in range(10):
			self.register()
		# The refusal is Frappe's own, and in developer_mode Frappe writes an Error Log for it.
		with patch.dict(frappe.conf, {"developer_mode": 0}):
			self.assertRefused(
				self.send(REGISTER_PATH, json={"app": "Evangelizeit", "redirect_uri": REDIRECT_URI}),
				frappe.RateLimitExceededError,
			)
		self.register(ip=f"{self.ip}-other")

	def test_dynamic_client_registration_takes_no_ibt_scope_and_no_markup(self):
		clients = frappe.db.count("OAuth Client")
		for metadata in (
			{"client_name": "_Test Connected DCR App", "scope": "ibt.member"},
			{"client_name": "_Test Connected DCR App", "scope": "all IBT.Church"},
			{"client_name": "<img src=x onerror=alert(1)>"},
		):
			response = self.send(
				METHOD_PATH + "frappe.integrations.oauth2.register_client",
				json={
					"redirect_uris": ["https://app.example.org/callback"],
					"token_endpoint_auth_method": "none",
					**metadata,
				},
			)
			self.assertRefused(response, AppNotAllowed)
		self.assertEqual(frappe.db.count("OAuth Client"), clients)

	def test_only_a_registration_gives_an_app_the_ibt_scopes(self):
		client = frappe.get_doc(
			{
				"doctype": "OAuth Client",
				"app_name": "_Test Connected Look-alike",
				"scopes": "all \u0131bt.church",
				"redirect_uris": "https://app.example.org/callback",
				"default_redirect_uri": "https://app.example.org/callback",
			}
		)
		self.assertRaises(AppNotAllowed, client.insert, ignore_permissions=True)

		site = make_connected_site()
		frappe.get_doc("OAuth Client", site.name).save(ignore_permissions=True)
		renamed = frappe.get_doc("OAuth Client", site.name)
		renamed.app_name = "Evangelizeit <b>at</b> app.example.org"
		self.assertRaises(AppNotAllowed, renamed.save, ignore_permissions=True)

	def test_a_scope_counts_as_the_allow_screen_shows_it(self):
		"""The Allow screen shows _(scope.title()), so a look-alike scope reads as an ibt. scope."""
		for scopes in ("ibt.member", "IBT.Church", "all \u0131bt.member", "openid ibt.x"):
			self.assertTrue(has_ibt_scope(scopes), scopes)
		for scopes in (None, "", "all openid", "ibtmember", "x.ibt.member"):
			self.assertFalse(has_ibt_scope(scopes), scopes)


class TestFrappeSignIn(ConnectedSitesTestCase):
	"""Frappe's own Allow and token endpoints, as this Frappe version runs them for a registration."""

	def test_the_app_gets_a_token_with_the_pkce_verifier_and_no_secret(self):
		"""A public client authenticates with its id only; the code is used once."""
		site = self.register()
		code = self.get_code(site.site, self.member)
		answer = read(self.get_token(site.site, code))

		token = frappe.db.get_value(
			TOKEN, answer["access_token"], ["client", "user", "scopes", "status"], as_dict=True
		)
		self.assertEqual(
			token, {"client": site.site, "user": self.member, "scopes": MEMBER_SCOPE, "status": "Active"}
		)
		self.assertEqual(frappe.db.get_value(CODE, code, "validity"), "Invalid")

	def test_the_code_keeps_the_challenge_and_needs_its_verifier(self):
		"""save_authorization_code stores the challenge, validate_code checks S256 itself, and a code
		that comes without a verifier is deleted."""
		site = self.register()
		code = self.get_code(site.site, self.member)
		self.assertEqual(
			frappe.db.get_value(CODE, code, ["code_challenge", "code_challenge_method"]), (CHALLENGE, "s256")
		)

		self.assertEqual(
			read(self.get_token(site.site, code, verifier="_test-wrong-verifier-" + "x" * 30))["error"],
			"invalid_grant",
		)
		self.assertEqual(read(self.get_token(site.site, code, verifier=None))["error"], "invalid_grant")
		self.assertFalse(frappe.db.exists(CODE, code))

	def test_pkce_applies_only_when_the_sign_in_sent_a_challenge(self):
		"""PKCE is optional in Frappe. connect still needs the app's signature."""
		site = self.register()
		code = self.get_code(site.site, self.member, code_challenge=None, code_challenge_method=None)
		self.assertIn("access_token", read(self.get_token(site.site, code, verifier=None)))

	def test_a_login_allows_the_app_only_for_its_own_scopes_and_address(self):
		"""Frappe checks the exact redirect address and the scopes."""
		site = self.register()
		for query in (
			{"redirect_uri": REDIRECT_URI + "/other"},
			{"scope": "all"},
			{"scope": f"{MEMBER_SCOPE} openid"},
		):
			response = self.send(
				APPROVE_PATH, query_string=self.get_sign_in_query(site.site, **query), user=self.member
			)
			self.assertNotIn("Location", response.headers, query)
		self.assertFalse(frappe.db.exists(CODE, {"client": site.site}))


class TestConnect(ConnectedSitesTestCase):
	def test_an_approver_who_allows_ibt_church_approves_the_app(self):
		site = self.register()
		token = self.sign_in(site.site, self.approver, scope=f"{MEMBER_SCOPE} {CHURCH_SCOPE}")["access_token"]

		answer = self.get_message(self.connect(site, token))

		doc = frappe.get_doc(SITE, site.site)
		self.assertEqual(
			(doc.status, doc.approved_by, doc.requested_by), (APPROVED, self.approver, self.approver)
		)
		churches = [church["name"] for church in people_provider.get_churches()]
		self.assertEqual([row.church for row in doc.churches], churches)
		self.assertEqual(
			(answer["status"], [row["church"] for row in answer["churches"]]), (APPROVED, churches)
		)
		self.assertEqual(set(answer["member"]), {"church", "age_status", "leader_churches"})

	def test_a_sign_in_that_can_skip_the_allow_screen_approves_nothing(self):
		"""With Skip Authorization on, Frappe asks nobody again while a token of the app and user is Active."""
		scope = f"{MEMBER_SCOPE} {CHURCH_SCOPE}"
		skipping = self.register()
		self.sign_in(skipping.site, self.approver)
		with patch.object(connected_sites, "get_oauth_settings") as settings:
			settings.return_value = frappe._dict(skip_authorization="Auto")
			token = self.sign_in(skipping.site, self.approver, scope=scope)["access_token"]
			self.assertEqual(self.get_message(self.connect(skipping, token))["status"], WAITING)

		trusted = self.register()
		frappe.db.set_value("OAuth Client", trusted.site, "skip_authorization", 1)
		token = self.sign_in(trusted.site, self.approver, scope=scope)["access_token"]
		self.assertEqual(self.get_message(self.connect(trusted, token))["status"], WAITING)

	def test_a_member_makes_the_app_wait_and_gets_no_facts(self):
		site = self.register()
		token = self.sign_in(site.site, self.member, scope=f"{MEMBER_SCOPE} {CHURCH_SCOPE}")["access_token"]

		answer = self.get_message(self.connect(site, token))

		self.assertEqual((answer["status"], answer["churches"], answer["member"]), (WAITING, [], None))
		self.assertEqual(
			frappe.db.get_value(SITE, site.site, ["status", "requested_by"]), (WAITING, self.member)
		)
		self.assertTrue(frappe.db.exists(MEMBER, {"connected_site": site.site, "user": self.member}))

	def test_without_a_member_key_the_app_connects_and_nobody_is_linked(self):
		"""An app whose users never sign in at the church asks only the church office."""
		for user, status, churches in (
			(self.member, WAITING, []),
			(self.approver, APPROVED, [church["name"] for church in people_provider.get_churches()]),
		):
			site = self.register()
			for body in (b"{}", b'{"member_key": null}'):
				token = self.sign_in(site.site, user, scope=CHURCH_SCOPE)["access_token"]
				answer = self.get_message(self.connect(site, token, body=body))

				self.assertEqual((answer["status"], answer["member"]), (status, None))
				self.assertEqual([row["church"] for row in answer["churches"]], churches)
			self.assertFalse(frappe.db.exists(MEMBER, {"connected_site": site.site}))

	def test_a_member_key_that_is_not_valid_is_refused(self):
		site = self.register()
		for member_key in ("", "short", 5, [new_member_key()]):
			token = self.sign_in(site.site, self.approver, scope=CHURCH_SCOPE)["access_token"]
			body = json.dumps({"member_key": member_key}).encode()
			self.assertRefused(self.connect(site, token, body=body), InvalidCall)
		self.assertEqual(frappe.db.get_value(SITE, site.site, "status"), REGISTERED)

	def test_an_app_that_stopped_itself_waits_again(self):
		site = self.register()
		frappe.db.set_value(SITE, site.site, "status", STOPPED_BY_APP)
		self.get_message(self.connect(site, self.sign_in(site.site, self.member)["access_token"]))
		self.assertEqual(frappe.db.get_value(SITE, site.site, "status"), WAITING)

	def test_a_member_has_at_most_three_waiting_apps(self):
		for index in range(MAX_WAITING_PER_USER):
			waiting = make_connected_site(host=f"_test-waiting-{index}.example.com", status=WAITING)
			frappe.db.set_value(SITE, waiting.name, "requested_by", self.member)
		site = self.register()

		self.assertRefused(
			self.connect(site, self.sign_in(site.site, self.member)["access_token"]), TooManyWaiting
		)
		self.assertEqual(frappe.db.get_value(SITE, site.site, "status"), REGISTERED)

	def test_a_refused_or_stopped_app_cannot_connect_and_its_token_dies(self):
		for status, error in ((REFUSED, SiteRefused), (STOPPED, SiteStopped)):
			site = self.register()
			token = self.sign_in(site.site, self.member)["access_token"]
			frappe.db.set_value(SITE, site.site, "status", status)

			self.assertRefused(self.connect(site, token), error)
			self.assertEqual(frappe.db.get_value(TOKEN, token, "status"), "Revoked")

	def test_a_login_without_a_church_role_hears_that_it_cannot_connect(self):
		"""Frappe's own check of the roles would end the sign-in with a page of JSON."""
		self.assertNotIn("Church AI User", CONNECT_ROLES)
		for name, roles in (("no_role", ()), ("ai", ("Church AI User",))):
			user = ensure_user(f"_test_connected_{name}@example.com", name, roles=roles)
			site = self.register()
			token = self.sign_in(site.site, user)["access_token"]
			self.assertRefused(self.connect(site, token), NotInChurch)
			self.assertEqual(frappe.db.get_value(TOKEN, token, "status"), "Revoked")

	def test_inactive_deceased_and_administrator_logins_cannot_connect(self):
		inactive = ensure_user("_test_connected_inactive@example.com", "ConnectedInactive")
		person = make_person("_Test Connected", "Inactive", user=inactive)
		frappe.db.set_value("Cit Person", person.name, "membership_status", INACTIVE)
		deceased = ensure_user("_test_connected_deceased@example.com", "ConnectedDeceased")
		person = make_person("_Test Connected", "Deceased", user=deceased)
		frappe.db.set_value("Cit Person", person.name, "is_deceased", 1)

		for user in (inactive, deceased, "Administrator"):
			site = self.register()
			self.assertRefused(self.connect(site, self.sign_in(site.site, user)["access_token"]), NotInChurch)
			self.assertFalse(frappe.db.exists(MEMBER, {"connected_site": site.site}))

	def test_a_second_connect_replaces_the_member_key(self):
		site = self.register()
		first, second = new_member_key(), new_member_key()
		for key in (first, second):
			self.get_message(
				self.connect(site, self.sign_in(site.site, self.member)["access_token"], member_key=key)
			)

		self.assertEqual(
			frappe.db.get_all(MEMBER, filters={"connected_site": site.site}, pluck="member_key"), [second]
		)

	def test_every_token_of_the_app_and_member_is_revoked_also_when_a_later_check_fails(self):
		site = self.register()
		first, second = (self.sign_in(site.site, self.member)["access_token"] for _sign_in in range(2))
		other_user = self.sign_in(site.site, self.approver)["access_token"]

		self.assertRefused(self.connect(frappe._dict(site, key=WRONG_KEY), first), SignatureRefused)

		statuses = [frappe.db.get_value(TOKEN, token, "status") for token in (first, second, other_user)]
		self.assertEqual(statuses, ["Revoked", "Revoked", "Active"])
		self.assertFalse(frappe.db.exists(MEMBER, {"connected_site": site.site}))

	def test_connect_reads_an_octet_stream_body_with_the_scheme_word_in_any_case(self):
		"""oauthlib ignores a body that is not form data, and Frappe keeps it out of form_dict."""
		site = self.register()
		for scheme in ("Bearer", "bearer", "BEARER"):
			key = new_member_key()
			token = self.sign_in(site.site, self.member)["access_token"]
			self.get_message(self.connect(site, token, member_key=key, scheme=scheme))

			self.assertNotIn("member_key", self.form_dicts[-1])
			self.assertEqual(frappe.db.get_value(MEMBER, {"connected_site": site.site}, "member_key"), key)

	def test_connect_needs_a_live_token_of_the_app_that_signs(self):
		site, other = self.register(), self.register()
		self.assertRefused(
			self.connect(site, self.sign_in(other.site, self.member)["access_token"]), SignatureRefused
		)

		ai_token = insert_token(make_ai_client(), self.member)
		self.assertRefused(self.connect(site, ai_token), NotAConnectToken)

		dead = self.sign_in(site.site, self.member)["access_token"]
		frappe.db.set_value(TOKEN, dead, "status", "Revoked")
		self.assertRefused(self.connect(site, dead, user=self.member), NotAConnectToken)

		self.assertRefused(
			self.call(site.site, "connect", {"member_key": new_member_key()}, key=site.key, user=self.member),
			NotAConnectToken,
		)

	def test_a_member_who_only_handles_church_discipline_can_connect(self):
		user = ensure_user(
			"_test_connected_discipline@example.com", "ConnectedDiscipline", roles=("Church Discipline",)
		)
		site = self.register()

		answer = self.get_message(self.connect(site, self.sign_in(site.site, user)["access_token"]))

		self.assertEqual(answer["status"], WAITING)
		self.assertTrue(frappe.db.exists(MEMBER, {"connected_site": site.site, "user": user}))

	def test_the_app_gets_the_adult_age_and_texts_that_fit(self):
		site = make_connected_site(churches=(self.root,))
		frappe.db.set_single_value("Cit People Settings", "adult_age", 21)
		frappe.db.set_value("Cit Church", self.root, "church_name", "<Grace> " + "x" * 100)

		with patch.object(people_provider, "get_contact_line", return_value="<b> " + "y" * 200):
			answer = self.get_message(self.call(site.name, "get_connection", method="GET"))
		info = self.get_message(self.send(METHOD_PATH + "ibt_people.get_site_info", method="GET"))

		title = "Grace " + "x" * 74
		self.assertEqual((answer["title"], info["title"], self.register()["title"]), (title,) * 3)
		self.assertEqual(answer["adult_age"], 21)
		self.assertEqual(
			answer["churches"],
			[{"church": self.root, "title": title, "contact_line": "b " + "y" * 138, "is_public": True}],
		)

	def test_the_app_hears_which_churches_are_public(self):
		"""It shows its guests only these, and the contact line of no other one leaves this site."""
		site = make_connected_site(churches=(self.branch_a, self.root))
		for church, publish in ((self.root, 1), (self.branch_a, 0)):
			frappe.db.set_value("Cit Church", church, {"publish": publish, "phone": "+1 555 0142"})

		churches = self.get_message(self.call(site.name, "get_connection", method="GET"))["churches"]

		self.assertEqual(
			[(row["church"], row["is_public"], bool(row["contact_line"])) for row in churches],
			[(self.root, True, True), (self.branch_a, False, False)],
		)

	def test_a_church_that_took_another_one_in_is_named_once(self):
		"""A merge points the row of the church that went at the church that stayed."""
		site = make_connected_site(churches=(self.root, self.branch_a, self.branch_b))
		frappe.rename_doc("Cit Church", self.branch_b, self.branch_a, merge=True, rebuild_search=False)

		answer = self.get_message(self.call(site.name, "get_connection", method="GET"))

		self.assertEqual([row["church"] for row in answer["churches"]], [self.root, self.branch_a])

	def test_the_switch_off_refuses_connect(self):
		site = self.register()
		token = self.sign_in(site.site, self.member)["access_token"]
		frappe.db.set_single_value(SETTINGS, "allow_connected_sites", 0)
		self.assertRefused(self.connect(site, token), ConnectedSitesOff)


class TestTokenFence(ConnectedSitesTestCase):
	def test_an_ibt_token_can_only_post_connect(self):
		site = self.register()
		token = self.sign_in(site.site, self.member)["access_token"]
		for scheme in ("Bearer", "bearer", "BEARER"):
			headers = {"Authorization": f"{scheme} {token}", "Accept": "application/json"}
			for path, method, environ in (
				(LOGGED_USER, "GET", {}),
				("/api/v2/method/frappe.auth.get_logged_user", "GET", {}),
				("/api/resource/User", "GET", {}),
				("/", "POST", {"data": {"cmd": "frappe.client.get_list", "doctype": "User"}}),
				(CONNECT_PATH, "POST", {"query_string": "cmd=frappe.auth.get_logged_user"}),
				(CONNECT_PATH, "GET", {}),
				("/api/v2/method/ibt_people.connect", "POST", {}),
			):
				response = self.send(path, method=method, headers=headers, **environ)
				self.assertRefused(response, NotAConnectToken)

	def test_frappe_runs_a_cmd_field_before_the_api_path(self):
		"""So the fence refuses any cmd, also next to the connect path."""
		response = self.send(CONNECT_PATH, data={"cmd": "frappe.auth.get_logged_user"}, user=self.member)
		self.assertEqual(self.get_message(response), self.member)

	def test_an_ai_app_token_and_a_session_pass(self):
		token = insert_token(make_ai_client(), self.member)
		response = self.send(LOGGED_USER, method="GET", headers={"Authorization": f"Bearer {token}"})
		self.assertEqual(self.get_message(response), self.member)
		self.assertEqual(
			self.get_message(self.send(LOGGED_USER, method="GET", user=self.member)), self.member
		)

	def refresh(self, refresh_token: str, client: str, through_cmd: bool = False) -> Response:
		form = {"grant_type": "refresh_token", "refresh_token": refresh_token, "client_id": client}
		if through_cmd:
			return self.send("/", data={**form, "cmd": GET_TOKEN}, headers={"Accept": "application/json"})
		return self.send(METHOD_PATH + GET_TOKEN, data=form)

	def test_a_refresh_of_an_ibt_token_is_refused_into_any_app(self):
		site = self.register()
		answer = self.sign_in(site.site, self.member)
		for client in (site.site, make_dcr_client()):
			for through_cmd in (False, True):
				self.assertRefused(
					self.refresh(answer["refresh_token"], client, through_cmd), NotAConnectToken
				)

		self.assertEqual(frappe.db.count(TOKEN, {"user": self.member}), 1)

	def test_an_ibt_token_comes_only_from_the_code_exchange_of_a_registration(self):
		site, ai_client = make_connected_site(), make_ai_client()
		for client, grant_type in (
			(ai_client, "authorization_code"),
			(site.name, "refresh_token"),
			(site.name, None),
		):
			with form_dict(grant_type=grant_type):
				self.assertRaises(NotAConnectToken, insert_token, client, self.member, MEMBER_SCOPE)

		with form_dict(grant_type="authorization_code"):
			insert_token(site.name, self.member, MEMBER_SCOPE)


class TestReceiveContact(ConnectedSitesTestCase):
	def setUp(self):
		super().setUp()
		self.site = make_connected_site(churches=(self.root, self.branch_a))

	def receive(self, site=None, contact=None, **values) -> Response:
		contact = contact or make_contact(**{"church": self.root, **values})
		return self.call((site or self.site).name, "receive_contact", {"contact": contact})

	def test_an_approved_app_makes_a_card_that_names_it(self):
		contact = make_contact(
			church=self.branch_a, email="_test_connected_friend@example.com", phone="+1 555 0142"
		)

		answer = self.get_message(self.receive(contact=contact))

		self.assertEqual(answer["doctype"], CARD)
		card = frappe.get_doc(CARD, answer["name"])
		self.assertEqual(
			(card.reference, card.connected_site, card.church),
			(contact["reference"], self.site.name, self.branch_a),
		)

	def test_the_same_reference_gives_the_same_card(self):
		contact = make_contact(church=self.root)
		first, second = (self.get_message(self.receive(contact=contact))["name"] for _call in range(2))
		self.assertEqual(first, second)
		self.assertEqual(frappe.db.count(CARD, {"reference": contact["reference"]}), 1)

	def test_only_an_approved_app_sends_replies(self):
		for status, error in (
			(REGISTERED, SiteWaiting),
			(WAITING, SiteWaiting),
			(STOPPED, SiteStopped),
			(STOPPED_BY_APP, SiteStopped),
			(REFUSED, SiteRefused),
		):
			frappe.db.set_value(SITE, self.site.name, "status", status)
			self.assertRefused(self.receive(), error)

		frappe.db.set_value(SITE, self.site.name, "status", APPROVED)
		frappe.db.set_single_value(SETTINGS, "allow_connected_sites", 0)
		self.assertRefused(self.receive(), ConnectedSitesOff)

	def test_a_contact_that_breaks_a_rule_names_the_field_and_never_the_value(self):
		"""The rules are those of the people provider, so its own tests have each of them."""
		contact = make_contact(church=self.root)
		for bad, field in (
			({**contact, "phone": "_test call at noon"}, "phone"),
			({**contact, "church": "_test-no-such-church"}, "church"),
			({**contact, "consented_at": "_test yesterday"}, "consented_at"),
			({**contact, "consent_method": None}, "consent_method"),
			(["_test", "a", "list"], "contact"),
			(None, "contact"),
		):
			response = self.call(self.site.name, "receive_contact", {"contact": bad})
			self.assertRefused(response, ContactRefused)
			self.assertEqual(get_messages(response), [f"The field {field} is not valid."])
			self.assertNotIn("_test", response.get_data(as_text=True), field)

	def test_the_card_of_someone_under_the_adult_age_is_taken_with_the_notice(self):
		for is_adult, flag in ((False, 1), (0, 1), (True, 0), (1, 0), (None, 0)):
			name = self.get_message(self.receive(is_adult=is_adult))["name"]
			self.assertEqual(frappe.db.get_value(CARD, name, "under_adult_age"), flag, is_adult)

	def test_frappes_own_phone_and_email_rules_pass_a_good_contact(self):
		response = self.receive(email="_test_connected_good@example.com", phone="+1 (555) 014-2000", wants=[])
		self.assertEqual(
			frappe.db.get_value(CARD, self.get_message(response)["name"], "email"),
			"_test_connected_good@example.com",
		)

	def test_a_time_of_consent_is_kept_in_the_sites_time(self):
		for sent, kept in (
			("2026-10-20T10:00:00", datetime(2026, 10, 20, 10)),
			("2026-10-20 10:00:00.5", datetime(2026, 10, 20, 10, 0, 0, 500000)),
			("2026-10-20T10:00:00Z", people_provider.get_site_time("2026-10-20T10:00:00+00:00")),
		):
			name = self.get_message(self.receive(consented_at=sent))["name"]
			self.assertEqual(frappe.db.get_value(CARD, name, "consented_at"), kept)

	def test_a_line_break_after_a_phone_number_is_dropped(self):
		name = self.get_message(self.receive(phone="+1 555 0142\n"))["name"]
		self.assertEqual(frappe.db.get_value(CARD, name, "phone"), "+1 555 0142")

	def test_a_church_outside_the_app_is_refused(self):
		self.assertRefused(self.receive(church=self.branch_b), ChurchNotInConnection)

	def test_a_contact_without_a_church_goes_to_the_main_church_when_the_app_serves_it(self):
		name = self.get_message(self.receive(church=None))["name"]
		self.assertEqual(frappe.db.get_value(CARD, name, "church"), self.root)

		branch_only = make_connected_site(host="_test-branch-app.example.com", churches=(self.branch_a,))
		self.assertRefused(self.receive(site=branch_only, church=None), ChurchNotInConnection)

	def test_the_daily_cap_holds_but_a_retry_passes(self):
		frappe.db.set_value(SITE, self.site.name, "cards_per_day", 1)
		contact = make_contact(church=self.root)
		name = self.get_message(self.receive(contact=contact))["name"]

		self.assertRefused(self.receive(), DailyCapReached)
		self.assertEqual(self.get_message(self.receive(contact=contact))["name"], name)

	def test_a_withdrawn_card_still_counts_toward_the_daily_cap(self):
		frappe.db.set_value(SITE, self.site.name, "cards_per_day", 1)
		contact = make_contact(church=self.root)
		name = self.get_message(self.receive(contact=contact))["name"]
		self.get_message(self.call(self.site.name, "withdraw_contact", {"reference": contact["reference"]}))
		self.assertEqual(frappe.db.get_value(CARD, name, "status"), CARD_WITHDRAWN)

		self.assertRefused(self.receive(), DailyCapReached)

	def test_calls_at_once_share_the_daily_cap(self):
		"""A call that waited for the site's row does not see the card of the call before it, but Redis does."""
		frappe.db.set_value(SITE, self.site.name, "cards_per_day", 1)
		self.get_message(self.receive())

		with patch.object(frappe.db, "count", return_value=0):
			self.assertRefused(self.receive(), DailyCapReached)

	def test_the_cards_themselves_count_after_the_cache_was_cleared(self):
		frappe.db.set_value(SITE, self.site.name, "cards_per_day", 1)
		self.get_message(self.receive())
		frappe.cache.delete_keys("ibt_cards:")

		self.assertRefused(self.receive(), DailyCapReached)

	def test_a_reference_of_another_app_or_of_the_church_sites_own_form_is_refused(self):
		own_form = make_contact(church=self.root)
		people_provider.receive_contact(own_form)
		other_site = make_connected_site(host="_test-other-app.example.com", churches=(self.root,))
		other = make_contact(church=self.root)
		self.get_message(self.receive(site=other_site, contact=other))

		for contact in (own_form, other):
			response = self.receive(contact=contact)
			self.assertRefused(response, CardOfAnotherSite)
			self.assertEqual(response.status_code, 409)

	def test_two_calls_at_once_give_one_card(self):
		"""The second insert of a reference fails as unique; the card of the first call is the answer."""
		contact = make_contact(church=self.root)

		def insert_after_the_other_call(values: dict) -> None:
			card = frappe.get_doc(people_provider.get_card_values(values)).insert(ignore_permissions=True)
			frappe.db.set_value(CARD, card.name, "connected_site", self.site.name)
			frappe.throw("Reference must be unique", frappe.UniqueValidationError)

		with patch.object(people_provider, "receive_contact", side_effect=insert_after_the_other_call):
			response = self.receive(contact=contact)

		name = self.get_message(response)["name"]
		self.assertEqual(
			frappe.get_all(CARD, filters={"reference": contact["reference"]}, pluck="name"), [name]
		)
		self.assertEqual(get_messages(response), [])

	def test_a_provider_error_gives_the_fixed_text(self):
		contact = make_contact(church=self.root, phone="+1 555 0199")
		with patch.object(
			people_provider, "receive_contact", side_effect=frappe.ValidationError("+1 555 0199 is not valid")
		):
			response = self.receive(contact=contact)

		self.assertRefused(response, ContactRefused)
		self.assertEqual(get_messages(response), ["The church site did not take this reply."])
		self.assertNotIn("0199", response.get_data(as_text=True))

	def test_no_error_log_and_no_form_dict_holds_a_contact_also_in_developer_mode(self):
		"""Frappe reads a body that is sent as JSON or as a form into form_dict, and logs it when a call fails."""
		with patch.dict(frappe.conf, {"developer_mode": 1}):
			refused = self.receive(email="_test_connected_private@example.com", phone="_test 555")
			self.assertRefused(refused, ContactRefused)
			for sent_as in ("octet-stream", "json", "x-www-form-urlencoded"):
				contact = {"contact": make_contact(church=self.root)}
				options = {"content_type": f"application/{sent_as}"}
				self.get_message(self.call(self.site.name, "receive_contact", contact, **options))

		self.assertEqual(self.error_logs, [])
		for values in self.form_dicts:
			self.assertLessEqual(set(values), {"cmd"})


class TestStatusesAndWithdrawal(ConnectedSitesTestCase):
	def setUp(self):
		super().setUp()
		self.site = make_connected_site(churches=(self.root,))
		self.other_site = make_connected_site(host="_test-other-app.example.com", churches=(self.root,))
		self.reference, self.other_reference, self.local_reference = (new_reference() for _ in range(3))
		self.card = self.make_card(self.site, self.reference)
		self.other_card = self.make_card(self.other_site, self.other_reference)
		# An app on this site sent it, so it names no connected site.
		contact = make_contact(reference=self.local_reference)
		self.local_card = people_provider.receive_contact(contact)["name"]

	def make_card(self, site, reference: str) -> str:
		contact = make_contact(reference=reference, church=self.root)
		name = people_provider.receive_contact(contact)["name"]
		frappe.db.set_value(CARD, name, "connected_site", site.name)
		return name

	def get_statuses(self, references: list[str]) -> dict:
		body = {"references": references}
		return self.get_message(self.call(self.site.name, "get_contact_statuses", body))["statuses"]

	def withdraw(self, reference: str) -> Response:
		return self.call(self.site.name, "withdraw_contact", {"reference": reference})

	def test_the_app_hears_only_of_its_own_contacts(self):
		nobodys = new_reference()
		others = [self.other_reference, self.local_reference, self.other_reference.upper()]

		self.assertEqual(
			self.get_statuses([self.reference, *others, nobodys]),
			{self.reference: "waiting", nobodys: "unknown"},
		)

		for body in (
			{"references": []},
			{"references": [self.reference] * 101},
			{"references": self.reference},
			{"references": [self.card]},
			{"names": [self.card]},
			{},
		):
			self.assertRefused(self.call(self.site.name, "get_contact_statuses", body), InvalidCall)

	def test_a_withdrawal_empties_the_card_also_when_it_comes_twice(self):
		for _time in range(2):
			self.assertEqual(self.get_message(self.withdraw(self.reference)), {"withdrawn": True})

		self.assertEqual(
			frappe.db.get_value(CARD, self.card, ["status", "first_name", "connected_site"]),
			(CARD_WITHDRAWN, None, self.site.name),
		)
		self.assertEqual(self.get_statuses([self.reference]), {self.reference: "gone"})

	def test_the_contact_of_a_withdrawn_card_makes_no_second_one(self):
		self.get_message(self.withdraw(self.reference))
		contact = make_contact(reference=self.reference, church=self.root)

		answer = self.get_message(self.call(self.site.name, "receive_contact", {"contact": contact}))

		self.assertEqual(answer, {"doctype": CARD, "name": self.card})
		self.assertEqual(self.get_statuses([self.reference]), {self.reference: "gone"})

	def test_a_withdrawal_of_no_card_is_done_and_of_another_apps_card_is_refused(self):
		self.assertEqual(self.get_message(self.withdraw(new_reference())), {"withdrawn": True})

		for reference in (self.other_reference, self.local_reference):
			self.assertRefused(self.withdraw(reference), CardOfAnotherSite)
		for card in (self.other_card, self.local_card):
			self.assertEqual(frappe.db.get_value(CARD, card, "status"), NEW)

	def get_deleted_cards(self) -> set[str]:
		"""The references of the cards that staff deleted by hand and Frappe keeps in Deleted Documents."""
		copies = frappe.get_all("Deleted Document", {"deleted_doctype": CARD}, pluck="data")
		return {json.loads(copy)["reference"] for copy in copies}

	def test_a_withdrawal_reaches_only_the_copy_of_a_card_that_the_app_sent(self):
		"""The answer for the card of another app is the same as for a reference that was never here."""
		again = new_reference()
		for card in (self.card, self.other_card, self.local_card, self.make_card(self.site, again)):
			frappe.delete_doc(CARD, card)
		self.make_card(self.site, again)

		others = (self.other_reference, self.local_reference)
		for reference in (*others, new_reference(), self.reference, again):
			response = self.withdraw(reference)
			self.assertEqual(self.get_message(response), {"withdrawn": True})
			self.assertEqual(get_messages(response), [])
		people_provider.withdraw_contact(self.other_reference)

		self.assertEqual(self.get_deleted_cards() & {self.reference, again, *others}, set(others))

	def test_a_withdrawal_stops_the_church_news_of_a_card_that_staff_deleted(self):
		"""Only the app that sent the card can do that."""
		contact = make_contact(
			church=self.root, email="_test_connected_deleted@example.com", church_news=True
		)
		card = frappe.get_doc(CARD, people_provider.receive_contact(contact)["name"])
		card.db_set("connected_site", self.site.name)
		card.process()
		frappe.delete_doc(CARD, card.name)

		for site, is_allowed in ((self.other_site, True), (self.site, False)):
			body = {"reference": contact["reference"]}
			self.get_message(self.call(site.name, "withdraw_contact", body))
			self.assertEqual(allowed(card.person, EMAIL, CHURCH_NEWS), is_allowed)

	def test_a_number_that_frappe_gives_again_reaches_no_copy_of_another_app(self):
		"""The number of the last card goes to the next one, when staff deleted the last one by hand."""
		name = self.local_card
		before, own, after = self.local_reference, new_reference(), new_reference()
		frappe.delete_doc(CARD, name)

		self.assertEqual(self.make_card(self.site, own), name)
		self.get_message(self.withdraw(own))
		self.assertIn(before, self.get_deleted_cards())

		frappe.delete_doc(CARD, name)
		own = new_reference()
		self.assertEqual(self.make_card(self.site, own), name)
		frappe.delete_doc(CARD, name)
		contact = make_contact(reference=after)
		self.assertEqual(people_provider.receive_contact(contact)["name"], name)
		frappe.delete_doc(CARD, name)
		self.get_message(self.withdraw(own))
		self.assertEqual(self.get_deleted_cards() & {before, own, after}, {before, after})

	def test_an_app_that_was_never_approved_learns_nothing_about_a_reference(self):
		"""Any guest can register a site and sign calls with its key."""
		stranger = self.register()
		for reference in (self.reference, self.local_reference, new_reference()):
			for function, body in (
				("withdraw_contact", {"reference": reference}),
				("get_contact_statuses", {"references": [reference]}),
			):
				response = self.call(stranger.site, function, body, key=stranger.key)
				self.assertRefused(response, SiteWaiting)
		self.assertEqual(frappe.db.get_value(CARD, self.card, "status"), NEW)

	def test_a_withdrawal_without_a_reference_is_refused(self):
		for body in ({"name": self.card}, {"reference": self.card}, {"reference": None}, {}):
			self.assertRefused(self.call(self.site.name, "withdraw_contact", body), InvalidCall)
		self.assertEqual(frappe.db.get_value(CARD, self.card, "status"), NEW)

	def test_withdrawals_and_statuses_still_come_in_while_stopped_and_with_the_switch_off(self):
		frappe.db.set_value(SITE, self.site.name, "status", STOPPED)
		frappe.db.set_single_value(SETTINGS, "allow_connected_sites", 0)

		self.assertEqual(self.get_statuses([self.reference]), {self.reference: "waiting"})
		self.get_message(self.withdraw(self.reference))
		self.assertEqual(self.get_statuses([self.reference]), {self.reference: "gone"})


class TestMembers(ConnectedSitesTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.leader = ensure_user(LEADER, "ConnectedLeader", roles=("Church Manager",))
		make_person("_Test Connected", "Leader", church=cls.branch_a, user=cls.leader)

	def setUp(self):
		super().setUp()
		self.site = make_connected_site(churches=(self.root, self.branch_a))

	def link(self, user: str) -> str:
		key = new_member_key()
		make_member_link(self.site.name, user, key)
		return key

	def get_members(self, keys: list[str]) -> dict:
		return self.get_message(self.call(self.site.name, "get_members", {"member_keys": keys}))["members"]

	def test_a_leader_gets_the_churches_whose_replies_they_see(self):
		leader, member = self.link(self.leader), self.link(self.member)
		members = self.get_members([leader, member])

		self.assertEqual(
			members[leader], {"church": self.branch_a, "age_status": None, "leader_churches": [self.branch_a]}
		)
		self.assertEqual(members[member]["leader_churches"], [])

	def test_a_church_that_the_app_does_not_serve_is_not_given(self):
		outside = ensure_user(
			"_test_connected_outside@example.com", "ConnectedOutside", roles=("Church Manager",)
		)
		make_person("_Test Connected", "Outside", church=self.branch_b, user=outside)
		self.assertEqual(people_provider.get_leader_churches(outside), [self.branch_b])

		key = self.link(outside)
		facts = self.get_members([key])[key]
		self.assertEqual((facts["church"], facts["leader_churches"]), (None, []))

	def test_a_login_that_can_no_longer_connect_is_null(self):
		disabled = ensure_user("_test_connected_disabled@example.com", "ConnectedDisabled")
		no_role = ensure_user("_test_connected_no_role@example.com", "ConnectedNoRole", roles=())
		inactive = ensure_user("_test_connected_inactive@example.com", "ConnectedInactive")
		deceased = ensure_user("_test_connected_deceased@example.com", "ConnectedDeceased")
		keys = [self.link(user) for user in (disabled, no_role, inactive, deceased)]
		frappe.db.set_value("User", disabled, "enabled", 0)
		frappe.db.set_value(
			"Cit Person",
			make_person("_Test Connected", "Inactive", user=inactive).name,
			"membership_status",
			INACTIVE,
		)
		frappe.db.set_value(
			"Cit Person", make_person("_Test Connected", "Deceased", user=deceased).name, "is_deceased", 1
		)
		unknown = new_member_key()

		self.assertEqual(self.get_members([*keys, unknown]), dict.fromkeys([*keys, unknown]))

	def test_facts_need_an_approved_app_the_switch_and_a_valid_list(self):
		key = self.link(self.member)
		for body in (
			{"member_keys": []},
			{"member_keys": [new_member_key()] * 101},
			{"member_keys": ["short"]},
			{},
		):
			self.assertRefused(self.call(self.site.name, "get_members", body), InvalidCall)

		frappe.db.set_value(SITE, self.site.name, "status", WAITING)
		self.assertRefused(self.call(self.site.name, "get_members", {"member_keys": [key]}), SiteWaiting)
		frappe.db.set_value(SITE, self.site.name, "status", APPROVED)
		frappe.db.set_single_value(SETTINGS, "allow_connected_sites", 0)
		self.assertRefused(
			self.call(self.site.name, "get_members", {"member_keys": [key]}), ConnectedSitesOff
		)

	def test_an_unlink_deletes_the_row_for_good(self):
		key = self.link(self.member)
		self.assertEqual(
			self.get_message(self.call(self.site.name, "unlink_member", {"member_key": key})),
			{"unlinked": True},
		)
		self.assertEqual(
			self.get_message(self.call(self.site.name, "unlink_member", {"member_key": key})),
			{"unlinked": True},
		)

		self.assertFalse(frappe.db.exists(MEMBER, {"member_key": key}))
		self.assertFalse(
			frappe.db.exists("Deleted Document", {"deleted_doctype": MEMBER, "data": ("like", f"%{key}%")})
		)

	def test_a_disconnect_stops_the_app_but_keeps_the_churchs_own_decision(self):
		for status, after in (
			(APPROVED, STOPPED_BY_APP),
			(WAITING, STOPPED_BY_APP),
			(STOPPED, STOPPED),
			(REFUSED, REFUSED),
		):
			frappe.db.set_value(SITE, self.site.name, "status", status)
			self.assertEqual(self.get_message(self.call(self.site.name, "disconnect")), {"status": after})
			self.assertEqual(frappe.db.get_value(SITE, self.site.name, "status"), after)


class TestHooksOfEveryRequest(FrappeTestCase):
	def test_they_load_without_the_rest_of_churchit(self):
		"""A fault in the people provider, or in something that it imports, must not close the whole site."""
		module = connected_site_access.__name__
		self.assertIn(f"{module}.limit_connected_site_tokens", frappe.get_hooks("auth_hooks"))
		self.assertIn(f"{module}.refuse_framing_of_sign_in", frappe.get_hooks("after_request"))

		code = f"import sys, {module}; print(*(name for name in sys.modules if name.startswith('churchit')))"
		loaded = subprocess.run(
			[sys.executable, "-c", code], check=True, capture_output=True, text=True
		).stdout

		self.assertEqual(set(loaded.split()), {"churchit", "churchit.cit_people", module})


class TestFrameHeaders(ConnectedSitesTestCase):
	def test_no_other_site_frames_frappes_sign_in_page(self):
		site = self.register()
		query = self.get_sign_in_query(site.site)
		for path, method, user, environ in (
			(METHOD_PATH + AUTHORIZE, "GET", "Guest", {"query_string": query}),
			("/api/v2/method/" + AUTHORIZE, "GET", "Guest", {"query_string": query}),
			(f"/api/v2/method/{AUTHORIZE}/", "GET", self.member, {"query_string": query}),
			("/", "GET", "Guest", {"query_string": f"cmd={AUTHORIZE}&{query}"}),
			(METHOD_PATH + AUTHORIZE, "GET", self.member, {"query_string": query}),
			(APPROVE_PATH, "POST", self.member, {"query_string": query}),
		):
			response = self.send(path, method=method, user=user, **environ)
			self.assertEqual(response.headers.get("X-Frame-Options"), "DENY", path)
			self.assertEqual(response.headers.get("Content-Security-Policy"), "frame-ancestors 'none'", path)

	def test_other_pages_keep_their_own_headers(self):
		response = self.send(LOGGED_USER, method="GET", user=self.member)
		self.assertNotIn("X-Frame-Options", response.headers)
		self.assertNotIn("Content-Security-Policy", response.headers)


class TestNotices(ConnectedSitesTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.manager = ensure_user(
			"_test_connected_manager@example.com", "ConnectedManager", roles=("Church Manager",)
		)
		# With several churches a new login is held to the main church, and then approves nothing.
		clear_user_permissions_for_doctype("Cit Church", cls.manager)
		cls.branch_manager = make_branch_manager()

	def notices(self, user: str, site: str) -> list[str]:
		return frappe.get_all(
			"Notification Log",
			filters={"for_user": user, "document_type": SITE, "document_name": site},
			pluck="subject",
		)

	def emailed(self, site: str) -> list[str]:
		emails = frappe.get_all(
			"Email Queue", filters={"reference_doctype": SITE, "reference_name": site}, pluck="name"
		)
		return frappe.get_all("Email Queue Recipient", filters={"parent": ("in", emails)}, pluck="recipient")

	def ask(self, user: str, site: frappe._dict, scope: str = MEMBER_SCOPE) -> tuple[str, str, Response]:
		"""*user* signs in and the app connects: (token, member key, answer)."""
		token, member_key = self.sign_in(site.site, user, scope=scope)["access_token"], new_member_key()
		response = self.connect(site, token, member_key=member_key)
		self.get_message(response)
		return token, member_key, response

	def test_a_waiting_app_asks_each_approver_once_by_bell_and_email(self):
		site = self.register()

		self.ask(self.member, site)
		self.ask(self.branch_manager, site)

		subject = "Evangelizeit at evangelize.example.org asks to connect to your church site"
		recipients = self.emailed(site.site)
		for approver in (self.approver, self.manager):
			self.assertEqual(self.notices(approver, site.site), [subject], approver)
			self.assertEqual(recipients.count(approver), 1, approver)
		for other in (self.member, self.branch_manager):
			self.assertEqual(self.notices(other, site.site), [], other)
			self.assertNotIn(other, recipients)

	def test_the_signs_in_a_name_read_plain_in_the_notice_and_in_the_subject_of_the_email(self):
		"""The bell shows HTML, and a mail program shows the subject as it is."""
		site = self.register(app="Loaves & Children's Fish")

		self.ask(self.member, site)

		text = "Loaves & Children's Fish at evangelize.example.org asks to connect to your church site"
		self.assertEqual(self.notices(self.approver, site.site), [frappe.utils.escape_html(text)])
		email = frappe.db.get_value(
			"Email Queue", {"reference_doctype": SITE, "reference_name": site.site}, "message"
		)
		self.assertEqual(message_from_string(email, policy=policy.default)["Subject"], text)

	def test_an_approver_who_connects_the_app_tells_the_approvers_by_bell_only(self):
		site = self.register()

		self.ask(self.approver, site, scope=f"{MEMBER_SCOPE} {CHURCH_SCOPE}")
		self.ask(self.approver, site, scope=f"{MEMBER_SCOPE} {CHURCH_SCOPE}")

		self.assertEqual(
			self.notices(self.manager, site.site),
			[f"{self.approver} connected Evangelizeit at evangelize.example.org to your church site"],
		)
		self.assertEqual(self.emailed(site.site), [])

	def test_an_app_that_stops_itself_tells_the_approvers_only_when_it_was_approved(self):
		approved = make_connected_site()
		waiting = make_connected_site(host="_test-waiting.example.com", status=WAITING)

		for site in (approved, waiting):
			self.get_message(self.call(site.name, "disconnect"))

		self.assertEqual(
			self.notices(self.manager, approved.name),
			["Evangelizeit at _test-app.example.com stopped its connection"],
		)
		self.assertEqual(self.notices(self.manager, waiting.name), [])
		self.assertEqual(self.emailed(approved.name), [])

	def test_without_an_email_account_the_app_still_connects(self):
		site = self.register()

		def refuse_to_send(**kwargs) -> None:
			frappe.throw("Please set up an email account", frappe.OutgoingEmailError)

		with patch("frappe.sendmail", side_effect=refuse_to_send):
			token, member_key, response = self.ask(self.member, site)

		self.assertEqual(len(self.notices(self.approver, site.site)), 1)
		self.assertEqual(get_messages(response), [])
		log = "".join(self.error_logs)
		self.assertEqual(len(self.error_logs), 1)
		for secret in (token, site.key, member_key):
			self.assertNotIn(secret, log)
		self.error_logs.clear()

	def test_no_notice_or_email_holds_a_token_or_a_key(self):
		site = self.register()

		token, member_key, _response = self.ask(self.member, site)

		notices = frappe.get_all(
			"Notification Log",
			filters={"document_type": SITE, "document_name": site.site},
			fields=["subject", "email_content"],
		)
		emails = frappe.get_all(
			"Email Queue", filters={"reference_doctype": SITE, "reference_name": site.site}, pluck="message"
		)
		self.assertTrue(notices and emails)
		for secret in (token, site.key, member_key):
			self.assertNotIn(secret, f"{notices} {emails}")

	def test_the_ai_app_notice_skips_a_connected_site(self):
		def ai_notices(client: str) -> int:
			return frappe.db.count(
				"Notification Log",
				{"for_user": self.approver, "document_type": "OAuth Client", "document_name": client},
			)

		site, ai_client = self.register(), make_ai_client()

		self.sign_in(site.site, self.member)
		insert_token(ai_client, self.member)

		self.assertEqual((ai_notices(site.site), ai_notices(ai_client)), (0, 1))


class TestDailyCleanup(ConnectedSitesTestCase):
	def age(self, doctype: str, name: str, **ago) -> None:
		frappe.db.set_value(
			doctype, name, "creation", add_to_date(now_datetime(), **ago), update_modified=False
		)

	def test_the_job_runs_daily(self):
		self.assertIn(
			"churchit.cit_people.connected_sites.remove_unused_registrations",
			frappe.get_hooks("scheduler_events")["daily"],
		)

	def test_a_registration_that_no_member_signed_in_to_goes_after_a_day(self):
		old, fresh, disconnected = (self.register() for _index in range(3))
		self.get_message(self.call(disconnected.site, "disconnect", key=disconnected.key))
		waiting = make_connected_site(status=WAITING)
		stopped = make_connected_site(host="_test-stopped.example.com", status=STOPPED_BY_APP)
		frappe.db.set_value(SITE, stopped.name, "requested_by", self.member)
		token = self.sign_in(old.site, self.member)["access_token"]
		code = self.get_code(old.site, self.member)
		for name in (old.site, disconnected.site, waiting.name, stopped.name):
			self.age(SITE, name, days=-2)
		self.age(SITE, fresh.site, hours=-23)

		remove_unused_registrations()

		for doctype, name in (
			(SITE, old.site),
			("OAuth Client", old.site),
			(TOKEN, token),
			(CODE, code),
			(SITE, disconnected.site),
			("OAuth Client", disconnected.site),
		):
			self.assertFalse(frappe.db.exists(doctype, name), doctype)
		for name in (fresh.site, waiting.name, stopped.name):
			self.assertTrue(frappe.db.exists(SITE, name))
			self.assertTrue(frappe.db.exists("OAuth Client", name))

	def test_a_sign_in_that_no_app_finished_within_an_hour_ends(self):
		site = self.register()
		unused = self.sign_in(site.site, self.member)["access_token"]
		fresh = self.sign_in(site.site, self.member)["access_token"]
		ai_client = make_ai_client()
		# An ibt. scope in another app's token, as one stored before the rule that refuses it.
		of_another_app, of_an_ai_app = (insert_token(ai_client, self.member) for _index in range(2))
		frappe.db.set_value(TOKEN, of_another_app, "scopes", MEMBER_SCOPE)
		for name in (unused, of_another_app, of_an_ai_app):
			self.age(TOKEN, name, hours=-2)

		old_code = self.get_code(site.site, self.member)
		fresh_code = self.get_code(site.site, self.member)
		code_of_an_ai_app = frappe.generate_hash()
		frappe.get_doc(
			{
				"doctype": CODE,
				"client": ai_client,
				"user": self.member,
				"authorization_code": code_of_an_ai_app,
			}
		).insert(ignore_permissions=True)
		for name in (old_code, code_of_an_ai_app):
			self.age(CODE, name, hours=-2)

		remove_unused_registrations()

		statuses = [
			frappe.db.get_value(TOKEN, name, "status")
			for name in (unused, of_another_app, fresh, of_an_ai_app)
		]
		self.assertEqual(statuses, ["Revoked", "Revoked", "Active", "Active"])
		self.assertFalse(frappe.db.exists(CODE, old_code))
		self.assertTrue(frappe.db.exists(CODE, fresh_code))
		self.assertTrue(frappe.db.exists(CODE, code_of_an_ai_app))


class TestSwitchPatch(RollbackEachTest):
	def get_switch(self) -> str | None:
		return frappe.db.get_singles_dict(SETTINGS).get("allow_connected_sites")

	def test_the_patch_turns_connections_on_once(self):
		frappe.db.delete("Singles", {"doctype": SETTINGS, "field": "allow_connected_sites"})
		allow_connected_sites()
		self.assertEqual(cint(self.get_switch()), 1)

		frappe.db.set_single_value(SETTINGS, "allow_connected_sites", 0)
		allow_connected_sites()
		self.assertEqual(cint(self.get_switch()), 0)
