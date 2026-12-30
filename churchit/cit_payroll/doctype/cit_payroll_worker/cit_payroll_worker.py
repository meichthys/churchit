# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

from dataclasses import replace

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt, formatdate, getdate

from churchit.church_scope import refuse_another_churches_parent
from churchit.cit_payroll.due_items import update_forms
from churchit.cit_payroll.lines import PAY, clean_text
from churchit.cit_payroll.packs import get_pack
from churchit.cit_payroll.posting import refuse_another_churches_funds
from churchit.cit_payroll.regular_pay import get_checked_on, get_key, get_newest_rows, part_renamed_rows
from churchit.cit_people.contact_cards import get_address_holder
from churchit.contacts import primary_address

TAX_ID_DIGITS = 4
# Field of a worker: field of an Address
ADDRESS_FIELDS = {
	"address_line_1": "address_line1",
	"address_line_2": "address_line2",
	"city": "city",
	"state": "state",
	"postal_code": "pincode",
	"country": "country",
}


class CitPayrollWorker(Document):
	"""A person whom one employer pays. It has no link to a Person, whose name can change or be removed."""

	def onload(self):
		rows = get_newest_rows(self, getdate()).values()
		self.set_onload("rows_counting_today", [row.name for row in rows])

	def validate(self):
		refuse_another_churches_parent(
			self, "employer", _("{0} belongs to another church, so only that church can add workers to it.")
		)
		refuse_another_churches_funds(self, (row.expense_type for row in self.regular_pay))
		self.refuse_an_end_before_the_start()
		self.keep_only_the_last_digits()
		if before := self.get_doc_before_save():
			part_renamed_rows(self, {row.name: get_key(row) for row in before.regular_pay})
		self.refuse_two_rows_from_one_day()
		self.refuse_a_wrong_rate()
		self.note_checked_rows()

	def on_update(self):
		if self.has_value_changed("start_date") or self.has_value_changed("legal_name"):
			update_forms(self.employer, get_pack(self.employer).get_forms_of_worker(self))

	def on_trash(self):
		"""Take what the church would still have to file about this worker off the list."""
		forms = get_pack(self.employer).get_forms_of_worker(self)
		update_forms(self.employer, [replace(form, is_needed=False) for form in forms])

	def refuse_an_end_before_the_start(self):
		is_changed = self.has_value_changed("start_date") or self.has_value_changed("end_date")
		if is_changed and self.end_date and getdate(self.end_date) < getdate(self.start_date):
			frappe.throw(_("The End Date cannot be before the Start Date."))

	def keep_only_the_last_digits(self):
		"""Refuse a full tax ID, which nothing in Churchit needs."""
		ending = "".join(character for character in self.tax_id_ending or "" if character.isalnum())
		if len(ending) > TAX_ID_DIGITS:
			frappe.throw(_("Type only the last {0} digits of the tax ID.").format(TAX_ID_DIGITS))
		self.tax_id_ending = ending

	def refuse_two_rows_from_one_day(self):
		seen = set()
		for row in self.regular_pay:
			row.item, row.owed_to = clean_text(row.item), clean_text(row.owed_to)
			row.rate = flt(row.rate)  # a blank one is not another rate than the 0 in the database
			key = (*get_key(row), getdate(row.from_date))
			if key in seen:
				frappe.throw(
					_("Regular Pay has two rows for {0} from {1}. Keep one of them.").format(
						frappe.bold(row.item), formatdate(row.from_date)
					)
				)
			seen.add(key)

	def refuse_a_wrong_rate(self):
		for row in self.regular_pay:
			if flt(row.rate) and (flt(row.amount) or row.kind != PAY):
				frappe.throw(
					_(
						"Type an amount or an Hourly Rate for {0}, not both. Only pay has an Hourly Rate."
					).format(frappe.bold(row.item))
				)

	def note_checked_rows(self):
		"""A row that somebody types or changes is checked with it, and no longer moves with a pay run."""
		for row in self.regular_pay:
			if row.is_new() or any(
				row.has_value_changed(field) for field in ("amount", "rate", "from_date", "item", "kind")
			):
				row.checked_on = get_checked_on(getdate(row.from_date))
				if not self.flags.from_pay_run:
					row.typed_on_run = None


@frappe.whitelist(methods=["GET"])
def get_name_and_address(person: str) -> dict:
	"""The full name and the home address of *person*, or of their family, for a new worker. Reads only."""
	frappe.has_permission("Cit Payroll Worker", "create", throw=True)
	source = frappe.get_doc("Cit Person", person)
	source.check_permission("read")

	names = (source.first_name, source.middle_name, source.last_name)
	addresses = frappe.get_list(
		"Address",
		filters={"name": primary_address(get_address_holder(source))},
		fields=list(ADDRESS_FIELDS.values()),
	)
	address = addresses[0] if addresses else {}
	values = {field: address.get(column) for field, column in ADDRESS_FIELDS.items()}
	if not address:
		del values["country"]  # the form already has the country of the church
	return {"legal_name": " ".join(name for name in names if name), **values}


@frappe.whitelist(methods=["GET"])
def get_pay_items(employer: str, worker: str | None = None) -> dict[str, tuple[str, ...]]:
	"""{pay item: its kinds} for the Regular Pay of a worker of *employer*. Empty when any name will do. Reads only."""
	frappe.has_permission("Cit Payroll Employer", "read", employer, throw=True)
	if worker:
		worker = frappe.get_doc("Cit Payroll Worker", worker)
		worker.check_permission("read")
	return get_pack(employer).get_items(worker)
