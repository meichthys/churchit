import frappe
from frappe import _
from frappe.query_builder.functions import Sum
from frappe.utils import add_days

from churchit.church_scope import get_church_columns, scoped
from churchit.utils import set_report_link_titles


def execute(filters=None):
	columns = [*get_columns(), *get_church_columns(filters)]
	data = get_data(filters)
	set_report_link_titles(columns, data)
	return columns, data


def get_columns():
	return [
		{"fieldname": "fund", "fieldtype": "Link", "label": _("Fund"), "options": "Cit Fund", "width": 220},
		{"fieldname": "income", "fieldtype": "Currency", "label": _("Income"), "width": 140},
		{"fieldname": "expense", "fieldtype": "Currency", "label": _("Expense"), "width": 140},
		{"fieldname": "net", "fieldtype": "Currency", "label": _("Net"), "width": 140},
	]


def get_data(filters=None):
	from_date = (filters or {}).get("from_date") or frappe.utils.add_months(frappe.utils.nowdate(), -12)
	to_date = (filters or {}).get("to_date") or frappe.utils.nowdate()

	Donation = frappe.qb.DocType("Cit Donation")
	Collection = frappe.qb.DocType("Cit Collection")
	Expense = frappe.qb.DocType("Cit Expense")

	income_query = (
		frappe.qb.from_(Donation)
		.join(Collection)
		.on(Collection.name == Donation.parent)
		.select(Donation.fund, Sum(Donation.amount).as_("total"))
		.where(
			(Collection.docstatus == 1)
			& (Collection.date >= from_date)
			& (Collection.date < add_days(to_date, 1))
		)
		.groupby(Donation.fund)
	)
	income = {r["fund"]: r["total"] for r in scoped(income_query, Collection, filters).run(as_dict=True)}

	expense_query = (
		frappe.qb.from_(Expense)
		.select(Expense.associated_fund.as_("fund"), Sum(Expense.amount).as_("total"))
		.where((Expense.docstatus == 1) & (Expense.date >= from_date) & (Expense.date < add_days(to_date, 1)))
		.groupby(Expense.associated_fund)
	)
	expenses = {r["fund"]: r["total"] for r in scoped(expense_query, Expense, filters).run(as_dict=True)}

	funds = sorted(set(income) | set(expenses))
	# church-scope: only the church of funds the scoped queries above already found
	churches = dict(
		frappe.get_all("Cit Fund", filters={"name": ("in", funds)}, fields=["name", "church"], as_list=True)
	)
	rows = []
	for f in funds:
		inc = income.get(f, 0) or 0
		exp = expenses.get(f, 0) or 0
		rows.append({"fund": f, "church": churches.get(f), "income": inc, "expense": exp, "net": inc - exp})
	return rows
