# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

import frappe
from frappe import _

from churchit.church_scope import get_church_columns, scoped
from churchit.questions import get_questions
from churchit.utils import set_report_link_titles

# A question's column, apart from the report's own columns whatever the question is called.
ANSWER_COLUMN = "answer_{}"


def execute(filters=None):
	filters = frappe._dict(filters or {})
	questions = []
	if filters.event:
		frappe.has_permission("Cit Event", doc=filters.event, throw=True)
		question_set = frappe.db.get_value("Cit Event", filters.event, "question_set")
		questions = get_questions(question_set) if question_set else []

	columns = [*get_columns(questions), *get_church_columns(filters)]
	data = get_data(filters)
	if questions:
		add_answers(data)
	set_report_link_titles(columns, data)
	return columns, data


def get_columns(questions) -> list[dict]:
	"""The sign-up and attendee columns, then one column for each question of the event's Question Set."""
	return [
		{
			"fieldname": "sign_up",
			"fieldtype": "Link",
			"label": _("Sign-Up"),
			"options": "Cit Event Sign-Up",
			"width": 220,
		},
		{
			"fieldname": "event",
			"fieldtype": "Link",
			"label": _("Event"),
			"options": "Cit Event",
			"width": 180,
		},
		{"fieldname": "attendee_name", "fieldtype": "Data", "label": _("Attendee"), "width": 180},
		{
			"fieldname": "person",
			"fieldtype": "Link",
			"label": _("Person"),
			"options": "Cit Person",
			"width": 160,
		},
		{"fieldname": "selection", "fieldtype": "Data", "label": _("Selection"), "width": 120},
		{"fieldname": "status", "fieldtype": "Data", "label": _("Status"), "width": 100},
		{"fieldname": "amount_due", "fieldtype": "Currency", "label": _("Amount Due"), "width": 110},
		{"fieldname": "amount_paid", "fieldtype": "Currency", "label": _("Amount Paid"), "width": 110},
		{"fieldname": "payment_status", "fieldtype": "Data", "label": _("Payment Status"), "width": 120},
		*(
			{
				"fieldname": ANSWER_COLUMN.format(question.fieldname),
				"fieldtype": "Data",
				"label": question.label,
				"width": 160,
			}
			for question in questions
		),
	]


def get_data(filters) -> list[dict]:
	"""One row for each attendee of the sign-ups of the events the reader may see."""
	SignUp = frappe.qb.DocType("Cit Event Sign-Up")
	Attendee = frappe.qb.DocType("Cit Event Sign-Up Attendee")
	Event = frappe.qb.DocType("Cit Event")

	query = (
		frappe.qb.from_(Attendee)
		.join(SignUp)
		.on((SignUp.name == Attendee.parent) & (Attendee.parenttype == "Cit Event Sign-Up"))
		.join(Event)
		.on(Event.name == SignUp.event)
		.select(
			SignUp.name.as_("sign_up"),
			SignUp.event,
			Event.church,
			Attendee.name.as_("attendee"),
			Attendee.attendee_name,
			Attendee.person,
			Attendee.selection,
			SignUp.status,
			SignUp.amount_due,
			SignUp.amount_paid,
			SignUp.payment_status,
		)
		.orderby(Event.start_date)
		.orderby(SignUp.creation)
		.orderby(Attendee.idx)
	)
	if filters.event:
		query = query.where(SignUp.event == filters.event)
	if filters.status:
		query = query.where(SignUp.status == filters.status)
	return scoped(query, Event, filters).run(as_dict=True)


def add_answers(data: list[dict]) -> None:
	"""Put each attendee's answers in the question columns."""
	if not data:
		return
	# church-scope: the answers of the attendee rows read above, which are scoped by their Event
	answers = frappe.get_all(
		"Cit Question Answer",
		filters={"parenttype": "Cit Event Sign-Up", "attendee": ("in", [row.attendee for row in data])},
		fields=["attendee", "question", "answer"],
	)
	by_attendee = {row.attendee: row for row in data}
	for answer in answers:
		by_attendee[answer.attendee][ANSWER_COLUMN.format(answer.question)] = answer.answer
