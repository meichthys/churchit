# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

from datetime import date

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import add_days, flt, formatdate, getdate

from churchit.church_scope import refuse_another_churches_parent
from churchit.cit_payroll.periods import REGULAR
from churchit.cit_payroll_us.due_dates import get_business_day
from churchit.cit_payroll_us.withholding import (
	HEAD_OF_HOUSEHOLD,
	MARRIED,
	SINGLE,
	W4,
	convert_old_form,
	to_decimal,
)
from churchit.utils import LONG_DATE_FORMAT

US_TAX_ANSWERS = "Cit US Tax Answers"
MINISTER = "Pastor or Other Minister"
OTHER_STAFF = "Other Staff"
STATUSES = {
	"Single or Married Filing Separately": SINGLE,
	"Married Filing Jointly or Qualifying Surviving Spouse": MARRIED,
	"Head of Household": HEAD_OF_HOUSEHOLD,
}
# The month and the day of the next year.
EXEMPTION_ENDS = 2, 15
HALF_OR_MORE = "Half of the Time or More"
# A Form W-4 from before this day asks for allowances.
NEW_FORM_SINCE = getdate("2020-01-01")
# What no amount on a pay slip depends on.
NOTES = (
	"state_tax_note",
	"decided_by",
	"decided_on",
	"other_work",
	"own_social_security",
	"form_4361_approved_on",
)


class CitUSTaxAnswers(Document):
	"""What Churchit has to know to work out the tax of one worker in the United States, from one day on."""

	def validate(self):
		refuse_another_churches_parent(
			self, "worker", _("{0} belongs to another church, so only that church can add tax answers.")
		)
		self.refuse_a_second_from_this_day()
		self.refuse_a_change_after_a_payday()
		self.refuse_a_form_to_come()
		if self.is_calculated and not self.has_the_whole_w4:
			frappe.throw(_("Type the day the Form W-4 was signed, and the filing status on it."))

	def on_trash(self):
		self.refuse_past_a_payday(self.from_date)

	@property
	def is_minister(self) -> bool:
		return self.kind == MINISTER

	@property
	def is_calculated(self) -> bool:
		"""True when Churchit works out the tax. Otherwise the treasurer types each amount."""
		return bool(self.kind) and not self.is_rare_case

	@property
	def is_income_tax_withheld(self) -> bool:
		"""True unless this is a minister who did not ask for it."""
		return bool(self.withhold_federal_tax) if self.is_minister else True

	@property
	def is_w4_asked_for(self) -> bool:
		return bool(self.withhold_federal_tax if self.is_minister else self.has_w4)

	@property
	def has_the_whole_w4(self) -> bool:
		"""True when nothing is missing on the Form W-4, or none is needed."""
		if not self.is_w4_asked_for:
			return True
		if not self.w4_signed_on:
			return False
		if self.exemption_end:
			return True
		is_old_form = getdate(self.w4_signed_on) < NEW_FORM_SINCE
		return bool(self.old_marital_status if is_old_form else self.filing_status)

	@property
	def exemption_end(self) -> date | None:
		"""The last payday on which no federal income tax is withheld, because the worker claimed that on the form."""
		if self.is_minister or not (self.has_w4 and self.is_exempt and self.w4_signed_on):
			return None
		return get_business_day(date(getdate(self.w4_signed_on).year + 1, *EXEMPTION_ENDS))

	def refuse_a_second_from_this_day(self):
		other = {"worker": self.worker, "from_date": self.from_date, "name": ("!=", self.name or "")}
		if frappe.db.exists(US_TAX_ANSWERS, other):
			frappe.throw(
				_("This worker already has tax answers from {0}. Change those.").format(
					formatdate(self.from_date, LONG_DATE_FORMAT)
				)
			)

	def refuse_a_change_after_a_payday(self):
		"""A final pay slip was worked out with the answers of its payday, so those stay as they were."""
		before = self.get_doc_before_save()
		if not before:
			self.refuse_past_a_payday(self.from_date)
		elif any(
			self.has_value_changed(field) for field in self.meta.get_valid_columns() if self.is_answer(field)
		):
			self.refuse_past_a_payday(min(getdate(self.from_date), getdate(before.from_date)))

	def is_answer(self, field: str) -> bool:
		"""True for a field that somebody fills in and that changes an amount."""
		return field not in NOTES and bool(self.meta.get_field(field)) and field != "worker_name"

	def refuse_past_a_payday(self, day: date):
		"""Refuse when a final pay slip is from *day* or later."""
		payday = get_last_payday(self.worker)
		if payday and payday >= getdate(day):
			frappe.throw(
				_(
					"There is a final pay slip of {0}, so the answers of that day stay. "
					"Add new answers from {1} or later."
				).format(
					formatdate(payday, LONG_DATE_FORMAT), formatdate(add_days(payday, 1), LONG_DATE_FORMAT)
				)
			)

	def refuse_a_form_to_come(self):
		if self.is_w4_asked_for and self.w4_signed_on and getdate(self.w4_signed_on) > getdate():
			frappe.throw(_("The Form W-4 can't be signed on a day to come."))

	def get_w4(self, rates: dict, started_on: date) -> W4:
		"""The answers on the Form W-4 of a worker who *started_on* that day, whichever form it is.

		Without a form, or after an exemption ran out, the worker counts as single with no other answers. For somebody
		from before 2020 that is an old form without allowances (IRS Publication 15-T)."""
		if not self.is_w4_asked_for and started_on < NEW_FORM_SINCE:
			return convert_old_form(rates, is_married=False, allowances=0, extra=to_decimal(0))
		if not self.is_w4_asked_for or self.exemption_end:
			return W4()
		extra = to_decimal(flt(self.extra_withholding))
		if getdate(self.w4_signed_on) < NEW_FORM_SINCE:
			is_married = self.old_marital_status == "Married"
			return convert_old_form(rates, is_married, self.old_allowances or 0, extra)
		return W4(
			status=STATUSES[self.filing_status],
			has_two_jobs=bool(self.has_two_jobs),
			credits=to_decimal(flt(self.credits)),
			other_income=to_decimal(flt(self.other_income)),
			deductions=to_decimal(flt(self.deductions)),
			extra=extra,
		)


def get_last_payday(worker: str) -> date | None:
	"""The newest payday of *worker* with a final Regular pay slip."""
	# church-scope: the slips of one worker, whom the caller has checked
	return frappe.db.get_value(
		"Cit Pay Slip",
		{"worker": worker, "docstatus": 1, "run_type": REGULAR},
		"payday",
		order_by="payday desc",
	)


def get_answers(worker: str, payday: date) -> CitUSTaxAnswers | None:
	"""The tax answers of *worker* that count on *payday*, or None."""
	# church-scope: the answers of one worker, whom the caller has checked
	name = frappe.db.get_value(
		US_TAX_ANSWERS, {"worker": worker, "from_date": ("<=", payday)}, order_by="from_date desc"
	)
	return frappe.get_doc(US_TAX_ANSWERS, name) if name else None


@frappe.whitelist(methods=["GET"])
def get_first_day(worker: str) -> date:
	"""The day after *worker*'s last payday, else the start date, from which new answers can count. Reads only."""
	frappe.has_permission("Cit Payroll Worker", "read", worker, throw=True)
	payday = get_last_payday(worker)
	return add_days(payday, 1) if payday else frappe.db.get_value("Cit Payroll Worker", worker, "start_date")
