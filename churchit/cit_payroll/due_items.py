# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The Payments and Forms list: what a pay run leaves to pay or to file.

Submitting a run makes the items that the employer's pack names (`packs`), as drafts. A draft is to do. Submitting
it records the payment with its date, and no fund moves, because the run already took the money out of the funds.
Churchit makes every item, so nobody has the right to create one.
"""

import frappe
from frappe.model.document import Document
from frappe.query_builder.functions import Sum
from frappe.utils import flt

from churchit.church_scope import scoped
from churchit.cit_payroll.packs import get_pack
from churchit.cit_payroll.periods import OPENING

DUE_ITEM = "Cit Payroll Due Item"


def create_due_items(run: Document, slips: list[Document]) -> None:
	"""Put what *run* leaves to pay or to file on the list. An Opening run was paid outside Churchit."""
	if run.run_type == OPENING:
		return
	for values in get_pack(run.employer).get_due_items(run, slips):
		item = frappe.new_doc(DUE_ITEM)
		item.update({"employer": run.employer, "church": run.church, "pay_run": run.name, **values})
		item.insert(ignore_permissions=True)


def delete_open_items(run: Document) -> None:
	"""Take what *run* left to do off the list again."""
	for item in get_items(run):
		if item.docstatus == 0:
			frappe.delete_doc(DUE_ITEM, item.name, ignore_permissions=True, delete_permanently=True)
	# Only this sees an item that somebody else put back on the list after this request began.
	frappe.db.delete(DUE_ITEM, {"pay_run": run.name, "docstatus": 0})


def get_items(run: Document) -> list[frappe._dict]:
	"""The items of *run* that are to do or done, in the order they were made."""
	# church-scope: the items of one run, whose church the caller has checked
	return frappe.get_all(
		DUE_ITEM,
		filters={"pay_run": run.name, "docstatus": ("<", 2)},
		fields=[
			"name",
			"docstatus",
			"item_type",
			"title",
			"amount",
			"due_date",
			"done_on",
			"confirmation_number",
		],
		order_by="creation, name",
	)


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
