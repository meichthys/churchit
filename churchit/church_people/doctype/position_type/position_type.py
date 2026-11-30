# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.query_builder.functions import Coalesce
from frappe.utils import nowdate

from churchit.church_scope import is_multi_church

# Position Type fields that restrict who may hold the role.
RESTRICTION_FIELDS = ("membership_requirement", "gender", "marital_status", "minimum_age", "maximum_age")


class PositionType(Document):
	pass


@frappe.whitelist(methods=["POST"])
def assign_position_to_person(
	position_type: str,
	person: str,
	start_date: str | None = None,
	end_date: str | None = None,
	notes: str | None = None,
) -> str:
	"""Add *position_type* to the positions of *person*, unless another person of their church holds that single-person role. Changes data."""
	frappe.has_permission("Position Type", "read", doc=position_type, throw=True)
	frappe.has_permission("Person", "write", doc=person, throw=True)

	doc = frappe.get_doc("Person", person)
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
			holder_name = frappe.db.get_value("Person", holder, "full_name") or holder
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
			"Position Type",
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
		"Position Type", filters={"name": ("in", list(started)), "is_single_person_role": 1}, pluck="name"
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

	The end date is today, so the person's record shows when they aged out.
	"""
	# church-scope: scheduled daily job: ends positions regardless of church
	types = frappe.get_all(
		"Position Type",
		filters={"maximum_age": (">", 0)},
		fields=["name", "maximum_age"],
	)
	if not types:
		return
	position = frappe.qb.DocType("Position")
	person = frappe.qb.DocType("Person")
	today = nowdate()
	for position_type in types:
		rows = (
			frappe.qb.from_(position)
			.join(person)
			.on(person.name == position.parent)
			.select(position.name)
			.where(position.parenttype == "Person")
			.where(position.position == position_type.name)
			.where(position.end_date.isnull())
			.where(person.age > position_type.maximum_age)
			.run(pluck=True)
		)
		for row_name in rows:
			frappe.db.set_value("Position", row_name, "end_date", today)


def get_holder_in_church(position_type: str, person: str, church: str | None) -> str | None:
	"""Another person of *church* than *person* who holds *position_type* with no end date, or None.

	Each branch can have its own holder of a single-person role. A site with one church is one church.
	"""
	# church-scope: limited to *church*, the church of the person being given the role
	position = frappe.qb.DocType("Position")
	people = frappe.qb.DocType("Person")
	query = (
		frappe.qb.from_(position)
		.join(people)
		.on(people.name == position.parent)
		.select(position.parent)
		.where(position.parenttype == "Person")
		.where(position.position == position_type)
		.where(position.end_date.isnull())
		.where(position.parent != person)
		.limit(1)
	)
	if is_multi_church():
		query = query.where(Coalesce(people.church, "") == (church or ""))
	holders = query.run(pluck=True)
	return holders[0] if holders else None
