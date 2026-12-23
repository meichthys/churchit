from collections import Counter, defaultdict

import frappe
from frappe import N_, _
from frappe.model.document import Document
from frappe.query_builder.functions import Coalesce, Sum
from frappe.utils import (
	add_to_date,
	cint,
	cstr,
	date_diff,
	flt,
	fmt_money,
	format_date,
	format_datetime,
	format_time,
	get_datetime,
	get_url,
	now_datetime,
	today,
)
from frappe.utils.verified_command import get_signed_params

from churchit.church_scope import (
	church_filters,
	refuse_another_churches_parent,
	session_church,
	session_person,
)
from churchit.cit_communications.consent import closed_values, people_with_email
from churchit.cit_communications.doctype.cit_communication_consent.cit_communication_consent import EMAIL, SMS
from churchit.cit_communications.doctype.cit_communication_purpose.cit_communication_purpose import (
	EVENT_REGISTRATIONS,
)
from churchit.cit_communications.sending import can_send_texts, send
from churchit.cit_finances.doctype.cit_collection.cit_collection import add_single_donation
from churchit.cit_finances.doctype.cit_giving_settings.cit_giving_settings import get_currency
from churchit.cit_finances.doctype.cit_online_donation.cit_online_donation import PAID_STATUSES
from churchit.cit_finances.payments import PAYMENT_RECORDERS, is_charge_confirmed, notify_finance
from churchit.cit_foundations.doctype.cit_church.cit_church import church_name
from churchit.cit_ministries.attendance import record_many, remove
from churchit.cit_ministries.doctype.cit_event.cit_event import TIME_FORMAT
from churchit.cit_ministries.doctype.cit_ministry_team_assignment.cit_ministry_team_assignment import (
	can_send_email,
)
from churchit.cit_ministries.sign_up_amounts import get_amount_due, get_discount
from churchit.cit_people.derived import warn_if_after_death
from churchit.cit_people.matching import find_or_add_person
from churchit.cit_people.member_access import is_member_only, is_portal_member
from churchit.cit_people.message_readers import get_message_emails, get_protected_children
from churchit.contacts import format_phone_number
from churchit.ics import make_calendar, make_event
from churchit.portal.realtime import notify, notify_person
from churchit.questions import get_questions, validate_answers
from churchit.utils import resolve_link_titles
from churchit.www.calendar import _format_address

SIGNED_UP = "Signed-Up"
PENDING, CONFIRMED, WAITLISTED, CANCELLED = "Pending", "Confirmed", "Waitlisted", "Cancelled"
# Only code sets these (`flags.set_by_code`); validate puts back what a browser sent.
PROTECTED_FIELDS = ("status", "hold_expires_on", "approved_by", "amount_paid", "payment_status")
WINDOW_FIELDS = ("sign_ups_open_on", "sign_ups_close_on")
# The Person source of the people a sign-up adds.
SIGN_UP_SOURCE = "Sign-Up"
HOLD_HOURS = 24
SIGN_UP_APPROVERS = {"Church Manager", "System Manager", "Church People Editor"}
DATE_FORMAT = "EEEE, MMMM d, yyyy"
REMINDER_TEMPLATE = "Sign-Up Reminder"
REMINDER_TEXT = N_("Reminder: {{ event_name }} on {{ date }}{% if time %} at {{ time }}{% endif %}.")
# One send key per channel, so a text still goes to a person the email reached.
REMINDER_KEYS = {EMAIL: "reminder", SMS: "reminder-text"}
CONFIRMATION_TEMPLATE = "Sign-Up Confirmation"
UNPAID, PAID, REFUND_DUE, REFUNDED = "Unpaid", "Paid", "Refund Due", "Refunded"
# A sign-up in one of these takes no more payment.
PAYMENT_DONE = (PAID, REFUND_DUE, REFUNDED)
PAYMENT_DUE_TEMPLATE = "Sign-Up Payment Due"
PAY_METHOD = "churchit.www.register.pay"
EVENT_FIELDS = (
	"name",
	"event_name",
	"title",
	"start_date",
	"start_time",
	"end_date",
	"end_time",
	"all_day",
	"address",
	"description",
	"meeting_url",
	"modified",
)


class CitEventSignUp(Document):
	def validate(self):
		self.refuse_changing_cancelled()
		self.refuse_closed_event()
		self.phone = format_phone_number(self.phone)
		self.set_person()
		self.restore_protected_fields()
		self.set_attendees()
		self.refuse_people_signed_up()
		self.set_item_quantities_needed()
		self.set_attendee_answers()
		self.set_amounts()
		self.reserve_seats()
		self.warn_about_the_deceased()

	def warn_about_the_deceased(self):
		"""Warn about each person added after their recorded death. A guest has no person yet."""
		before = self.get_doc_before_save()
		people_before = {row.person for row in before.attendees} if before else set()
		start_date = frappe.db.get_value("Cit Event", self.event, "start_date")
		people = {row.person for row in self.attendees if row.person not in people_before}
		if not before:
			people.add(self.person)
		for person in people:
			warn_if_after_death(person, start_date, _("sign-up"))

	def refuse_changing_cancelled(self):
		"""A member makes a new sign-up instead of changing a cancelled one."""
		if self.flags.set_by_code or not is_portal_member():
			return
		before = self.get_doc_before_save()
		if before and before.status == CANCELLED:
			frappe.throw(_("This sign-up is cancelled, so it cannot change. Make a new sign-up instead."))

	def refuse_closed_event(self):
		# A change made by code, such as a member cancelling after sign-ups close, is not refused.
		if self.flags.set_by_code:
			return
		if not frappe.db.get_value("Cit Event", self.event, "allow_sign_ups"):
			frappe.throw(_("Sign ups are not enabled for this event."))

		if frappe.session.user == "Guest" or is_portal_member():
			if not is_open_for_sign_up(self.event):
				frappe.throw(_("This event is not open for you to sign up."), frappe.PermissionError)
		else:
			refuse_another_churches_parent(
				self,
				"event",
				_("{0} belongs to another church, so only that church can sign people up for it."),
			)

	def set_person(self):
		if self.flags.set_by_code:
			return  # code changes the status of anyone's sign-up, never whose sign-up it is
		if is_portal_member():
			# Force person from the linked Person record to prevent tampering
			person_name = session_person()
			if not person_name:
				frappe.throw(_("No Person record is linked to your account."))
			self.person = person_name
		elif frappe.session.user == "Guest":
			# A guest never names the person: link_registrant finds or adds them after the commit.
			if self.is_new():
				self.person = None
		elif self.person and not self.flags.ignore_permissions:
			# `person` is a plain Link, which user permissions never measure against its church.
			frappe.has_permission("Cit Person", doc=self.person, throw=True)

		if not self.person and not (self.registrant_name and self.email):
			frappe.throw(_("A sign-up with no Person needs the registrant's name and email."))

	def restore_protected_fields(self):
		"""Put back the stored status, payment and approval fields unless code set them (`flags.set_by_code`)."""
		if self.flags.set_by_code:
			return
		before = self.get_doc_before_save()
		for fieldname in PROTECTED_FIELDS:
			self.set(fieldname, before.get(fieldname) if before else self.meta.get_field(fieldname).default)

	def set_attendees(self):
		"""Keep the registrant's attendee row while Attending is ticked, and check each row's selection."""
		before = self.get_doc_before_save()
		registrant = next((row for row in self.attendees if self.is_registrant_row(row)), None)
		if not registrant and before:
			# Staff changed the person or fixed the typed name: the old registrant row is this one.
			registrant = next((row for row in self.attendees if before.is_registrant_row(row)), None)
		if registrant and not self.attending:
			self.remove(registrant)
		elif self.attending:
			registrant = registrant or self.append("attendees", {})
			registrant.person = self.person
			if not self.person:
				registrant.attendee_name = self.registrant_name

		# church-scope: the selections of the event this sign-up is for
		selections = frappe.get_all(
			"Cit Event Sign-Up Selection",
			filters={"parent": self.event, "parenttype": "Cit Event"},
			pluck="selection",
		)
		saved = {row.name: get_attendee_key(row) for row in before.attendees} if before else {}
		for row in self.attendees:
			# A saved row was checked then. A member cannot read every household Person, and a cancel
			# still works after the event's selections changed.
			if saved.get(row.name) == get_attendee_key(row):
				continue
			self.set_attendee_name(row)
			if (row.selection or selections) and row.selection not in selections:
				frappe.throw(_("Row {0}: choose one of this event's selections.").format(row.idx))

	def is_registrant_row(self, row) -> bool:
		"""The attendee row of the registrant: their Person, or a guest's name before a Person is linked."""
		if self.person and row.person == self.person:
			return True
		return not row.person and bool(self.registrant_name) and row.attendee_name == self.registrant_name

	def set_attendee_name(self, row):
		if row.person:
			# `person` is a plain Link, which user permissions never measure against its church.
			if not self.flags.ignore_permissions:
				frappe.has_permission("Cit Person", doc=row.person, throw=True)
			row.attendee_name = frappe.db.get_value("Cit Person", row.person, "full_name")
		if not row.attendee_name:
			frappe.throw(_("Row {0}: give the attendee's name.").format(row.idx))

	def get_attendee_people(self) -> set[str]:
		return {row.person for row in self.attendees if row.person}

	def refuse_people_signed_up(self, for_update: bool = False):
		# Checked once `person` is settled: the portal form sends none of its own. A guest has no person yet.
		if self.status == CANCELLED:
			return  # it holds no seat, so the person may have signed up again
		people = [row.person for row in self.attendees if row.person]
		if len(people) != len(set(people)):
			frappe.throw(_("Each person can be on a sign-up only once."))

		taken = self.get_people_signed_up({self.person, *people} - {None, ""}, for_update)
		if self.person in taken:
			frappe.throw(_("This person has already signed up for this event."))
		if taken:
			names = ", ".join(row.attendee_name for row in self.attendees if row.person in taken)
			frappe.throw(_("Already signed up for this event: {0}.").format(names))

	def get_people_signed_up(self, people: set[str], for_update: bool = False) -> set[str]:
		"""Those of *people* on another sign-up of this event that is not Cancelled, as its registrant or an attendee.

		*for_update* makes it a locking read, for a check under the Event row lock.
		"""
		if not people:
			return set()

		SignUp = frappe.qb.DocType("Cit Event Sign-Up")
		Attendee = frappe.qb.DocType("Cit Event Sign-Up Attendee")
		# church-scope: the sign-ups of one event, read to refuse a second one and never shown
		others = (
			(SignUp.event == self.event)
			& (SignUp.name != (self.name or ""))
			& (Coalesce(SignUp.status, "") != CANCELLED)
		)
		registrants = frappe.qb.from_(SignUp).select(SignUp.person).where(others & SignUp.person.isin(people))
		attendees = (
			frappe.qb.from_(Attendee)
			.join(SignUp)
			.on(SignUp.name == Attendee.parent)
			.select(Attendee.person)
			.where(others & (Attendee.parenttype == "Cit Event Sign-Up") & Attendee.person.isin(people))
		)
		if for_update:
			registrants, attendees = registrants.for_update(), attendees.for_update()
		return set(registrants.run(pluck=True)) | set(attendees.run(pluck=True))

	def set_item_quantities_needed(self):
		"""Mirror each item's event-level quantity_needed and price onto the sign-up row for display."""
		for row in self.table_iprj:
			if cint(row.my_quantity) < 0:
				frappe.throw(_("Row {0}: the quantity cannot be below 0.").format(row.idx))

			event_row = (
				frappe.db.get_value(
					"Cit Event Sign-Up Item",
					{"parent": self.event, "parenttype": "Cit Event", "item": row.item},
					["quantity_needed", "price"],
					as_dict=True,
				)
				or frappe._dict()
			)
			row.quantity_needed = event_row.quantity_needed or 0
			row.price = event_row.price or 0

	def set_attendee_answers(self):
		"""Check each attendee's answers to the event's Question Set and keep them in `answers`.

		Each answer names its attendee row in `attendee`; one with none is the registrant's, as /register sends
		it. An attendee row and answers as saved are not checked again, so a later change to the set does not
		refuse an old sign-up. The answers of a removed attendee row go with it.
		"""
		if self.flags.set_by_code:
			return  # code changes the status, never the answers

		for row in self.attendees:
			row.name = row.name or frappe.generate_hash(length=10)
		registrant = next((row.name for row in self.attendees if self.is_registrant_row(row)), None)
		sent = get_answers_by_attendee(self.answers, registrant)
		before = self.get_doc_before_save()
		saved = get_answers_by_attendee(before.answers) if before else {}
		saved_attendees = {row.name: get_attendee_key(row) for row in before.attendees} if before else {}
		if set(sent) - {row.name for row in self.attendees} - set(saved_attendees):
			frappe.throw(_("An answer names nobody who attends on this sign-up."))

		question_set = frappe.db.get_value("Cit Event", self.event, "question_set")
		answers = []
		for attendee in self.attendees:
			given = sent.get(attendee.name, {})
			is_unchanged = saved_attendees.get(attendee.name) == get_attendee_key(attendee)
			if is_unchanged and given == saved.get(attendee.name, {}):
				# The rows as saved, not as sent: a sent row can repeat a question with another answer or label.
				answers += [
					{field: row.get(field) for field in ("name", "attendee", "question", "label", "answer")}
					for row in before.answers
					if row.attendee == attendee.name
				]
			else:
				answers += get_attendee_answer_rows(question_set, attendee.name, given)
		self.set("answers", answers)

	def set_amounts(self):
		"""Work out `discount` and `amount_due` on the server, whatever the browser sent."""
		self.discount = get_discount(self)
		self.amount_due = get_amount_due(self)
		if not self.payment_status and self.amount_to_pay:
			self.payment_status = UNPAID
		elif self.payment_status == UNPAID and not self.amount_to_pay:
			self.payment_status = None

	def reserve_seats(self):
		"""Give a new, promoted or moved sign-up, or one with more attendees, its status: Confirmed, Pending or Waitlisted."""
		if not self.is_claiming_seats():
			return

		limits = get_seat_limits(self.event)
		# Again under the lock: the plain read in validate can miss a sign-up committed meanwhile.
		self.refuse_people_signed_up(for_update=True)
		if not (self.is_new() or self.flags.promote):
			self.check_growth(limits)
		if smaller := self.get_full_capacity(limits, Counter()):
			frappe.throw(_("There are more attendees than seats in {0}.").format(smaller))
		if problem := self.get_item_problem():
			frappe.throw(problem)

		if not self.get_full_capacity(limits, get_seats_taken(self.event, self.name)):
			self.hold_seats(limits.sign_up_requires_approval)
		elif self.is_new() or self.status == WAITLISTED or self.has_value_changed("event"):
			self.status, self.hold_expires_on = WAITLISTED, None
		else:
			frappe.throw(_("There are not enough free seats for the added attendees."))

	def is_claiming_seats(self) -> bool:
		"""New, promoted, moved to another event, or a Confirmed or Pending sign-up that asks for more."""
		if self.is_new() or self.flags.promote:
			return True
		if self.status != CANCELLED and self.has_value_changed("event"):
			return True  # it claims the other event's seats, as a new sign-up does
		if self.status not in (CONFIRMED, PENDING):
			return False
		held = self.get_doc_before_save().get_claims()
		return any(count > held[key] for key, count in self.get_claims().items())

	def get_claims(self) -> Counter:
		"""The seats this sign-up takes, in all and by selection, and the quantity of each item it brings."""
		claims = Counter(("selection", row.selection) for row in self.attendees)
		claims["seats"] = len(self.attendees)
		for row in self.table_iprj:
			claims["item", row.item] += cint(row.my_quantity)
		return claims

	def get_full_capacity(self, limits: frappe._dict, taken: Counter) -> str | None:
		"""The event or selection whose capacity this sign-up's attendees would pass on top of *taken*."""
		claims = self.get_claims()
		if limits.capacity and taken["seats"] + claims["seats"] > limits.capacity:
			return limits.event_name
		for selection, capacity in limits.selections.items():
			if capacity and taken["selection", selection] + claims["selection", selection] > capacity:
				return selection
		return None

	def get_item_problem(self) -> str | None:
		"""Why this sign-up brings more of a limited item than the other sign-ups leave, or None."""
		# church-scope: the items of the event this sign-up is for
		limited = frappe.get_all(
			"Cit Event Sign-Up Item",
			filters={"parent": self.event, "parenttype": "Cit Event", "is_limited": 1},
			fields=["item", "quantity_needed"],
		)
		if not limited:
			return None

		totals = get_item_totals(self.event, self.name, for_update=True)
		claims = self.get_claims()
		for row in limited:
			left = max(cint(row.quantity_needed) - totals[row.item]["quantity_signed_up"], 0)
			if claims["item", row.item] > left:
				return _("Only {0} more of {1} can be signed up for.").format(left, row.item)
		return None

	def check_growth(self, limits: frappe._dict):
		"""On an event that needs approval, a sign-up that grows or moves waits for approval again.
		A paid one cannot grow or move when it would need more pay, a new approval or another event's fund.
		"""
		needs_more = (
			limits.sign_up_requires_approval
			or self.has_value_changed("event")
			or flt(self.amount_due) > flt(self.amount_paid)
		)
		if flt(self.amount_paid) and needs_more:
			frappe.throw(
				_("This sign-up is paid, so it cannot change like this. Make a new sign-up instead.")
			)
		if limits.sign_up_requires_approval:
			self.approved_by = None

	def hold_seats(self, requires_approval: bool):
		"""Confirm the seats, or hold them while the sign-up waits for approval or for an online payment.

		When the payment church takes no payment online, the seats are confirmed and the amount stays Unpaid
		until staff record the payment: a hold could only expire and cancel the sign-up.
		"""
		# A held sign-up that grows keeps its hold, so an edit cannot extend it.
		hold, self.hold_expires_on = self.hold_expires_on, None
		if requires_approval and not self.approved_by:
			self.status = PENDING
		elif flt(self.amount_due) > flt(self.amount_paid) and self.has_online_payment:
			self.status = PENDING
			self.hold_expires_on = hold or add_to_date(now_datetime(), hours=HOLD_HOURS)
		else:
			self.status = CONFIRMED

	def before_save(self):
		self.set_title()
		self.sync_attendance()

	def set_title(self):
		event_label = frappe.db.get_value("Cit Event", self.event, "event_name") if self.event else ""
		person_label = (
			frappe.db.get_value("Cit Person", self.person, "full_name")
			if self.person
			else self.registrant_name
		)
		parts = [event_label or "", person_label or ""]
		self.title = " - ".join(p for p in parts if p)

	def sync_attendance(self):
		"""Each attendee Person has a Signed-Up attendance row while the sign-up is Confirmed."""
		attending = self.get_attendee_people() if self.status == CONFIRMED else set()
		record_many(self.event, dict.fromkeys(attending, SIGNED_UP))

		# Only a Confirmed sign-up has rows: a Cancelled one's people may be on a later sign-up.
		before = self.get_doc_before_save()
		if before and before.status == CONFIRMED:
			kept = attending if before.event == self.event else set()
			before.remove_attendance(before.get_attendee_people() - kept)

	def after_insert(self):
		if not self.person:
			frappe.enqueue(link_registrant, enqueue_after_commit=True, sign_up=self.name)

	def on_update(self):
		self.send_confirmation()
		self.send_payment_request()
		self.notify_portal()

	def notify_portal(self):
		"""Tell the open member app tabs of the owner and each person on a new sign-up or a changed status."""
		before = self.get_doc_before_save()
		if before and before.status == self.status:
			return

		notify(self.owner, "sign-ups", self.name)
		for person in {self.person, *self.get_attendee_people()}:
			notify_person(person, "sign-ups", self.name)
			notify_person(person, "attendance", self.event)

	def send_registrant_email(
		self, template: str, attachments: list | None = None, context: dict | None = None
	) -> None:
		"""Email the registrant an answer to their own request, from the Email Template *template*.

		It goes to `registrant_emails` with no consent check: the registrant asked for it, and a new guest
		Visitor has no consent yet. With no outgoing email account, or when the church deleted the template,
		nothing is sent. A failure is logged and never undoes the sign-up.
		"""
		recipients = self.registrant_emails
		if not (recipients and can_send_email() and frappe.db.exists("Email Template", template)):
			return

		context = {**self.get_email_context(), **(context or {})}
		try:
			email = frappe.get_doc("Email Template", template).get_formatted_email(context)
			frappe.sendmail(
				recipients=recipients,
				subject=email["subject"],
				message=email["message"],
				attachments=attachments,
				reference_doctype=self.doctype,
				reference_name=self.name,
			)
		except Exception:
			frappe.log_error(
				_("Could not email the registrant of {0}").format(self.name),
				reference_doctype=self.doctype,
				reference_name=self.name,
			)

	@property
	def registrant_emails(self) -> list[str]:
		"""Where the registrant's emails go: their Person's (`get_message_emails`), never an `email` someone typed.

		While there is no Person it is the sign-up's email. One that is closed, because a child with an active
		Pickup Restriction holds it, gives way to where that child's emails go.
		"""
		if self.person:
			people = [self.person]
		elif not closed_values([self.email], EMAIL):
			return [self.email] if self.email else []
		else:
			people = list(get_protected_children(people_with_email(self.email)))
		return list(dict.fromkeys(email for found in get_message_emails(people).values() for email in found))

	def get_email_context(self) -> dict:
		"""What a registrant email names: the registrant's first name, the event, its date and time, who attends,
		the amount still to pay, and the link to the sign-up.
		"""
		event = frappe.db.get_value(
			"Cit Event", self.event, ["event_name", "start_date", "start_time", "all_day"], as_dict=True
		)
		first_name = self.person and frappe.db.get_value("Cit Person", self.person, "first_name")
		has_time = event.start_time and not event.all_day
		currency = get_currency()
		return {
			"doc": self,
			"first_name": first_name or (self.registrant_name or "").split(" ")[0] or _("Friend"),
			"event_name": event.event_name,
			"date": format_date(event.start_date, DATE_FORMAT),
			"time": format_time(event.start_time, TIME_FORMAT) if has_time else "",
			"church_name": church_name(self) or "",
			"attendees": [row.attendee_name for row in self.attendees],
			"amount_due": fmt_money(self.amount_to_pay, currency=currency) if self.amount_to_pay else "",
			"sign_up_link": self.sign_up_link,
		}

	@property
	def sign_up_link(self) -> str:
		"""The portal page where the registrant sees this sign-up, when their Person's login may read it.

		The member app offers Cancel there only to a login that may change the sign-up
		(`member_sign_ups.get_sign_up_summary`).
		"""
		user = self.person and frappe.db.get_value("Cit Person", self.person, "user")
		if not (user and frappe.has_permission(self.doctype, "read", doc=self, user=user)):
			return ""
		return get_url(f"/event-sign-up/{self.name}")

	def send_confirmation(self):
		"""Email the registrant once, with a calendar file, when the sign-up becomes Confirmed."""
		# A sign-up moved to another event is confirmed again, for the new event.
		if self.status != CONFIRMED or not (
			self.has_value_changed("status") or self.has_value_changed("event")
		):
			return
		calendar = {
			"fname": "event.ics",
			"fcontent": get_event_calendar_file(self.event),
			"content_type": "text/calendar",
		}
		self.send_registrant_email(CONFIRMATION_TEMPLATE, attachments=[calendar])

	def send_payment_request(self):
		"""Email the registrant the payment link when a new hold starts."""
		if not (self.hold_expires_on and self.has_value_changed("hold_expires_on")):
			return
		currency = get_currency()
		context = {
			"amount": fmt_money(self.amount_to_pay, currency=currency),
			"pay_by": _("{0} at {1}").format(
				format_date(self.hold_expires_on, DATE_FORMAT), format_time(self.hold_expires_on, TIME_FORMAT)
			),
			"pay_url": self.pay_url,
		}
		self.send_registrant_email(PAYMENT_DUE_TEMPLATE, context=context)

	@property
	def payment_church(self) -> str | None:
		"""The church that takes this sign-up's payments: its Event's, or the church that shared it."""
		church, shared_by = frappe.db.get_value("Cit Event", self.event, ["church", "shared_by_church"])
		return church or shared_by

	@property
	def amount_to_pay(self) -> float:
		return max(flt(self.amount_due) - flt(self.amount_paid), 0)

	@property
	def is_holding_seats(self) -> bool:
		"""Confirmed, or Pending with no hold or one not yet passed: `holds_seats` for this sign-up."""
		if self.status == CONFIRMED:
			return True
		hold = self.hold_expires_on
		return self.status == PENDING and (not hold or get_datetime(hold) >= now_datetime())

	@property
	def has_online_payment(self) -> bool:
		"""True when the payment church takes payments online, through a gateway in Giving Settings."""
		return bool(frappe.get_cached_doc("Cit Giving Settings").gateways_for(self.payment_church))

	@property
	def is_payable(self) -> bool:
		"""True while a payment hold waits for money that the payment church can take online."""
		if not (self.hold_expires_on and self.is_holding_seats and self.amount_to_pay):
			return False
		return self.has_online_payment

	@property
	def pay_url(self) -> str:
		"""The signed Pay now link of the /register page and the payment email, while the sign-up is payable."""
		if not self.is_payable:
			return ""
		return get_url(f"/api/method/{PAY_METHOD}?{get_signed_params({'sign_up': self.name})}")

	def on_trash(self):
		# Deleting a paid sign-up would lose the record of what Finance owes back.
		if flt(self.amount_paid) and not set(PAYMENT_RECORDERS) & set(frappe.get_roles()):
			frappe.throw(
				_("This sign-up is paid, so only a Church Manager can delete it. Cancel it instead."),
				frappe.PermissionError,
			)
		if self.status == CONFIRMED:
			self.remove_attendance(self.get_attendee_people())

	def on_change(self):
		# After the save, so the count no longer sees the seats a moved or smaller party gave up.
		before = self.get_doc_before_save()
		if not before or before.status not in (CONFIRMED, PENDING):
			return
		if before.event != self.event:
			promote_waitlist(before.event)
		elif self.status in (CONFIRMED, PENDING):
			claims = self.get_claims()
			if any(claims[key] < count for key, count in before.get_claims().items()):
				promote_waitlist(self.event)

	def after_delete(self):
		# After the delete, so the count no longer sees this sign-up's seats.
		if self.status in (CONFIRMED, PENDING):
			promote_waitlist(self.event)

	def remove_attendance(self, people: set[str]):
		removed = [person for person in people if remove(person, self.event, SIGNED_UP)]
		if removed:
			frappe.msgprint(_("The associated attendance record has been removed."))

	@frappe.whitelist(methods=["POST"])
	def cancel_registration(self) -> None:
		"""Cancel this sign-up and give its seats to the waitlist. Sends messages.

		Each sign-up the waitlist confirms emails its registrant, and a paid sign-up tells Church Finance
		to refund it.
		"""
		self.reload()
		self.check_permission("write")
		# The Event before the sign-up, the order every change to its seats takes the locks in.
		frappe.db.get_value("Cit Event", self.event, "name", for_update=True)
		if self.status == CANCELLED:
			return
		self.cancel_sign_up()

	@frappe.whitelist(methods=["POST"])
	def approve(self) -> None:
		"""Approve a Pending sign-up of an event whose sign-ups need approval. Sends messages.

		For a Church Manager or Church People Editor. A sign-up this confirms emails its registrant.
		"""
		self.refuse_unless_waiting_for_approval()
		self.approved_by = frappe.session.user
		self.hold_seats(requires_approval=False)
		self.flags.set_by_code = True
		self.save()

	@frappe.whitelist(methods=["POST"])
	def decline(self) -> None:
		"""Decline a Pending sign-up and give its seats to the waitlist. Sends messages.

		For a Church Manager or Church People Editor. Each sign-up the waitlist confirms emails its
		registrant.
		"""
		self.refuse_unless_waiting_for_approval()
		self.cancel_sign_up()

	def cancel_sign_up(self):
		"""Cancel, under the caller's Event lock, and give the seats to the waitlist. A paid one is Refund Due."""
		was_paid = self.payment_status == PAID
		self.status = CANCELLED
		if was_paid:
			self.payment_status = REFUND_DUE
		self.flags.set_by_code = True
		self.save()
		promote_waitlist(self.event)
		if was_paid:
			reason = _("Sign-up {0} was cancelled after it was paid. Refund the payment.").format(self.name)
			notify_finance(
				[frappe._dict(doctype=self.doctype, name=self.name, church=self.payment_church)], reason
			)

	def refuse_unless_waiting_for_approval(self):
		"""Load the stored sign-up under its Event's lock, for an approver, while it waits for approval."""
		self.reload()  # the saved record, not the copy the browser sent
		self.check_permission("write")
		# A registrant holds write on their own sign-up, so the role decides, as for Room Booking.
		if not SIGN_UP_APPROVERS & set(frappe.get_roles()):
			frappe.throw(
				_("Only a Church Manager or Church People Editor can approve a sign-up."),
				frappe.PermissionError,
			)

		# The Event before the sign-up, the order every change to its seats takes the locks in.
		frappe.db.get_value("Cit Event", self.event, "name", for_update=True)
		if self.status != PENDING or self.approved_by or self.hold_expires_on:
			frappe.throw(_("This sign-up is not waiting for approval."))

	@frappe.whitelist(methods=["POST"])
	def record_offline_payment(self) -> None:
		"""Record that the registrant paid in person, so the cash goes in the weekly Collection. Sends messages.

		For Church Finance or a Church Manager. A sign-up this confirms emails its registrant.
		"""
		self.refuse_unless_payment_recorder()
		if self.status == WAITLISTED or self.payment_status in PAYMENT_DONE or not self.amount_to_pay:
			frappe.throw(_("This sign-up has no amount due."))
		self.record_payment(self.amount_to_pay, get_seat_limits(self.event))

	@frappe.whitelist(methods=["POST"])
	def record_refund(self) -> None:
		"""Record that the payment was refunded at the processor. Changes data.

		For Church Finance or a Church Manager.
		"""
		self.refuse_unless_payment_recorder()
		if self.payment_status not in (PAID, REFUND_DUE):
			frappe.throw(_("Only a paid sign-up can be refunded."))
		self.payment_status = REFUNDED
		self.flags.set_by_code = True
		self.save()

	def refuse_unless_payment_recorder(self):
		"""Load the stored sign-up under its Event's lock, for Church Finance or a Church Manager."""
		# A registrant holds write on their own sign-up, so the role decides.
		frappe.only_for(PAYMENT_RECORDERS)
		self.reload()
		self.check_permission("write")
		# The Event before the sign-up, the order every change to its seats takes the locks in.
		frappe.db.get_value("Cit Event", self.event, "name", for_update=True)

	def on_payment_authorized(self, status: str | None = None):
		"""The payments app callback (X6.4): record a confirmed charge once and confirm the sign-up."""
		if status not in PAID_STATUSES:
			return
		limits = get_seat_limits(self.event)  # the Event lock, before the sign-up row
		frappe.db.get_value(self.doctype, self.name, "name", for_update=True)
		self.reload()
		amount, church = self.amount_to_pay, self.payment_church
		currency = get_currency()
		# A gateway calls back once for each charge, so a callback on a paid sign-up is a second charge.
		if self.payment_status in PAYMENT_DONE:
			reason = _("Sign-up {0} was charged again after it was paid. Refund the extra charge.").format(
				self.name
			)
		elif not (amount and is_charge_confirmed(self, amount, currency)):
			reason = _(
				"Sign-up {0} was charged online, but not the {1} it owes. Check the payment before you record it."
			).format(self.name, fmt_money(amount, currency=currency))
		elif not (fund := frappe.db.get_value("Cit Event", self.event, "sign_up_fund")):
			reason = _(
				"Sign-up {0} was paid online, but its Event has no Sign-Up Fund. Choose a fund, then record the payment."
			).format(self.name)
		else:
			add_single_donation(church, fund, amount, _("Registration fee of sign-up {0}").format(self.name))
			self.record_payment(amount, limits)
			return

		notify_finance([frappe._dict(doctype=self.doctype, name=self.name, church=church)], reason)

	def record_payment(self, amount: float, limits: frappe._dict):
		"""Add *amount* to what is paid and confirm. A sign-up whose seats went meanwhile is Refund Due."""
		self.amount_paid = flt(self.amount_paid) + amount
		if self.is_holding_seats or self.has_free_seats(limits):
			self.payment_status = PAID
			self.hold_seats(limits.sign_up_requires_approval)
		else:
			self.payment_status = REFUND_DUE
		self.flags.set_by_code = True
		self.save(ignore_permissions=True)

	def has_free_seats(self, limits: frappe._dict) -> bool:
		"""True when the seats, limited items and people of this sign-up are free, under the Event lock."""
		people = {self.person, *self.get_attendee_people()} - {None, ""}
		return not (
			self.get_full_capacity(limits, get_seats_taken(self.event, self.name))
			or self.get_item_problem()
			or self.get_people_signed_up(people, for_update=True)
		)


@frappe.whitelist(methods=["GET"])
@frappe.validate_and_sanitize_search_inputs
def get_event_items(
	doctype: str, txt: str, searchfield: str, start: int, page_len: int, filters: dict | None
) -> list | tuple:
	"""Link search: the Sign-Up Items set on the Event in *filters*, as rows of [item]. Reads only."""
	event = (filters or {}).get("event")
	if not event:
		return []
	frappe.has_permission("Cit Event", doc=event, throw=True)
	Item = frappe.qb.DocType("Cit Event Sign-Up Item")
	return (
		frappe.qb.from_(Item)
		.select(Item.item)
		.where((Item.parent == event) & (Item.parenttype == "Cit Event") & Item.item.like(f"%{txt or ''}%"))
		.orderby(Item.idx)
		.limit(page_len or 20)
		.offset(start or 0)
		.run()
	)


@frappe.whitelist(methods=["GET"])
def get_item_status(event: str, item: str, exclude_sign_up: str | None = None) -> dict:
	"""*item*'s live quantity_needed on *event* and its quantity_signed_up over the sign-ups. Reads only.

	Only sign-ups that hold seats count.

	Args:
		event: Event document name.
		item: Sign-Up Item name.
		exclude_sign_up: Optional Event Sign-Up name to exclude from totals
			(used when editing an existing sign-up to show others' contributions).
	"""
	frappe.has_permission("Cit Event", doc=event, throw=True)
	qty_needed = frappe.db.get_value(
		"Cit Event Sign-Up Item",
		{"parent": event, "parenttype": "Cit Event", "item": item},
		"quantity_needed",
	)

	Item = frappe.qb.DocType("Cit Event Sign-Up Item")
	# church-scope: keyed to one event, which the caller has been checked against
	SignUp = frappe.qb.DocType("Cit Event Sign-Up")

	query = (
		frappe.qb.from_(Item)
		.join(SignUp)
		.on(SignUp.name == Item.parent)
		.select(Coalesce(Sum(Item.my_quantity), 0).as_("total"))
		.where(
			(SignUp.event == event)
			& (Item.parenttype == "Cit Event Sign-Up")
			& (Item.item == item)
			& holds_seats(SignUp)
		)
	)
	if exclude_sign_up:
		query = query.where(SignUp.name != exclude_sign_up)

	result = query.run(as_dict=True)
	qty_signed_up = (result[0].total if result else 0) or 0

	return {
		"quantity_needed": qty_needed or 0,
		"quantity_signed_up": int(qty_signed_up),
	}


@frappe.whitelist(methods=["GET"])
def get_event_item_totals(event: str, exclude_sign_up: str | None = None) -> dict[str, dict]:
	"""{item: {quantity_needed, quantity_signed_up}} for every Sign-Up Item set on *event*. Reads only.

	*exclude_sign_up* leaves one sign-up out of the totals, as the sign-up being edited.
	"""
	frappe.has_permission("Cit Event", doc=event, throw=True)
	return get_item_totals(event, exclude_sign_up)


def is_open_for_sign_up(event):
	"""True when the session may sign up now, inside the event's sign-up window.

	A portal member signs up for their church's or a shared event, and a guest for a published one
	with guest sign-ups.
	"""
	if frappe.session.user == "Guest":
		filters = {"name": event, "allow_sign_ups": 1, "publish": 1, "allow_guest_sign_ups": 1}
	else:
		filters = church_filters(session_church(), name=event, allow_sign_ups=1)
	window = frappe.db.get_value("Cit Event", filters, WINDOW_FIELDS, as_dict=True)
	return bool(window) and is_in_sign_up_window(window)


def is_in_sign_up_window(event: dict) -> bool:
	"""True when now is between the event's Sign-Ups Open On and Close On. A blank date sets no limit."""
	now = now_datetime()
	opens, closes = event.get("sign_ups_open_on"), event.get("sign_ups_close_on")
	return (not opens or get_datetime(opens) <= now) and (not closes or now < get_datetime(closes))


def get_event_calendar_file(church_event: str) -> str:
	"""A calendar file of *church_event* alone, under the same UID as its entry in the public calendar."""
	row = frappe.db.get_value("Cit Event", church_event, EVENT_FIELDS, as_dict=True)
	summary = row.event_name or row.title or row.name
	location = _format_address(row.address, {})
	event = make_event(
		row.name,
		row,
		summary,
		row.modified,
		description=row.description,
		location=location,
		url=row.meeting_url,
	)
	return make_calendar(summary, [event])


def link_registrant(sign_up: str) -> None:
	"""Background job after a sign-up with no Person commits: link the one person who strongly matches
	what the registrant typed, else add them as a Visitor.

	It runs as whoever signed up, a guest on /register, so its writes skip permissions. A person already on
	another sign-up of the event is not linked again; a comment names that sign-up for staff.
	"""
	event = frappe.db.get_value("Cit Event Sign-Up", sign_up, "event")
	frappe.db.get_value("Cit Event", event, "name", for_update=True)  # before the sign-up row
	doc = frappe.get_doc("Cit Event Sign-Up", sign_up, for_update=True)
	if doc.person:
		return

	first_name, _space, last_name = doc.registrant_name.strip().rpartition(" ")
	if not first_name:
		first_name, last_name = last_name, None
	candidate = {
		"first_name": first_name,
		"last_name": last_name,
		"emails": [doc.email],
		"phones": [doc.phone] if doc.phone else [],
	}
	# A shared event has no church, so a guest is matched and added at the church that shared it.
	person, _added = find_or_add_person(candidate, doc.payment_church, SIGN_UP_SOURCE)

	# A locking read sees the link another job committed while this one waited for the Event lock.
	other = frappe.db.get_value(
		"Cit Event Sign-Up",
		{"event": doc.event, "person": person, "name": ("!=", doc.name), "status": ("!=", CANCELLED)},
		for_update=True,
	)
	if not other and person in doc.get_people_signed_up({person}):
		other = _("another sign-up")
	if other:
		doc.add_comment(
			"Comment",
			_("Not linked to {0}, who is already signed up for this event on {1}.").format(person, other),
		)
		return

	doc.person = person
	doc.flags.ignore_permissions = doc.flags.set_by_code = True
	doc.save()


def get_answers_by_attendee(rows: list, registrant: str | None = None) -> dict[str, dict]:
	"""The answers of Question Answer *rows* by question, for each attendee row; a row with none is *registrant*'s."""
	answers = defaultdict(dict)
	for row in rows:
		answers[row.attendee or registrant or ""][cstr(row.question)] = row.answer
	return answers


def get_attendee_answer_rows(question_set: str | None, attendee: str, given: dict) -> list[dict]:
	"""The Question Answer rows of the answers *given* for the attendee row *attendee*, checked against the set."""
	if not question_set:
		if given:
			frappe.throw(_("This event asks no questions."))
		return []

	kept = validate_answers(question_set, given)
	labels = {question.fieldname: question.label for question in get_questions(question_set)}
	return [
		{"attendee": attendee, "question": name, "label": labels[name], "answer": answer}
		for name, answer in kept.items()
	]


def get_item_totals(event, exclude_sign_up=None, for_update=False):
	"""Totals for get_event_item_totals. Callers check first that the reader may see *event*.

	*for_update* makes the count a locking read, for a count under the Event row lock (`get_seats_taken`).
	"""
	event_items = frappe.db.get_all(
		"Cit Event Sign-Up Item",
		filters={"parent": event, "parenttype": "Cit Event"},
		fields=["item", "quantity_needed"],
	)

	Item = frappe.qb.DocType("Cit Event Sign-Up Item")
	# church-scope: keyed to one event, which the caller has been checked against
	SignUp = frappe.qb.DocType("Cit Event Sign-Up")

	query = (
		frappe.qb.from_(Item)
		.join(SignUp)
		.on(SignUp.name == Item.parent)
		.select(Item.item, Coalesce(Sum(Item.my_quantity), 0).as_("total"))
		.where((SignUp.event == event) & (Item.parenttype == "Cit Event Sign-Up") & holds_seats(SignUp))
	)
	if exclude_sign_up:
		query = query.where(SignUp.name != exclude_sign_up)
	if for_update:
		query = query.for_update()

	totals = {row.item: int(row.total or 0) for row in query.groupby(Item.item).run(as_dict=True)}

	return {
		row.item: {
			"quantity_needed": row.quantity_needed or 0,
			"quantity_signed_up": totals.get(row.item, 0),
		}
		for row in event_items
	}


def get_list_context(context):
	# A member lists what their permission hooks open: their own sign-ups and those staff made for them.
	if not is_member_only("Cit Event Sign-Up", frappe.session.user):
		context.filters = {"owner": frappe.session.user}
	context.order_by = "modified desc"

	def get_list(doctype, txt, filters, limit_start, limit_page_length=20, **kwargs):
		from frappe.www.list import get_list as default_get_list

		rows = default_get_list(doctype, txt, filters, limit_start, limit_page_length, **kwargs)
		resolve_link_titles(rows, doctype)
		set_attendee_names(rows)
		return rows

	context.get_list = get_list
	return context


def set_attendee_names(rows: list[frappe._dict]) -> None:
	"""Give each sign-up row of the portal list `attendee_names`: who comes, for its Attendees column."""
	# church-scope: the attendees of the sign-ups the list read above with the reader's permissions
	attendees = frappe.get_all(
		"Cit Event Sign-Up Attendee",
		filters={"parenttype": "Cit Event Sign-Up", "parent": ("in", [row.name for row in rows] or [""])},
		fields=["parent", "attendee_name"],
		order_by="idx asc",
	)
	names = defaultdict(list)
	for attendee in attendees:
		names[attendee.parent].append(attendee.attendee_name)
	for row in rows:
		row.attendee_names = ", ".join(names[row.name])


def get_attendee_key(row) -> tuple:
	"""What `set_attendees` checks on an attendee row."""
	return row.person, row.attendee_name, row.selection


def holds_seats(SignUp):
	"""The query condition for sign-ups that hold their seats and items: Confirmed, or Pending with no expired hold."""
	live_hold = SignUp.hold_expires_on.isnull() | (SignUp.hold_expires_on >= now_datetime())
	return (SignUp.status == CONFIRMED) | ((SignUp.status == PENDING) & live_hold)


def get_seat_limits(event: str) -> frappe._dict:
	"""*event*'s capacity, approval rule and capacity by selection, read under its row lock.

	Every change to its seats takes this lock first, so each locking count after it sees the seats the others took.
	"""
	limits = frappe.db.get_value(
		"Cit Event",
		event,
		["event_name", "capacity", "sign_up_requires_approval"],
		as_dict=True,
		for_update=True,
	)
	# church-scope: the selections of one event, whose row is locked above
	rows = frappe.get_all(
		"Cit Event Sign-Up Selection",
		filters={"parent": event, "parenttype": "Cit Event"},
		fields=["selection", "capacity"],
	)
	limits.selections = {row.selection: cint(row.capacity) for row in rows}
	return limits


def get_seats_taken(event: str, exclude_sign_up: str | None) -> Counter:
	"""The seats the other sign-ups of *event* hold, in all and by selection.

	A locking read: under REPEATABLE READ a plain count answers from the snapshot this request took
	before it waited for the Event lock, and misses the seats another request committed meanwhile.
	"""
	SignUp = frappe.qb.DocType("Cit Event Sign-Up")
	Attendee = frappe.qb.DocType("Cit Event Sign-Up Attendee")
	# church-scope: the seats of one event, counted and never shown
	selections = (
		frappe.qb.from_(Attendee)
		.join(SignUp)
		.on(SignUp.name == Attendee.parent)
		.select(Attendee.selection)
		.where(
			(SignUp.event == event)
			& (Attendee.parenttype == "Cit Event Sign-Up")
			& (SignUp.name != (exclude_sign_up or ""))
			& holds_seats(SignUp)
		)
		.for_update()
		.run(pluck=True)
	)
	taken = Counter(("selection", selection) for selection in selections)
	taken["seats"] = len(selections)
	return taken


def promote_waitlist(church_event: str) -> None:
	"""Give free seats of *church_event* to the oldest waiting parties that fit, under the Event row lock.

	Not `event`: frappe.enqueue keeps a keyword of that name for itself.
	"""
	limits = get_seat_limits(church_event)
	# church-scope: the waitlist of one event, which code moves on and nobody reads
	waiting = frappe.db.get_values(
		"Cit Event Sign-Up",
		{"event": church_event, "status": WAITLISTED},
		"name",
		order_by="creation asc",
		for_update=True,
		pluck=True,
	)
	for name in waiting:
		sign_up = frappe.get_doc("Cit Event Sign-Up", name)
		if (
			sign_up.get_full_capacity(limits, get_seats_taken(church_event, name))
			or sign_up.get_item_problem()
		):
			continue
		sign_up.flags.set_by_code = sign_up.flags.promote = True
		sign_up.save(ignore_permissions=True)


def settle_payment_holds(church_event: str) -> None:
	"""After an Event's prices or discounts change: confirm each payment hold that now owes nothing.

	Not `event`: frappe.enqueue keeps a keyword of that name for itself.
	"""
	limits = get_seat_limits(church_event)  # the Event lock, before the sign-up rows
	# church-scope: the sign-ups of one event, after its own save
	held = frappe.get_all(
		"Cit Event Sign-Up",
		filters={"event": church_event, "status": PENDING, "hold_expires_on": ("is", "set")},
		pluck="name",
	)
	for name in held:
		sign_up = frappe.get_doc("Cit Event Sign-Up", name, for_update=True)
		sign_up.set_amounts()
		if sign_up.amount_to_pay:
			continue
		sign_up.hold_seats(limits.sign_up_requires_approval)
		sign_up.flags.set_by_code = True
		sign_up.save(ignore_permissions=True)


def release_expired_holds() -> None:
	"""Cron: cancel Pending sign-ups whose hold expired, then promote each event's waitlist."""
	# church-scope: a job over every church; each hold is released on its own event
	expired = frappe.get_all(
		"Cit Event Sign-Up",
		# "is set" too: a "<" filter alone also matches a sign-up with no hold, which waits for approval.
		filters=[
			["status", "=", PENDING],
			["hold_expires_on", "is", "set"],
			["hold_expires_on", "<", now_datetime()],
		],
		fields=["name", "event"],
	)
	for event in sorted({row.event for row in expired}):
		try:
			get_seat_limits(event)  # the Event lock, before the sign-up rows
			for name in (row.name for row in expired if row.event == event):
				sign_up = frappe.get_doc("Cit Event Sign-Up", name, for_update=True)
				hold = sign_up.hold_expires_on
				if sign_up.status == PENDING and hold and get_datetime(hold) < now_datetime():
					sign_up.status = CANCELLED
					sign_up.flags.set_by_code = True
					sign_up.save(ignore_permissions=True)
			promote_waitlist(event)
			frappe.db.commit()
		except Exception:
			frappe.db.rollback()
			frappe.log_error(
				_("Could not release the expired holds of {0}").format(event),
				reference_doctype="Cit Event",
				reference_name=event,
			)


def send_reminders() -> None:
	"""Daily: remind Confirmed registrants of an event that starts within its Reminder Days.

	The send keys make a rerun send nothing. Email waits while the site has no outgoing email account,
	so the reminder still goes once there is one.
	"""
	ready = {EMAIL: can_send_email(), SMS: can_send_texts()}
	channels = [channel for channel, is_ready in ready.items() if is_ready]
	events = get_events_due_a_reminder()
	if not (channels and events):
		return

	# church-scope: a job over every church; each reminder goes to the registrant of its own sign-up
	sign_ups = frappe.get_all(
		"Cit Event Sign-Up",
		filters={"event": ("in", list(events)), "status": CONFIRMED, "person": ("is", "set")},
		pluck="name",
	)
	for name in sign_ups:
		sign_up = frappe.get_doc("Cit Event Sign-Up", name)
		send_reminder(sign_up, channels, events[sign_up.event])


def get_events_due_a_reminder() -> dict[str, dict]:
	"""The reminder context of each event that starts between today and its Reminder Days from today."""
	# church-scope: a job over every church's events
	events = frappe.get_all(
		"Cit Event",
		filters={"reminder_days": (">", 0), "start_date": (">=", today())},
		fields=["name", "event_name", "start_date", "start_time", "all_day", "reminder_days"],
	)
	return {
		event.name: {
			"event_name": event.event_name,
			"date": format_date(event.start_date, DATE_FORMAT),
			"time": format_time(event.start_time, TIME_FORMAT)
			if event.start_time and not event.all_day
			else "",
		}
		for event in events
		if date_diff(event.start_date, today()) <= event.reminder_days
	}


def send_reminder(sign_up: Document, channels: list[str], context: dict) -> None:
	"""Remind the registrant of *sign_up* on each of *channels* they allow for Event Registrations."""
	church = sign_up.church or frappe.db.get_value("Cit Person", sign_up.person, "church")
	for channel in channels:
		send(
			[sign_up.person],
			channel,
			EVENT_REGISTRATIONS,
			sign_up,
			key=REMINDER_KEYS[channel],
			church=church,
			template=REMINDER_TEMPLATE if channel == EMAIL else None,
			text=_(REMINDER_TEXT) if channel == SMS else "",
			context={
				**context,
				"church_name": church_name(sign_up) or "",
				"sign_up_link": sign_up.sign_up_link,
			},
		)
		# A text leaves at once, so each copy is committed as soon as it is sent, and the lock on the
		# sign-up goes with it.
		frappe.db.commit()  # nosemgrep: frappe-manual-commit
