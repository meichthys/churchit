# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The Payments and Forms list: what a pay run leaves to pay or to file.

Submitting a run makes the items that the employer's pack names (`packs`), as drafts. A draft is to do. Submitting
it records the payment with its date, and no fund moves, because the run already took the money out of the funds.
Churchit makes every item, so nobody has the right to create one.

A form about more than one run, or about a worker, belongs to no run. Its `form_key` finds it again (`packs.Form`).
"""

import frappe
from frappe.model.document import Document
from frappe.query_builder.functions import Sum
from frappe.utils import add_years, flt, getdate

from churchit.church_scope import scoped
from churchit.cit_payroll.packs import CALCULATE, Form, RecordOnly, get_pack
from churchit.cit_payroll.periods import OPENING

DUE_ITEM = "Cit Payroll Due Item"
FIELDS = (
	"name",
	"docstatus",
	"item_type",
	"title",
	"amount",
	"due_date",
	"note",
	"form_key",
	"done_on",
	"confirmation_number",
)


def create_due_items(run: Document, slips: list[Document]) -> None:
	"""Put what *run* leaves to pay or to file on the list. An Opening run was paid outside Churchit."""
	if run.run_type == OPENING:
		return
	pack = get_pack(run.employer)
	for values in pack.get_due_items(run, slips):
		item = frappe.new_doc(DUE_ITEM)
		item.update({"employer": run.employer, "church": run.church, "pay_run": run.name, **values})
		item.insert(ignore_permissions=True)
	update_forms(run.employer, pack.get_forms_of_run(run))


def delete_open_items(run: Document) -> None:
	"""Take what *run* left to do off the list again."""
	# church-scope: the items of one run, whose church the caller has checked
	for name in frappe.get_all(DUE_ITEM, filters={"pay_run": run.name, "docstatus": 0}, pluck="name"):
		frappe.delete_doc(DUE_ITEM, name, ignore_permissions=True, delete_permanently=True)
	# Only this sees an item that somebody else put back on the list after this request began.
	frappe.db.delete(DUE_ITEM, {"pay_run": run.name, "docstatus": 0})
	update_forms(run.employer, get_pack(run.employer).get_forms_of_run(run))


def update_forms(employer: str, forms: list[Form]) -> None:
	"""Put the *forms* that *employer* has to file on the list, and take off the open ones that it no longer has to."""
	added_on = getdate(frappe.db.get_value("Cit Payroll Employer", employer, "creation"))
	for form in forms:
		filters = {"employer": employer, "form_key": form.key}
		open_item = frappe.db.get_value(DUE_ITEM, {**filters, "docstatus": 0}, for_update=True)
		if open_item and not form.is_needed:
			frappe.delete_doc(DUE_ITEM, open_item, ignore_permissions=True, delete_permanently=True)
		elif open_item:
			item = frappe.get_doc(DUE_ITEM, open_item)
			item.update({"title": form.title, "due_date": form.due_date, "note": form.note})
			item.save(ignore_permissions=True)
		elif form.is_needed and form.due_date >= added_on and not is_filed(filters, form):
			item = frappe.new_doc(DUE_ITEM)
			item.update({**filters, "item_type": "Form", "title": form.title})
			item.update({"due_date": form.due_date, "note": form.note})
			item.insert(ignore_permissions=True)


def is_filed(filters: dict, form: Form) -> bool:
	"""True once *form* is recorded as done, even by somebody else after this request began."""
	since = {"done_on": (">=", form.filed_since)} if form.filed_since else {}
	return bool(frappe.db.get_value(DUE_ITEM, {**filters, **since, "docstatus": 1}, for_update=True))


def update_open_items(employer: Document, before: Document) -> None:
	"""Bring what is still open in line with the answers of *employer*, which were those of *before* until now."""
	if employer.calculation != CALCULATE:
		# church-scope: the forms of one employer, which the user has just saved
		for name in frappe.get_all(
			DUE_ITEM,
			filters={"employer": employer.name, "form_key": ("is", "set"), "docstatus": 0},
			pluck="name",
		):
			frappe.delete_doc(DUE_ITEM, name, ignore_permissions=True, delete_permanently=True)
		return

	pack, pack_before = get_pack(employer), get_pack(before)
	forms = {}
	# church-scope: the runs of one employer, which the user has just saved
	for name in frappe.get_all(
		"Cit Pay Run",
		filters={
			"employer": employer.name,
			"docstatus": 1,
			"run_type": ("!=", OPENING),
			"payday": (">=", add_years(getdate(), -1)),
		},
		pluck="name",
	):
		run = frappe.get_doc("Cit Pay Run", name)
		forms.update({form.key: form for form in pack.get_forms_of_run(run)})
		update_due_dates(run, pack, pack_before)
	update_forms(employer.name, list(forms.values()))


def update_due_dates(run: Document, pack: RecordOnly, pack_before: RecordOnly) -> None:
	"""Give the open payments of *run* the dates of *pack*, where they are others than those of *pack_before*. A date
	that somebody typed stays."""
	# church-scope: the payments of one run, whose church the caller has checked
	for item in frappe.get_all(
		DUE_ITEM,
		filters={"pay_run": run.name, "item_type": "Payment", "docstatus": 0},
		fields=["name", "title", "due_date"],
	):
		due_date = pack.get_payment_help(item.title, run).get("due_date")
		old_date = pack_before.get_payment_help(item.title, run).get("due_date")
		if due_date != old_date and item.due_date == old_date:
			frappe.get_doc(DUE_ITEM, item.name).update({"due_date": due_date}).save(ignore_permissions=True)


def get_items(run: Document, pack: RecordOnly) -> list[frappe._dict]:
	"""The items of *run* that are to do or done, in the order they were made, and the forms that it counts in. A
	payment says in `together` what it covers of other runs."""
	# church-scope: the items of one run, whose church the caller has checked
	items = frappe.get_all(
		DUE_ITEM,
		filters={"pay_run": run.name, "docstatus": ("<", 2)},
		fields=FIELDS,
		order_by="creation, name",
	)
	for item in items:
		item.together = get_together({**item, "employer": run.employer, "pay_run": run.name}, pack)
	keys = [form.key for form in pack.get_forms_of_run(run)]
	if keys:
		# church-scope: the forms of this run's own employer
		items += frappe.get_all(
			DUE_ITEM,
			filters={"employer": run.employer, "form_key": ("in", keys), "docstatus": ("<", 2)},
			fields=FIELDS,
			order_by="due_date, name",
		)
	return items


def get_together(item: dict, pack: RecordOnly) -> list[frappe._dict]:
	"""What other runs still owe to the payee of the open payment *item* for the same day, by payday."""
	if not pack.combines_payments or item["item_type"] != "Payment" or item.get("docstatus"):
		return []
	# church-scope: the payments of one employer, whose church the caller has checked
	return frappe.get_all(
		DUE_ITEM,
		filters={
			"employer": item["employer"],
			"item_type": "Payment",
			"title": item["title"],
			"due_date": item.get("due_date") or ("is", "not set"),
			"pay_run": ("!=", item["pay_run"]),
			"docstatus": 0,
		},
		fields=["name", "amount", "pay_run.payday as payday"],
		order_by="payday, name",
	)


def get_money_owed_rows(run: Document, slips: list[Document], pack: RecordOnly) -> list[dict]:
	"""The payments that submitting the draft *run* adds to the list, each with what is owed in all for that day."""
	rows = []
	for item in pack.get_due_items(run, slips):
		if item["item_type"] != "Payment":
			continue
		others = get_together({**item, "employer": run.employer, "pay_run": run.name}, pack)
		rows.append(
			{
				"owed_to": item["title"],
				"amount": item["amount"],
				"total_due": flt(item["amount"]) + sum(flt(other.amount) for other in others),
				"due_date": item.get("due_date"),
				"paydays": [other.payday for other in others],
			}
		)
	return rows


def has_recorded_item(run: Document) -> bool:
	"""True once a payment or a form of *run* is recorded as done. Recording one does not save the run, so this
	reads past the state that the request began with."""
	is_canceling = run.docstatus == 2
	return bool(frappe.db.get_value(DUE_ITEM, {"pay_run": run.name, "docstatus": 1}, for_update=is_canceling))


@frappe.whitelist(methods=["GET", "POST"])
def get_money_owed(filters: str | dict | None = None) -> dict:
	"""The withheld money and the church's share that the user's churches still have to send, for a number card. Reads only."""
	frappe.has_permission(DUE_ITEM, "report", throw=True)
	DueItem = frappe.qb.DocType(DUE_ITEM)
	query = frappe.qb.from_(DueItem).select(Sum(DueItem.amount)).where(DueItem.docstatus == 0)
	owed = scoped(query, DueItem, frappe.parse_json(filters) or {}).run()[0][0]
	return {"value": flt(owed), "fieldtype": "Currency", "route": ["List", DUE_ITEM]}
