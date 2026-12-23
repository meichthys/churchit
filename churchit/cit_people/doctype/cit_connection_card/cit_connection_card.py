# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

import frappe
from frappe import N_, _
from frappe.core.doctype.role.role import get_info_based_on_role
from frappe.model.document import Document
from frappe.translate import get_user_lang
from frappe.utils import add_to_date, cint, get_datetime, getdate, now_datetime

from churchit.church_scope import has_church_access, is_multi_church
from churchit.cit_communications.consent import latest_statuses
from churchit.cit_communications.doctype.cit_communication_consent.cit_communication_consent import (
	CLOCK_SKEW_MINUTES,
	EMAIL,
	GIVEN,
	SMS,
	WEB_FORM,
	WITHDRAWN,
	record,
)
from churchit.cit_communications.doctype.cit_communication_purpose.cit_communication_purpose import (
	CHURCH_NEWS,
)
from churchit.cit_people.derived import BIRTH, is_minor
from churchit.cit_people.doctype.cit_connection_card_photo.cit_connection_card_photo import PHOTO
from churchit.cit_people.doctype.cit_marital_status.cit_marital_status import MARRIED
from churchit.cit_people.doctype.cit_person.cit_person import get_display_name
from churchit.cit_people.family_relations import ROLE_OF_TYPE, ROLE_TYPES
from churchit.cit_people.followup import CARD, start_cards
from churchit.cit_people.matching import (
	SHARES_NOTHING,
	find_matches,
	find_or_add_person,
	insert_visitor,
	record_possible_duplicates,
)
from churchit.cit_people.membership import VISITOR
from churchit.contacts import EMAIL_DOCTYPE, PHONE_DOCTYPE, format_phone_number, get_holders

NEW = "New"
PROCESSED = "Processed"
SPAM = "Spam"
# An emptied card (`privacy.empty_card`). WITHDRAWN is the status of a consent.
CARD_WITHDRAWN = "Withdrawn"
# The Follow-up Trigger a card starts workflows on, and the Person source of the people it adds.
CONNECTION_CARD = "Connection Card"
# The roles that look after the connection cards of their church.
CARD_KEEPER_ROLES = ("Church Manager", "Church People Editor")
NO_FOLLOW_UP = N_(
	"Somebody asked your church to contact them, and no follow-up started. Read their card and contact them."
)


class CitConnectionCard(Document):
	"""A guest's welcome card, from the website, paper or another app, and the person Churchit found or added."""

	def validate(self):
		self.full_name = get_display_name(self.first_name, self.last_name)
		self.phone = format_phone_number(self.phone)
		self.keep_only_a_published_church()
		self.refuse_changing_connected_site()
		self.refuse_filling_in_again()
		if self.is_new():
			self.refuse_future_birth_dates()
			self.refuse_a_future_consent()
			if self.card_photo:
				frappe.get_doc(PHOTO, self.card_photo, for_update=True).check_can_import()

	def after_insert(self):
		if self.card_photo:
			frappe.get_doc(PHOTO, self.card_photo).mark_imported(self.name)
		frappe.enqueue_doc(self.doctype, self.name, "process", enqueue_after_commit=True)

	def on_trash(self):
		"""The photo of the paper card goes with the card, so removing a person's data removes it too."""
		if self.card_photo and frappe.db.exists(PHOTO, self.card_photo):
			frappe.delete_doc(PHOTO, self.card_photo, ignore_permissions=True, delete_permanently=True)

	def keep_only_a_published_church(self):
		"""Keep the church the web form carried from the page's address only when it names a published church.

		Anyone can type the address, so any other church is dropped and `ensure_church` settles it.
		"""
		if not (self.is_new() and frappe.flags.in_web_form and self.church):
			return
		if not is_multi_church() or not frappe.db.get_value("Cit Church", self.church, "publish"):
			self.church = None

	def refuse_changing_connected_site(self):
		"""The site named here can withdraw the card, so only `connected_sites` sets it, in the database."""
		if (self.connected_site or None) != (self.get_value_before_save("connected_site") or None):
			frappe.throw(_("From Connected Site cannot be changed."), frappe.PermissionError)

	def refuse_filling_in_again(self):
		"""Refuse to save an emptied card: what the person took back must not come back."""
		if self.get_value_before_save("status") == CARD_WITHDRAWN:
			frappe.throw(
				_(
					"This card is empty, because the person withdrew their request or their personal data was removed."
				)
			)

	def refuse_future_birth_dates(self):
		"""Refuse a household birth date in the future when the card is sent.

		The Person that the job adds would refuse it later, where nobody sees the error.
		"""
		for row in self.household_members:
			if row.birth_date and getdate(row.birth_date) > getdate():
				frappe.throw(_("Row {0}: a birth date cannot be in the future.").format(row.idx))

	def refuse_a_future_consent(self):
		"""Refuse an Agreed On in the future, which the consent record that processing makes would refuse unseen."""
		if self.consented_at and get_datetime(self.consented_at) > add_to_date(
			now_datetime(), minutes=CLOCK_SKEW_MINUTES
		):
			frappe.throw(_("Agreed On cannot be in the future."))

	def process(self):
		"""Background job: link or add the card's person and start their follow-up, once.

		It runs as whoever sent the card, a guest for the web form, so its writes skip permissions.
		"""
		if frappe.db.get_value(self.doctype, self.name, "status", for_update=True) != NEW:
			return
		if self.website:
			self.db_set("status", SPAM)
			return

		person = self.find_or_add_person()
		self.db_set(
			{
				"person": person,
				"under_adult_age": cint(self.under_adult_age or is_minor(person)),
				"status": PROCESSED,
				"processed_on": now_datetime(),
			}
		)
		self.record_consent(person)
		# A trigger row with no value matches any card, so a card with no interests still starts those.
		interests = [row.interest for row in self.interests]
		reason = self.describe_request(interests)
		for interest in interests or [None]:
			start_cards(CONNECTION_CARD, person, self.church, value=interest, source=self, reason=reason)
		if self.reference and not self.has_follow_up():
			tell_card_keepers(self.church, NO_FOLLOW_UP, self.doctype, self.name)

	def has_follow_up(self) -> bool:
		"""True when this card started a follow-up. One that was open for the person already does not count,
		because it says nothing about this card."""
		# church-scope: the follow-up of one card, whichever church holds it
		return bool(frappe.db.exists(CARD, {"source_type": self.doctype, "source_name": self.name}))

	def describe_request(self, interests: list[str]) -> str | None:
		"""The card's reason: the notice of someone under the Adult Age, the language of an answer in another app,
		every interest ticked, the guest's message and a missing last name, or None.

		The matcher links nobody without a last name, so the first contact asks for it.
		"""
		parts = []
		if self.under_adult_age:
			parts.append(
				_(
					"This person is under the adult age of {0}. It's a good idea to talk with a parent or guardian first."
				).format(frappe.db.get_single_value("Cit People Settings", "adult_age"))
			)
		if self.answer_language:
			parts.append(_("Language: {0}").format(self.answer_language))
		if interests:
			parts.append(_("Interests: {0}").format(", ".join(interests)))
		if self.message:
			parts.append(_("Message: {0}").format(self.message))
		if not self.last_name:
			parts.append(_("The card has no last name. Ask for it."))
		return "\n".join(parts) or None

	def find_or_add_person(self) -> str:
		"""The one person who strongly matches the card, else a new Visitor and their household.

		A new Visitor keeps how they heard of the church. The matches are left for staff. A card that matched
		someone adds nobody from its household and leaves how they heard alone, because guest input never
		changes an existing person; its rows stay on the card for staff.
		"""
		person, added = find_or_add_person(self.candidate, self.church, CONNECTION_CARD)
		if added:
			guest = frappe.get_doc("Cit Person", person)
			guest.db_set("how_heard", self.how_heard, update_modified=False)
			self.add_household(guest)
		return person

	def record_consent(self, person: str):
		"""Record Church News by email, or by text, on each channel that the card gives it on.

		A tick never overrides a withdrawal on record. The card's consent fields, when set, give the
		record's How, Recorded On and Notes.
		"""
		for channel in self.get_consent_channels(person):
			if latest_statuses([person], channel, CHURCH_NEWS).get(person) != WITHDRAWN:
				method = self.consent_method or WEB_FORM
				record([person], channel, GIVEN, CHURCH_NEWS, method, self.consented_at, self.consent_wording)

	def get_consent_channels(self, person: str) -> list[str]:
		"""The channels on which the card gives the yes to Church News: a box ticked beside an address or number.

		Anyone can type a member's name and email, so a tick counts only for an address or number already
		on the person's record, as a new Visitor's are.
		"""
		return [
			channel
			for channel, is_ticked, contact, child_doctype, value_field in (
				(EMAIL, self.email_consent, self.email, EMAIL_DOCTYPE, "email_address"),
				(SMS, self.sms_consent, self.phone, PHONE_DOCTYPE, "phone_number"),
			)
			if is_ticked
			and contact
			and get_holders("Cit Person", child_doctype, value_field, contact, parent=person)
		]

	@property
	def candidate(self) -> dict:
		"""The card as the matcher reads a person."""
		return {
			"first_name": self.first_name,
			"last_name": self.last_name,
			"emails": [self.email] if self.email else [],
			"phones": [self.phone] if self.phone else [],
		}

	def add_household(self, guest: Document) -> None:
		"""Add the people the guest came with as Visitors, in a new Family with the guest as its primary contact.

		A spouse joins through the marriage link, which names them Husband or Wife. The others join with the
		relationship the guest gave, so the Family works out each household role.
		"""
		if not self.household_members:
			return
		family = frappe.get_doc(
			{
				"doctype": "Cit Family",
				"family_name": guest.household_name,
				"primary_contact": guest.name,
				"members": [{"member": guest.name}],
			}
		).insert(ignore_permissions=True)
		relationships = {
			self.add_household_member(row, guest.name): row.relationship for row in self.household_members
		}

		family.reload()
		for person, relationship in relationships.items():
			if person not in family.member_names:
				family.append("members", {"member": person, "relationship_to_primary_contact": relationship})
		family.save(ignore_permissions=True)

	def add_household_member(self, row, guest: str) -> str:
		"""Add one person the guest came with as a Visitor, with the birth date and relationship the guest gave."""
		person = frappe.get_doc(
			{
				"doctype": "Cit Person",
				"first_name": row.first_name,
				"last_name": row.last_name or self.last_name,
				"church": self.church,
				"membership": VISITOR,
				"source": CONNECTION_CARD,
				**SHARES_NOTHING,
				"life_events": [{"event_type": BIRTH, "date": row.birth_date}] if row.birth_date else [],
			}
		)
		person.update(get_relationship_values(row.relationship, guest))
		insert_visitor(person)

		candidate = {
			"first_name": person.first_name,
			"last_name": person.last_name,
			"birth_date": row.birth_date,
		}
		record_possible_duplicates(
			person.name, find_matches(candidate, church=self.church, exclude=person.name)
		)
		return person.name


def tell_card_keepers(church: str | None, text: str, document_type: str, document_name: str) -> None:
	"""Leave each login that looks after the cards of *church* a bell notice that opens the document, or each
	System Manager when nobody does. *text* is marked with N_ and names nobody.

	The person who sent or withdrew the card runs this, so each notice is in the language of its reader, and
	nobody's login stays on it.
	"""
	keepers = {
		user
		for role in CARD_KEEPER_ROLES
		for user in get_info_based_on_role(role, "name", ignore_permissions=True)
		if has_church_access(user, church)
	}
	for user in keepers or get_info_based_on_role("System Manager", "name", ignore_permissions=True):
		notice = frappe.get_doc(
			{
				"doctype": "Notification Log",
				"type": "Alert",
				"for_user": user,
				"subject": _(text, get_user_lang(user)),
				"document_type": document_type,
				"document_name": document_name,
			}
		).insert(ignore_permissions=True)
		notice.db_set({"owner": "Guest", "modified_by": "Guest"}, update_modified=False)


def get_relationship_values(relationship: str | None, guest: str) -> dict:
	"""The Person fields a relationship to the guest settles: the gender it names, and a marriage to the guest."""
	role = ROLE_OF_TYPE.get(relationship)
	if not role:
		return {}
	values = {"spouse": guest, "marital_status": MARRIED} if role == "spouse" else {}
	male, female = ROLE_TYPES[role]
	if male != female:
		values["gender"] = "Male" if relationship == male else "Female"
	return values
