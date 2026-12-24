# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.query_builder.functions import Coalesce
from frappe.utils import nowdate

from churchit.church_scope import is_multi_church
from churchit.cit_people.position_profiles import (
	SYSTEM_MANAGER,
	get_position_profiles,
	list_profiles,
	sync_holders,
)

# Position Type fields that restrict who may hold the role.
RESTRICTION_FIELDS = ("membership_requirement", "gender", "marital_status", "minimum_age", "maximum_age")

AGED_OUT_NOTIFICATION = "Position Aged Out"
# The scheduler sets doc.flags.aged_out_positions on each affected Person before it fires this method.
# Frappe refuses Method and Value Change events on a child table, so the notification lives on Person.
AGED_OUT_METHOD = "position_aged_out"
AGED_OUT_SUBJECT = "Position ended: {{ doc.full_name }} aged out of a role"
AGED_OUT_MESSAGE = """<p>The daily job ended a position today{% if church_name(doc) %} at {{ church_name(doc) | e }}{% endif %} because the holder grew past the Position Type's Maximum Age.</p>

<ul>
  <li><strong>Person:</strong> {{ doc.full_name | e }}</li>
  {% for row in doc.flags.get("aged_out_positions") or [] %}
  <li><strong>Position:</strong> {{ row.position | e }} (ended {{ frappe.utils.formatdate(row.end_date, "EEEE, MMMM d, yyyy") }})</li>
  {% endfor %}
</ul>

<p><a href="{{ frappe.utils.get_url_to_form(doc.doctype, doc.name) }}">Open the person</a></p>
"""


class CitPositionType(Document):
	def on_update(self):
		before = self.get_doc_before_save()
		had = {row.role_profile for row in before.role_profiles} if before else set()
		has = {row.role_profile for row in self.role_profiles}
		if had != has:
			sync_holders(self.name, also_take=had - has)

	def before_rename(self, old: str, new: str, merge: bool = False):
		"""Refuse a user who is not a System Manager a merge into a type that gives a role profile.

		The merge moves the holders in SQL, past the Person checks that leave the profile to a System Manager.
		"""
		profiles = merge and get_position_profiles({new}).get(new)
		if profiles and SYSTEM_MANAGER not in frappe.get_roles():
			frappe.throw(
				_(
					"Only a System Manager can merge a position into {0}, because {0} gives its holders the role "
					"profile {1}."
				).format(frappe.bold(new), list_profiles(profiles)),
				frappe.PermissionError,
			)

	def after_rename(self, old: str, new: str, merge: bool = False):
		"""Give the holders that a merge moved here this type's role profiles, and take those of the old type."""
		if merge:
			sync_holders(new, also_take=get_position_profiles({old}).get(old, set()))


@frappe.whitelist(methods=["POST"])
def assign_position_to_person(
	position_type: str,
	person: str,
	start_date: str | None = None,
	end_date: str | None = None,
	notes: str | None = None,
) -> str:
	"""Add *position_type* to the positions of *person*, unless another person of their church holds that single-person role. Changes data."""
	frappe.has_permission("Cit Position Type", "read", doc=position_type, throw=True)
	frappe.has_permission("Cit Person", "write", doc=person, throw=True)

	doc = frappe.get_doc("Cit Person", person)
	doc.append(
		"positions",
		{
			"position": position_type,
			"start_date": start_date or None,
			"end_date": end_date or None,
			"notes": notes or "",
		},
	)
	doc.save()
	return doc.name


def refuse_second_holders(person: Document) -> None:
	"""Person validate: refuse a single-person role that this save gives *person* while another person of
	their church holds it with no end date.

	Only the positions that this save starts are checked, so people who shared a role before the rule
	existed can still be saved.
	"""
	for position_type in get_started_single_person_roles(person):
		if holder := get_holder_in_church(position_type, person.name, person.church):
			holder_name = frappe.db.get_value("Cit Person", holder, "full_name") or holder
			frappe.throw(
				_("{0} is a single-person role currently held by {1}.").format(position_type, holder_name)
			)


def refuse_unqualified(person: Document) -> None:
	"""Person validate: refuse a position that this save gives *person* whose restrictions they do not meet.

	Only the positions that this save starts are checked, so people who took a role before a restriction
	existed can still be saved. A person with no birth date is not refused on age, because a church that
	needs an age restriction records birth dates.
	"""
	started = _started_position_rows(person)
	if not started:
		return
	types = {
		row.name: row
		for row in frappe.get_all(
			"Cit Position Type",
			filters={"name": ("in", [row.position for row in started])},
			fields=["name", *RESTRICTION_FIELDS],
		)
	}
	for row in started:
		if problem := _restriction_problem(person, types.get(row.position)):
			frappe.throw(problem, title=_("Not Qualified"))


def _restriction_problem(person: Document, position_type) -> str | None:
	"""A sentence naming the restriction on *position_type* that *person* fails, or None."""
	if not position_type:
		return None
	name = frappe.bold(position_type.name)
	if position_type.membership_requirement and person.membership != position_type.membership_requirement:
		return _("{0} is for people whose Membership is {1}.").format(
			name, _(position_type.membership_requirement)
		)
	if position_type.gender and person.gender != position_type.gender:
		return _("{0} is for people whose Gender is {1}.").format(name, _(position_type.gender))
	if position_type.marital_status and person.marital_status != position_type.marital_status:
		return _("{0} is for people whose Marital Status is {1}.").format(
			name, _(position_type.marital_status)
		)
	if not person.birth_date:
		return None
	age = person.age
	if position_type.minimum_age and age < position_type.minimum_age:
		return _("{0} is for people at least {1} years old.").format(name, position_type.minimum_age)
	if position_type.maximum_age and age > position_type.maximum_age:
		return _("{0} is for people no older than {1} years.").format(name, position_type.maximum_age)
	return None


def get_started_single_person_roles(person: Document) -> list[str]:
	"""The single-person roles of the open positions that this save of *person* starts."""
	started = {row.position for row in _started_position_rows(person)}
	if not started:
		return []
	return frappe.get_all(
		"Cit Position Type", filters={"name": ("in", list(started)), "is_single_person_role": 1}, pluck="name"
	)


def _started_position_rows(person: Document) -> list:
	"""The open position rows that this save of *person* starts: a new row, a row whose position changed
	or whose end date was cleared, and every open row when the person changes church."""
	before = person.get_doc_before_save()
	earlier = {row.name: row for row in before.positions} if before else {}
	has_moved = bool(before) and before.church != person.church
	return [
		row
		for row in person.positions
		if not row.end_date
		and (
			has_moved
			or row.name not in earlier
			or earlier[row.name].position != row.position
			or earlier[row.name].end_date
		)
	]


def end_aged_out_positions() -> None:
	"""Daily scheduler: end each open position whose holder is older than the Position Type's Maximum Age.

	The end date is today, so the person's record shows when they aged out, and the Church Managers of
	each affected person's church get one email listing every position that ended for that person.
	"""
	# church-scope: scheduled daily job: ends positions regardless of church, notification is scoped per Person
	types = frappe.get_all(
		"Cit Position Type",
		filters={"maximum_age": (">", 0)},
		fields=["name", "maximum_age"],
	)
	if not types:
		return
	position = frappe.qb.DocType("Cit Position")
	person = frappe.qb.DocType("Cit Person")
	today = nowdate()
	aged_by_person: dict[str, list[dict]] = {}
	for position_type in types:
		rows = (
			frappe.qb.from_(position)
			.join(person)
			.on(person.name == position.parent)
			.select(position.name, position.parent)
			.where(position.parenttype == "Cit Person")
			.where(position.position == position_type.name)
			.where(position.end_date.isnull())
			.where(person.age > position_type.maximum_age)
			.run(as_dict=True)
		)
		for row in rows:
			frappe.db.set_value("Cit Position", row.name, "end_date", today)
			aged_by_person.setdefault(row.parent, []).append(
				{"position": position_type.name, "end_date": today}
			)
	for person_name, aged in aged_by_person.items():
		doc = frappe.get_doc("Cit Person", person_name)
		doc.flags.aged_out_positions = aged
		doc.run_notifications(AGED_OUT_METHOD)


def create_position_aged_out_notification() -> None:
	"""Insert the Notification that tells Church Managers a position ended because the holder aged out, once.

	It is not standard, because production cannot enable a shipped one, and a church may change it.
	"""
	if frappe.db.exists("Notification", AGED_OUT_NOTIFICATION):
		return
	frappe.get_doc(
		{
			"doctype": "Notification",
			"name": AGED_OUT_NOTIFICATION,
			"subject": AGED_OUT_SUBJECT,
			"document_type": "Cit Person",
			"event": "Method",
			"method": AGED_OUT_METHOD,
			"channel": "Email",
			"enabled": 1,
			"is_standard": 0,
			"send_system_notification": 1,
			"recipients": [{"receiver_by_role": "Church Manager"}],
			"message_type": "HTML",
			"message": AGED_OUT_MESSAGE,
		}
	).insert(ignore_permissions=True)


def get_holder_in_church(position_type: str, person: str, church: str | None) -> str | None:
	"""Another person of *church* than *person* who holds *position_type* with no end date, or None.

	Each branch can have its own holder of a single-person role. A site with one church is one church.
	"""
	# church-scope: limited to *church*, the church of the person being given the role
	position = frappe.qb.DocType("Cit Position")
	people = frappe.qb.DocType("Cit Person")
	query = (
		frappe.qb.from_(position)
		.join(people)
		.on(people.name == position.parent)
		.select(position.parent)
		.where(position.parenttype == "Cit Person")
		.where(position.position == position_type)
		.where(position.end_date.isnull())
		.where(position.parent != person)
		.limit(1)
	)
	if is_multi_church():
		query = query.where(Coalesce(people.church, "") == (church or ""))
	holders = query.run(pluck=True)
	return holders[0] if holders else None
