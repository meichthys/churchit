# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.model.naming import make_autoname
from frappe.utils import formatdate, get_first_day, get_last_day, get_link_to_form, getdate

from churchit.church_scope import refuse_another_churches_parent
from churchit.cit_finances.doctype.cit_collection.cit_collection import warn_of_unlikely_date
from churchit.cit_payroll.due_items import DUE_ITEM, create_due_items, delete_open_items, has_recorded_item
from churchit.cit_payroll.packs import get_pack
from churchit.cit_payroll.periods import OPENING, REGULAR
from churchit.cit_payroll.posting import EXPENSE, cancel_expenses, get_total_cost, post_expenses
from churchit.cit_payroll.regular_pay import move_kept_rows
from churchit.cit_payroll.roster import Roster, get_stored_slips
from churchit.cit_payroll.run_view import get_fingerprint, get_problems, get_run_view
from churchit.cit_payroll.settling import mark_settled
from churchit.cit_payroll.turns import get_suggested_payday
from churchit.utils import LONG_DATE_FORMAT, get_dated_title


class CitPayRun(Document):
	"""One payday of one employer. Its pay slips, Expenses and due items follow it all together or not at all."""

	def autoname(self):
		self.name = make_autoname(f"PAY-{getdate(self.payday).year}-.####")

	def onload(self):
		self.set_onload("payroll", get_run_view(self))

	def validate(self):
		refuse_another_churches_parent(
			self, "employer", _("{0} belongs to another church, so only that church can run its payroll.")
		)
		self.refuse_the_copy_of_another_employers_run()
		self.refuse_a_payday_to_come()
		self.refuse_a_second_run()
		self.warn_of_an_unlikely_payday()
		self.set_title()
		if self.docstatus == 0:
			self.total_cost = 0  # a draft's cost follows the workers' newest amounts, so none is stored

	def after_insert(self):
		if self.amended_from:
			self.take_over_slips()

	def on_update(self):
		before = self.get_doc_before_save()
		if self.docstatus == 0 and before and getdate(before.payday) != getdate(self.payday):
			self.move_slips()

	def before_submit(self):
		self.lock_employer()
		roster = Roster(self)
		self.flags.slips = roster.get_slips()
		self.refuse_an_unfinished_run()
		# The form sends back what its page shows.
		if self.get("fingerprint") and self.fingerprint != get_fingerprint(self, self.flags.slips):
			frappe.throw(
				_(
					"The amounts changed while this page was open. Reload it, check the amounts and submit again."
				)
			)
		if self.run_type == REGULAR:
			mark_settled(self.flags.slips, roster.turns)
		self.total_cost = 0 if self.run_type == OPENING else get_total_cost(self.flags.slips)
		self.tax_table = roster.pack.get_tax_table(getdate(self.payday))

	def on_submit(self):
		employer = frappe.get_doc("Cit Payroll Employer", self.employer)
		for slip in self.flags.slips:
			save_from_run(slip)
			slip.submit()
		self.delete_slips(docstatus=0)  # of workers who are no longer due
		post_expenses(self, self.flags.slips, employer)
		create_due_items(self, self.flags.slips)

	def before_discard(self):
		frappe.throw(_("Delete this pay run instead. Discarding it would leave its pay slips behind."))

	def before_cancel(self):
		self.lock_employer()
		if reason := self.get_cancel_refusal():
			frappe.throw(reason, title=_("Not Canceled"))
		self.ignore_linked_doctypes = ("Cit Pay Slip", "Cit Expense", "Cit Payroll Due Item")

	def on_cancel(self):
		for slip in get_stored_slips(self):
			slip.flags.from_pay_run = True
			slip.flags.ignore_permissions = True
			slip.cancel()
		cancel_expenses(self)
		delete_open_items(self)

	def on_trash(self):
		"""Take along the pay slips, and the due items and Expenses that a canceled run left in their lists."""
		self.delete_slips()
		for doctype in (DUE_ITEM, EXPENSE):
			# church-scope: what this run made; Frappe has checked the right to delete the run
			for name in frappe.get_all(doctype, filters={"pay_run": self.name}, pluck="name"):
				frappe.delete_doc(doctype, name, ignore_permissions=True, delete_permanently=True)

	def delete_slips(self, **filters):
		# church-scope: the slips of this run, which its own right covers
		for name in frappe.get_all("Cit Pay Slip", filters={"pay_run": self.name, **filters}, pluck="name"):
			frappe.delete_doc("Cit Pay Slip", name, ignore_permissions=True, delete_permanently=True)

	def lock_employer(self):
		"""Let only one run of the employer be submitted or canceled at a time."""
		frappe.db.get_value("Cit Payroll Employer", self.employer, "name", for_update=True)
		refuse_old_reads({"employer": self.employer, "docstatus": (">", 0)})

	def set_title(self):
		"""The payday in words, which the list, the form and every link show. An Opening run stands for a month."""
		run_type = _(self.run_type)
		if self.run_type == OPENING:
			self.title = f"{run_type}, {formatdate(self.payday, 'MMMM yyyy')}"
		else:
			self.title = get_dated_title(None if self.run_type == REGULAR else run_type, self.payday)

	def refuse_the_copy_of_another_employers_run(self):
		"""An amended run takes over the slips of the canceled one, so it is for the same employer."""
		if self.amended_from and self.employer != frappe.db.get_value(
			self.doctype, self.amended_from, "employer"
		):
			frappe.throw(_("This is the copy of another employer's run. Add a new pay run."))

	def warn_of_an_unlikely_payday(self):
		"""The payday that Churchit suggests can be more than a month ahead, so it brings no warning."""
		if self.has_value_changed("payday") and getdate(self.payday) != get_suggested_payday(self.employer):
			warn_of_unlikely_date(self, "payday")

	def refuse_a_payday_to_come(self):
		if self.run_type != REGULAR and getdate(self.payday) > getdate():
			frappe.throw(_("An Opening or Correction run is for a payday that has passed."))

	def refuse_a_second_run(self):
		"""One Regular run for each payday, and one Opening run for each month, so that nobody is paid twice."""
		if self.run_type not in (REGULAR, OPENING):
			return
		payday = getdate(self.payday)
		days, message = (payday, payday), _("There is already a pay run for this payday: {0}. Open that one.")
		if self.run_type == OPENING:
			days = get_first_day(payday), get_last_day(payday)
			message = _("There is already an Opening run for this month: {0}. Open that one.")
		other = frappe.db.get_value(
			self.doctype,
			{
				"employer": self.employer,
				"run_type": self.run_type,
				"payday": ("between", days),
				"docstatus": ("<", 2),
				"name": ("!=", self.name or ""),
			},
			["name", "title"],
		)
		if other:
			frappe.throw(message.format(get_link_to_form(self.doctype, *other)))

	def refuse_an_unfinished_run(self):
		"""Refuse to submit while something has to be settled first, with each reason."""
		slips = self.flags.slips
		if not any(slip.lines for slip in slips):
			frappe.throw(_("Nobody is paid on this run. Add a worker or type the amounts first."))
		stops = [problem for problem in get_problems(slips, get_pack(self.employer)) if problem["is_stop"]]
		if stops:
			frappe.throw(
				[f"{frappe.bold(stop['worker_name'])}: {stop['message']}" for stop in stops],
				title=_("Before You Continue"),
				as_list=True,
			)

	def get_cancel_refusal(self) -> str | None:
		"""Why this submitted run can no longer be canceled, or None."""
		if has_recorded_item(self):
			return _(
				"A payment of this run is recorded, so you can't cancel it. "
				"If something is wrong, correct it in the next run."
			)
		later = None if self.run_type == OPENING else self.get_later_slip()
		if not later:
			return None
		if self.run_type == REGULAR and later.payday == getdate(self.payday):
			return _("There is a Correction for this payday. Cancel that one first.")
		return _(
			"{0} has a later pay slip, of {1}, so you can't cancel this run. "
			"If something is wrong, correct it in the next run."
		).format(frappe.bold(later.worker_name), formatdate(later.payday, LONG_DATE_FORMAT))

	def get_later_slip(self) -> frappe._dict | None:
		"""The newest final pay slip that one of this run's workers got after this run, or None."""
		# church-scope: later slips of this run's own workers, to know whether it can still be canceled
		workers = frappe.get_all("Cit Pay Slip", filters={"pay_run": self.name}, pluck="worker")
		filters = {
			"worker": ("in", workers),
			"run_type": ("!=", OPENING),
			"docstatus": 1,
			"payday": (">=", self.payday),
			"pay_run": ("!=", self.name),
		}
		if self.run_type != REGULAR:
			# A Correction counts on an earlier payday, so a later run is one that was submitted after it. The run
			# of the same payday is not, because it waits for the Correction to go first.
			filters["payday"] = (">", self.payday)
			submitted_on = frappe.db.get_value(self.doctype, self.name, "modified")
			# church-scope: the runs of this run's own employer
			later_runs = frappe.get_all(
				self.doctype,
				filters={"employer": self.employer, "modified": (">", submitted_on)},
				pluck="name",
			)
			filters["pay_run"] = ("in", later_runs)
		return frappe.db.get_value(
			"Cit Pay Slip", filters, ["worker_name", "payday"], order_by="payday desc", as_dict=True
		)

	def take_over_slips(self):
		"""Give this amended draft what somebody typed, added or skipped on the canceled run. The rest is worked out
		again. Only a Regular run has regular pay, so another one takes over every line."""
		canceled = frappe.get_doc(self.doctype, self.amended_from)
		fields = ("worker", "worker_name", "no_regular_pay", "is_added", "is_period_typed")
		roster = Roster(self)
		for old in get_stored_slips(canceled):
			slip = frappe.new_doc(
				"Cit Pay Slip", pay_run=self.name, **{field: old.get(field) for field in fields}
			)
			if old.is_period_typed:
				slip.period_from, slip.period_to = old.period_from, old.period_to
			for line in old.lines:
				if line.is_typed or self.run_type != REGULAR:
					slip.append("lines", as_typed_line(line))
			self.move_slip(slip, canceled.name, roster)

	def move_slips(self):
		"""Bring the stored slips to the new payday of this draft."""
		roster = Roster(self)
		for slip in get_stored_slips(self):
			self.move_slip(slip, self.name, roster)

	def move_slip(self, slip: Document, old_run: str, roster: Roster):
		"""Save *slip* for this payday, when it has something of its own. The regular pay that was typed on *old_run*
		moves along."""
		worker = frappe.get_doc("Cit Payroll Worker", slip.worker)
		roster.set_days(slip, worker)
		if slip.is_by_hand or not slip.is_new():
			save_from_run(slip)
		if move_kept_rows(worker, old_run, slip):
			worker.save()


def refuse_old_reads(filters: dict) -> None:
	"""Refuse to go on when somebody saved a pay run that matches *filters* after this request began.

	The caller holds a lock now, but it may have waited for it, and every plain read still shows the state from
	before that wait. Somebody who waits for this lock holds the run that they are submitting, so waiting for that
	run would end in a deadlock: locked runs are skipped.
	"""
	seen, current = (
		frappe.db.get_value(
			"Cit Pay Run",
			filters,
			"modified",
			order_by="modified desc",
			for_update=for_update,
			skip_locked=True,
		)
		for for_update in (False, True)
	)
	if seen != current:
		frappe.throw(
			_("Someone else changed this payroll at the same moment. Reload the page and try again."),
			frappe.TimestampMismatchError,
		)


def save_from_run(slip: Document) -> None:
	"""Save *slip* for its run. Nobody has the right to change a slip on its own, so the run's right counts."""
	slip.flags.from_pay_run = True
	slip.flags.ignore_permissions = True
	slip.save()


def as_typed_line(line: Document) -> dict:
	"""The values of a pay slip *line* for another slip, as if somebody typed them there."""
	fields = (
		"item",
		"kind",
		"hours",
		"rate",
		"taxable_base",
		"amount",
		"owed_to",
		"approved_on",
		"note",
		"expense_type",
	)
	return {**{field: line.get(field) for field in fields}, "is_typed": 1}
