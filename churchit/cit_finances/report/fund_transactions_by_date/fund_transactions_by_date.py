import frappe
from frappe import _
from pypika import Order

from churchit.church_scope import get_church_columns, scoped
from churchit.query import Date
from churchit.utils import set_report_link_titles


def execute(filters=None):
	columns = [*get_columns(), *get_church_columns(filters)]
	data = get_data(filters)
	set_report_link_titles(columns, data)
	return columns, data


def get_columns():
	return [
		{"fieldname": "fund", "fieldtype": "Data", "label": _("Fund"), "width": 200},
		{"fieldname": "amount", "fieldtype": "Currency", "label": _("Amount"), "width": 120},
		{"fieldname": "notes", "fieldtype": "Data", "label": _("Notes"), "width": 300},
		{"fieldname": "date", "fieldtype": "Datetime", "label": _("Date"), "width": 150},
		{
			"fieldname": "source_type",
			"fieldtype": "Link",
			"label": _("Source Type"),
			"options": "DocType",
			"width": 120,
		},
		{
			"fieldname": "source",
			"fieldtype": "Dynamic Link",
			"label": _("Source"),
			"options": "source_type",
			"width": 150,
		},
	]


def get_data(filters):
	filters = filters or {}
	from_date = filters.get("from_date")
	to_date = filters.get("to_date")

	Fund = frappe.qb.DocType("Cit Fund")
	Transaction = frappe.qb.DocType("Cit Financial Transaction")

	query = (
		frappe.qb.from_(Fund)
		.join(Transaction)
		.on(Transaction.parent == Fund.name)
		.select(
			Fund.fund,
			Fund.church,
			Transaction.amount,
			Transaction.notes,
			Transaction.date,
			Transaction.source_type,
			Transaction.source,
		)
		.where(Transaction.parenttype == "Cit Fund")
		.orderby(Fund.fund)
		.orderby(Transaction.date, order=Order.desc)
	)

	if from_date:
		query = query.where(Date(Transaction.date) >= from_date)
	if to_date:
		query = query.where(Date(Transaction.date) <= to_date)

	return scoped(query, Fund, filters).run(as_dict=True)
