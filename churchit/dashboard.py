import frappe
from frappe import _
from frappe.desk.doctype.number_card.number_card import get_result
from frappe.desk.query_report import get_report_doc
from frappe.query_builder.functions import Count, Sum
from frappe.utils import (
	add_days,
	add_months,
	add_to_date,
	cint,
	formatdate,
	get_first_day,
	get_first_day_of_week,
	get_last_day,
	get_quarter_ending,
	get_quarter_start,
	get_year_ending,
	get_year_start,
	getdate,
)

from churchit.church_people import smart_lists
from churchit.church_scope import church_query_filters, scoped


@frappe.whitelist(methods=["GET", "POST"])
def count_weekly_attendance() -> dict:
	"""Number card: the attendance totals of this week's Functions so far, in the reader's churches. Reads only.

	The week starts on the site's first day of the week, as the Weekly Metrics rows and the Attendance by Week
	chart do, and `attendance_total` is the one counted rule.
	"""
	frappe.has_permission("Function", "report", throw=True)
	today = getdate()
	week_start = get_first_day_of_week(today)

	Function = frappe.qb.DocType("Function")
	query = (
		frappe.qb.from_(Function)
		.select(Sum(Function.attendance_total))
		.where(Function.start_date[week_start:today] & (Function.auto_repeat == 0))
	)

	return {
		"value": cint(scoped(query, Function, {}).run()[0][0]),
		"fieldtype": "Int",
		"route": ["List", "Function"],
		"route_options": {"start_date": ["between", [str(week_start), str(today)]], "auto_repeat": 0},
	}


@frappe.whitelist(methods=["GET", "POST"])
def count_people(filters: str | list | dict | None = None) -> dict:
	"""Number card: people matching the card's filters in the reader's churches. Reads only."""
	return count_in_readers_churches("Person", filters)


@frappe.whitelist(methods=["GET", "POST"])
def count_families(filters: str | list | dict | None = None) -> dict:
	"""Number card: families matching the card's filters in the reader's churches. Reads only."""
	return count_in_readers_churches("Family", filters)


def count_people_in_list(report_name: str) -> dict:
	"""Number card: people a saved Person list shows in the reader's churches; the card opens that list."""
	report = frappe.get_cached_doc("Report", report_name)
	if not report.is_permitted():
		frappe.throw(_("You cannot open {0}.").format(report_name), frappe.PermissionError)

	if report.report_type == smart_lists.CUSTOM_REPORT:
		get_report_doc(report_name)  # the rights on the report it was saved from
		people = smart_lists.get_report_people(report)
		return {
			"value": len(people),
			"fieldtype": "Int",
			"route": ["query-report", report_name],
			"route_options": {},
		}

	count = count_in_readers_churches("Person", frappe.parse_json(report.json).get("filters"))
	count["route"] = ["List", "Person", "Report", report_name]
	count["route_options"] = {field: list(condition) for field, condition in church_query_filters({}).items()}
	return count


def total_of_saved_list(report_name: str, function: str = "Count", field: str | None = None) -> dict:
	"""Number card: the count, or the *function* of *field*, of what a saved Report Builder list shows.

	The card opens that list, which keeps its own filters, so a click puts no filter on the plain list. A
	reader who may not open the list still sees the number, read with their own permissions.
	"""
	report = frappe.get_cached_doc("Report", report_name)
	doctype = report.ref_doctype
	card = frappe._dict(document_type=doctype, function=function, aggregate_function_based_on=field)
	total = {
		"value": get_result(card, frappe.parse_json(report.json).get("filters")),
		"fieldtype": frappe.get_meta(doctype).get_field(field).fieldtype if field else "Int",
	}
	if report.is_permitted():
		total["route"] = ["List", doctype, "Report", report_name]
	return total


def count_in_readers_churches(doctype, filters):
	"""Count *doctype* like a Document Type card would, but only in the reader's churches.

	Every church reads the people directory, so Frappe's own count totals the
	whole organisation for a branch.
	"""
	frappe.has_permission(doctype, "report", throw=True)
	scope = church_query_filters({})
	rows = [
		*(frappe.parse_json(filters) or []),
		*([doctype, field, *condition] for field, condition in scope.items()),
	]
	# A child table filter joins one row per match, so count each record once.
	distinct_records = Count(frappe.qb.DocType(doctype).name).distinct()
	return {
		"value": frappe.qb.get_query(
			doctype, filters=rows, fields=[distinct_records], db_query_compat=True
		).run()[0][0],
		"fieldtype": "Int",
		"route": ["List", doctype],
		"route_options": {row[1]: [row[2], row[3]] for row in rows},
	}


def time_buckets(timespan, time_interval, from_date, to_date):
	today = getdate()
	if timespan == "Select Date Range" and from_date and to_date:
		start, end = getdate(from_date), getdate(to_date)
	else:
		end = today
		start_map = {
			"Last 5 Years": add_to_date(today, years=-5, as_datetime=False),
			"Last Year": add_to_date(today, years=-1, as_datetime=False),
			"Last Quarter": add_months(today, -3),
			"Last Month": add_months(today, -1),
			"Last Week": add_days(today, -7),
		}
		start = getdate(start_map.get(timespan, add_to_date(today, years=-1, as_datetime=False)))

	step_map = {
		"Daily": lambda d: (d, d),
		"Weekly": lambda d: (get_first_day_of_week(d), add_days(get_first_day_of_week(d), 6)),
		"Monthly": lambda d: (get_first_day(d), get_last_day(d)),
		"Quarterly": lambda d: (getdate(get_quarter_start(d)), getdate(get_quarter_ending(d))),
		"Yearly": lambda d: (getdate(get_year_start(d)), getdate(get_year_ending(d))),
	}
	step = step_map.get(time_interval, step_map["Monthly"])
	advance = {
		"Daily": lambda d: add_days(d, 1),
		"Weekly": lambda d: add_days(d, 7),
		"Monthly": lambda d: add_months(d, 1),
		"Quarterly": lambda d: add_months(d, 3),
		"Yearly": lambda d: add_to_date(d, years=1, as_datetime=False),
	}.get(time_interval, lambda d: add_months(d, 1))

	cursor = step(start)[0]
	buckets = []
	while cursor <= end:
		bucket_start, bucket_end = step(cursor)
		buckets.append((bucket_start, bucket_end))
		cursor = advance(cursor)
	return buckets


def bucket_label(start, time_interval):
	if time_interval == "Daily":
		return formatdate(start, "d MMM")
	if time_interval == "Weekly":
		return formatdate(start, "d MMM")
	if time_interval == "Quarterly":
		quarter = (start.month - 1) // 3 + 1
		return _("Q{0} {1}", context="Chart label: quarter and year").format(quarter, start.year)
	if time_interval == "Yearly":
		return str(start.year)
	return formatdate(start, "MMM YYYY")
