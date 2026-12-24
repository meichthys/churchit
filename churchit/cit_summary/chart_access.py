# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""A heatmap chart that counts only the records the user may read.

Frappe reads the records of every other chart as the user, but those of a heatmap without a permission check.
Remove the module and its hooks once Frappe 16 reads a heatmap with `get_list`, as its next version does.
"""

from collections import Counter
from datetime import datetime
from typing import Any

import frappe
from frappe.desk.doctype.dashboard_chart import dashboard_chart
from frappe.model.document import Document
from frappe.utils import cint, flt, get_timestamp, getdate
from frappe.utils.dashboard import cache_source


@frappe.whitelist(methods=["GET", "POST"])
def get_chart(
	chart_name: str | None = None,
	chart: str | dict[str, Any] | None = None,
	no_cache: bool | int | None = None,
	filters: str | list | dict[str, Any] | None = None,
	from_date: str | datetime | None = None,
	to_date: str | datetime | None = None,
	timespan: str | None = None,
	time_interval: str | None = None,
	heatmap_year: str | int | None = None,
	refresh: bool | int | None = None,
) -> dict | None:
	"""The data of a chart. Reads only.

	It replaces Frappe's `dashboard_chart.get` (override_whitelisted_methods), which the chart widget posts.
	"""
	shown = get_settings(chart_name, chart)
	is_heatmap = shown.type == "Heatmap" and shown.chart_type != "Group By"
	get_data = get_heatmap if is_heatmap else dashboard_chart.get
	return get_data(
		chart_name=chart_name,
		chart=chart,
		no_cache=no_cache,
		filters=filters,
		from_date=from_date,
		to_date=to_date,
		timespan=timespan,
		time_interval=time_interval,
		heatmap_year=heatmap_year,
		refresh=refresh,
	)


def get_settings(chart_name: str | None, chart: Document | str | dict | None) -> Document | frappe._dict:
	"""The saved chart *chart_name*, or the settings of a chart that is not saved."""
	return (
		frappe.get_doc("Dashboard Chart", chart_name)
		if chart_name
		else frappe._dict(frappe.parse_json(chart))
	)


@cache_source
def get_heatmap(chart_name=None, chart=None, filters=None, heatmap_year=None, **_dates) -> dict:
	"""The points of a heatmap for one year, {the midnight a day starts at: its value}, read as the user."""
	chart = get_settings(chart_name, chart)
	doctype, day, value = chart.document_type, chart.based_on, chart.value_based_on or "1"
	year = cint(heatmap_year or chart.heatmap_year) or getdate().year
	rows = frappe.get_list(
		doctype,
		filters=[
			*(frappe.parse_json(filters) or frappe.parse_json(chart.filters_json) or []),
			[doctype, "docstatus", "<", 2],
			[doctype, day, ">=", f"{year}-01-01"],
			[doctype, day, "<", f"{year + 1}-01-01"],
		],
		fields=[day, {"SUM": value}, {"COUNT": value}],
		group_by=day,
		order_by=day,
		as_list=True,
		parent_doctype=chart.parent_document_type,
	)
	if rows and len(rows[0]) < 3:  # Frappe leaves out a field that the user may not read
		raise frappe.PermissionError

	totals, counts = Counter(), Counter()
	for moment, total, count in rows:
		start = int(get_timestamp(moment))
		totals[start] += flt(total)
		counts[start] += count
	points = {
		"Sum": totals,
		"Count": counts,
		"Average": {start: totals[start] / (counts[start] or 1) for start in totals},
	}[chart.chart_type]
	return {"labels": [], "dataPoints": dict(points)}
