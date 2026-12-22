# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""What changed about a person, for lists and automations to act on.

An app subscribes in its hooks.py, with dotted paths to its handlers:

	churchit_people_events = {"membership_changed": ["my_app.people.on_membership_changed"]}

A handler runs in a background job after the save commits, and receives ``(person, **data)``. One job runs the
handlers of all the events of a transaction, in the order they happened, and a handler that fails is logged and
stops none of the others:

- `membership_changed`: field (one of `membership.TRACKED_FIELDS`), old, new
- `life_event_added`: event_type, date. An import adds no Wedding event: an imported marriage is history,
  so it starts no follow-up card.
- `person_deceased`: date

A date is a ``datetime.date`` or None; an empty value is None.
"""

import frappe
from frappe.utils import getdate

from churchit.cit_people.derived import WEDDING
from churchit.cit_people.membership import TRACKED_FIELDS

HOOK = "churchit_people_events"
MEMBERSHIP_CHANGED = "membership_changed"
LIFE_EVENT_ADDED = "life_event_added"
PERSON_DECEASED = "person_deceased"


def emit(event: str, person: str, **data) -> None:
	"""Run each handler of *event* for *person* in the background, once this transaction commits.

	Install, patches and migrate emit nothing: they move stored data rather than record what happened to a person.
	"""
	if frappe.flags.in_install or frappe.flags.in_patch or frappe.flags.in_migrate:
		return
	handlers = frappe.get_hooks(HOOK, {}).get(event, [])
	if not handlers:
		return
	if frappe.flags.people_event_calls is None:
		frappe.flags.people_event_calls = []
		frappe.db.after_commit.add(enqueue_queued)
		frappe.db.after_rollback.add(lambda: frappe.flags.pop("people_event_calls", None))
	frappe.flags.people_event_calls.extend((handler, person, data) for handler in handlers)


def enqueue_queued() -> None:
	"""After the commit: queue one job for the handler calls of the events this transaction emitted."""
	if calls := frappe.flags.pop("people_event_calls", None):
		frappe.enqueue(run_handlers, calls=calls)


def run_handlers(calls: list[tuple[str, str, dict]]) -> None:
	"""Background job: run each ``(handler, person, data)`` in order, each in its own transaction.

	A handler that fails is rolled back, with whatever it queued after the commit, and logged; the next one still runs.
	"""
	for handler, person, data in calls:
		try:
			run_handler(handler, person, data)
		except Exception:
			frappe.db.rollback()
			frappe.log_error(f"People event handler {handler} failed")
		frappe.db.commit()  # nosemgrep: frappe-manual-commit (keep each handler's work)


def run_handler(handler: str, person: str, data: dict) -> None:
	"""Call *handler* with *person* and the event's *data*. A job queued before an upgrade also runs it.

	The data travels as one dict so its keys cannot clash with `frappe.enqueue`'s own arguments.
	"""
	frappe.get_attr(handler)(person, **data)


def emit_changes(person) -> None:
	"""Emit an event for each change this save made to *person*.

	A new person changes from nothing, so the membership fields they start with and each of their life events count.
	"""
	before = person.get_doc_before_save() or frappe._dict(life_events=[])
	for field in TRACKED_FIELDS:
		old, new = before.get(field) or None, person.get(field) or None
		if old != new:
			emit(MEMBERSHIP_CHANGED, person.name, field=field, old=old, new=new)

	earlier = {row.name for row in before.life_events}
	for row in person.life_events:
		if row.name in earlier or (frappe.flags.in_import and row.event_type == WEDDING):
			continue
		emit(LIFE_EVENT_ADDED, person.name, event_type=row.event_type, date=as_date(row.date))

	if person.is_deceased and not before.is_deceased:
		emit(PERSON_DECEASED, person.name, date=as_date(person.deceased_date))


def as_date(value):
	"""*value* as a date, or None when it is empty."""
	return getdate(value) if value else None
