import json

import frappe
from frappe import _
from frappe.query_builder.functions import Count
from frappe.utils import getdate

from churchit.church_scope import scoped
from churchit.dashboard import bucket_label, time_buckets


@frappe.whitelist(methods=["GET", "POST"])
def get(
	chart_name: str | None = None,
	chart: str | dict | None = None,
	no_cache: bool | int | None = None,
	filters: str | list | dict | None = None,
	from_date: str | None = None,
	to_date: str | None = None,
	timespan: str | None = None,
	time_interval: str | None = None,
	**kwargs,
) -> dict:
	"""Dashboard chart data: the Life Events of one type per period, of people the caller may see. Reads only.

	The event type comes from the chart's own filters, so one source serves
	the baptism and membership charts alike. The period is the one the user
	picked, else the chart's own.
	"""
	frappe.has_permission("Cit Person", "report", throw=True)
	if chart_name:
		chart_doc = frappe.get_doc("Dashboard Chart", chart_name)
		timespan, time_interval = timespan or chart_doc.timespan, time_interval or chart_doc.time_interval
	time_interval = time_interval or "Monthly"

	event_type = event_type_filter(filters)
	buckets = time_buckets(timespan or "Last Year", time_interval, from_date, to_date)
	per_day = count_events_per_day(event_type, buckets[0][0], buckets[-1][1]) if buckets else {}
	return {
		"labels": [bucket_label(start, time_interval) for start, _ in buckets],
		"datasets": [{"name": event_type, "values": [sum_days(per_day, s, e) for s, e in buckets]}],
	}


def event_type_filter(filters):
	rows = json.loads(filters) if isinstance(filters, str) else (filters or [])
	for row in rows:
		if row[1] == "event_type":
			return row[3]
	frappe.throw(_("The chart's filters must name an event_type."))


def count_events_per_day(event_type, start, end) -> dict:
	"""One grouped query over the whole range: the events of the type on each day."""
	Person = frappe.qb.DocType("Cit Person")
	LifeEvent = frappe.qb.DocType("Cit Life Event")
	query = (
		frappe.qb.from_(LifeEvent)
		.join(Person)
		.on((LifeEvent.parent == Person.name) & (LifeEvent.parenttype == "Cit Person"))
		.select(LifeEvent.date, Count("*"))
		.where((LifeEvent.event_type == event_type) & LifeEvent.date.between(start, end))
		.groupby(LifeEvent.date)
	)
	return {getdate(day): total for day, total in scoped(query, Person, {}).run()}


def sum_days(per_day: dict, start, end) -> int:
	return sum(total for day, total in per_day.items() if start <= day <= end)
