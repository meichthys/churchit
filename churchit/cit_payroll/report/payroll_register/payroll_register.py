# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

from collections import Counter
from datetime import date

import frappe
from frappe import _
from frappe.utils import add_days, add_months, flt, formatdate, get_last_day, getdate
from pypika import Order

from churchit.church_scope import get_church_columns, scoped
from churchit.cit_payroll.access import EDITOR
from churchit.cit_payroll.lines import KINDS, clean_text
from churchit.cit_payroll.packs import get_pack
from churchit.cit_payroll.run_view import SUMS
from churchit.cit_payroll.year_totals import get_item_key
from churchit.utils import set_report_link_titles

PAYDAY, MONTH, QUARTER, YEAR = "Payday", "Month", "Quarter", "Year"
# The months of a period, counted from the first day of the tax year.
MONTHS = {MONTH: 1, QUARTER: 3, YEAR: 12}
# Frappe shows the name of a column as HTML, and an item is a typed text.
WITHOUT_MARKUP = str.maketrans({"<": "(", ">": ")", '"': "'"})


def execute(filters=None):
	refuse_a_background_run()
	filters = frappe._dict(filters or {})
	slips = get_slips(filters)
	lines = get_lines([slip.name for slip in slips])
	items = get_items([line for slip in slips for line in lines.get(slip.name, [])])
	rows, taxed_pay = {}, {}
	for slip in slips:
		slip.taxed_pay = get_pack(slip.employer).get_taxed_pay(lines.get(slip.name, []))
		taxed_pay.update(slip.taxed_pay)
		add_slip(rows, slip, get_period(slip, filters), lines.get(slip.name, []))
	if filters.show == YEAR and EDITOR in frappe.get_roles():
		add_year_forms(rows, slips)
	data = get_sorted_rows(rows)
	has_taxable_pay = any(slip.taxable_pay for slip in slips)
	columns = [*get_columns(filters, items, has_taxable_pay, list(taxed_pay)), *get_church_columns(filters)]
	set_report_link_titles(columns, data)
	return columns, data


def refuse_a_background_run():
	"""Refuse to run in a job: a background export and a prepared report keep a copy that a System Manager opens."""
	if frappe.job:
		frappe.msgprint(
			_(
				"The Payroll Register is not made in the background, because other users could open the copy. Untick Export in Background and download it again."
			),
			raise_exception=frappe.PermissionError,
			realtime=True,
		)


def get_slips(filters) -> list[frappe._dict]:
	"""The final pay slips of the chosen days, which also hold the months of the Opening runs."""
	Slip = frappe.qb.DocType("Cit Pay Slip")
	query = (
		frappe.qb.from_(Slip)
		.select(
			Slip.name,
			Slip.worker,
			Slip.worker_name,
			Slip.employer,
			Slip.church,
			Slip.payday,
			Slip.check_number,
			Slip.taxable_pay,
			*(Slip[field] for field in SUMS),
		)
		.where((Slip.docstatus == 1) & (Slip.no_regular_pay == 0))
		.orderby(Slip.payday, order=Order.desc)
		.orderby(Slip.worker_name)
		.orderby(Slip.worker)
	)
	for field in ("employer", "worker"):
		if filters.get(field):
			query = query.where(Slip[field] == filters[field])
	if filters.get("from_date"):
		query = query.where(Slip.payday >= getdate(filters.from_date))
	if filters.get("to_date"):
		query = query.where(Slip.payday <= getdate(filters.to_date))
	return scoped(query, Slip, filters).run(as_dict=True)


def get_lines(slips: list[str]) -> dict[str, list[frappe._dict]]:
	"""{pay slip: its lines} of *slips*, which the caller has read for the user's churches."""
	lines = {}
	if slips:
		for line in frappe.get_all(
			"Cit Pay Slip Line",
			filters={"parenttype": "Cit Pay Slip", "parent": ("in", slips)},
			fields=["parent", "item", "kind", "amount", "taxable_base"],
			order_by="idx",
		):
			lines.setdefault(line.parent, []).append(line)
	return lines


def get_items(lines: list[frappe._dict]) -> dict[tuple[str, str], str]:
	"""{item key: item} of all *lines*. Each becomes a column: by kind, the items on the most pay slips first."""
	items, uses = {}, Counter()
	for line in lines:
		key = get_item_key(line)
		items.setdefault(key, clean_text(line.item))
		uses[key] += 1
	return dict(sorted(items.items(), key=lambda pair: (KINDS.index(pair[0][0]), -uses[pair[0]], pair[1])))


def get_period(slip, filters) -> tuple[date, str]:
	"""The first day and the label of the row that *slip* counts in. Periods follow the employer's tax year. The
	label leaves out the days of the period that the filters leave out."""
	payday = getdate(slip.payday)
	show = filters.get("show") or PAYDAY
	if show == PAYDAY:
		return payday, formatdate(payday)
	start = get_pack(slip.employer).get_year_start(payday)
	months = MONTHS[show]
	while getdate(add_months(start, months)) <= payday:
		start = getdate(add_months(start, months))
	end = add_days(add_months(start, months), -1)
	return start, get_label(
		max(start, getdate(filters.from_date or start)), min(end, getdate(filters.to_date or end))
	)


def get_label(first: date, last: date) -> str:
	"""*first* to *last* in words, such as "2026", "January 2026" or "Jan 2026 to Mar 2026"."""
	is_in_months = first.day == 1 and last == get_last_day(last)
	if is_in_months and last == get_last_day(first):
		return formatdate(first, "MMMM yyyy")
	if is_in_months and (first.month, last.month, first.year) == (1, 12, last.year):
		return str(first.year)
	pattern = "MMM yyyy" if is_in_months else None  # a tax year can start in the middle of a month
	return _("{0} to {1}").format(formatdate(first, pattern), formatdate(last, pattern))


def add_slip(rows: dict, slip, period: tuple[date, str], lines: list) -> None:
	"""Add the amounts of *slip* to its worker's row for *period*, a new one when there is none yet."""
	start, label = period
	row = rows.setdefault(
		(start, slip.worker),
		{"period": label, "worker": slip.worker, "worker_name": slip.worker_name, "church": slip.church},
	)
	row["check_number"] = ", ".join(filter(None, [row.get("check_number"), slip.check_number]))
	for field in (*SUMS, "taxable_pay"):
		row[field] = flt(row.get(field)) + flt(slip.get(field))
	for label, amount in slip.taxed_pay.items():
		row[f"taxed: {label}"] = flt(row.get(f"taxed: {label}")) + amount
	row["cost"] = row["gross_pay"] + row["church_share"]
	for line in lines:
		field = get_item_fieldname(get_item_key(line))
		row[field] = flt(row.get(field)) + flt(line.amount)


def add_year_forms(rows: dict, slips: list) -> None:
	"""Give each of the *rows* of a year the form that its employer's pack fills in, for the link of the script."""
	employers = {slip.worker: slip.employer for slip in slips}
	for (start, worker), row in rows.items():
		if form := get_pack(employers[worker]).get_year_form(start.year):
			row["year_form"] = {**form, "year": start.year}


def get_sorted_rows(rows: dict) -> list[dict]:
	"""The *rows* of `add_slip`: the newest period first, and by name in each."""
	by_name = sorted(rows.items(), key=lambda pair: (pair[1]["worker_name"].casefold(), pair[0][1]))
	return [row for _key, row in sorted(by_name, key=lambda pair: pair[0][0], reverse=True)]


def get_item_fieldname(key: tuple[str, str]) -> str:
	return ": ".join(key)


def get_columns(filters, items: dict, has_taxable_pay: bool, taxed_pay: list[str]) -> list[dict]:
	"""The worker, the period, the sums, then one column for each item. Taxable Pay only when Churchit knows it, with the
	*taxed_pay* columns of the packs beside it."""
	show = filters.get("show") or PAYDAY
	columns = [
		# The name as text, because a download holds the ID of a link. The report's script links it to the worker.
		{"fieldname": "worker_name", "fieldtype": "Data", "label": _("Worker"), "width": 200},
		{
			"fieldname": "period",
			"fieldtype": "Data",
			"label": _(show),
			"align": "left",
			"width": {PAYDAY: 120, YEAR: 250}.get(show, 210),
		},
	]
	for field, label in (
		("gross_pay", _("Pay")),
		*([("taxable_pay", _("Taxable Pay"))] if has_taxable_pay else []),
		*((f"taxed: {label}", label) for label in taxed_pay),
		("withheld", _("Withheld")),
		("take_home_pay", _("Take-Home Pay")),
		("church_share", _("Church's Share")),
		("cost", _("Total Cost")),
	):
		columns.append({"fieldname": field, "fieldtype": "Currency", "label": label, "width": 140})

	names = [name.casefold() for name in items.values()]
	for key, name in items.items():
		label = f"{name} ({_(key[0])})" if names.count(name.casefold()) > 1 else name
		columns.append(
			{
				"fieldname": get_item_fieldname(key),
				"fieldtype": "Currency",
				"label": label.translate(WITHOUT_MARKUP),
				"width": 160,
			}
		)
	if show == PAYDAY:
		columns.append(
			{"fieldname": "check_number", "fieldtype": "Data", "label": _("Check Number"), "width": 120}
		)
	return columns
