# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Works out the pay slip of a minister in the United States.

A church withholds federal income tax from a minister only when they ask for it on a Form W-4, and never Social Security
or Medicare. Housing that the church approved before the payday stays out of the taxable pay. The state's tax is an
amount that the treasurer looks up.

Churchit does not work out the tax of other staff yet, nor of a rare case, nor of a payday that somebody records
afterwards. There the treasurer types each line, with an item from the same list.
"""

from dataclasses import replace
from datetime import date

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import add_days, flt, fmt_money, formatdate, getdate

from churchit.cit_payroll.doctype.cit_tax_table.cit_tax_table import get_table
from churchit.cit_payroll.lines import OWED_KINDS, PAY, WITHHELD, clean_text, round_amount
from churchit.cit_payroll.packs import AskedAmount, Form, Problem, RecordOnly
from churchit.cit_payroll.periods import EVERY_OTHER_WEEK, MONTHLY, REGULAR, TWICE_A_MONTH, WEEKLY
from churchit.cit_payroll.regular_pay import get_newest_rows, get_regular_lines
from churchit.cit_payroll.year_totals import CORRECTION
from churchit.cit_payroll_us.doctype.cit_us_tax_answers.cit_us_tax_answers import (
	NEW_FORM_SINCE,
	CitUSTaxAnswers,
	get_answers,
)
from churchit.cit_payroll_us.due_dates import (
	NEW_HIRE_DAYS,
	REHIRE_DAYS,
	get_deposit_day,
	get_filing_day,
	get_quarter,
)
from churchit.cit_payroll_us.forms import W2, get_map
from churchit.cit_payroll_us.items import (
	HOUSING,
	INCOME_TAX,
	IRS,
	ITEMS,
	LOCAL_TAX,
	MEDICARE,
	SOCIAL_SECURITY,
	STATE_TAX,
	TAX_CORRECTION,
)
from churchit.cit_payroll_us.states import STATE_TAX_PAGES, STATES_WITHOUT_INCOME_TAX
from churchit.cit_payroll_us.tax_rates import UnitedStatesRates
from churchit.cit_payroll_us.withholding import get_income_tax, to_decimal
from churchit.utils import LONG_DATE_FORMAT

EACH_MONTH = "Each Month"
PAYDAYS_IN_A_YEAR = {MONTHLY: 12, TWICE_A_MONTH: 24, EVERY_OTHER_WEEK: 26, WEEKLY: 52}


class UnitedStates(RecordOnly):
	currency = "USD"
	tax_rates = UnitedStatesRates
	combines_payments = True

	def __init__(self, employer: Document):
		super().__init__(employer)
		self.tables = {}

	@property
	def withheld_columns(self):
		return (
			(_("Federal Income Tax"), (INCOME_TAX, TAX_CORRECTION)),
			(_("Social Security and Medicare"), (SOCIAL_SECURITY, MEDICARE)),
			(_("State Tax"), (STATE_TAX,)),
		)

	def get_answers(self, slip: Document, worker: Document) -> CitUSTaxAnswers | None:
		"""The tax answers of *worker* for the payday of *slip*. A preview brings its own."""
		if "us_tax_answers" not in worker.flags:
			worker.flags.us_tax_answers = get_answers(worker.name, getdate(slip.payday))
		return worker.flags.us_tax_answers

	def is_calculated(self, slip: Document, worker: Document) -> bool:
		answers = self.get_answers(slip, worker)
		return slip.run_type == REGULAR and bool(answers) and answers.is_calculated

	def get_items(self, worker: Document | None = None) -> dict[str, tuple[str, ...]]:
		answers = worker and get_answers(worker.name, getdate())
		is_calculated = bool(answers) and answers.is_calculated
		return {item.name: item.kinds for item in ITEMS.values() if not (is_calculated and item.is_for_staff)}

	def get_kind_of_worker(self, slip: Document, worker: Document) -> str:
		answers = self.get_answers(slip, worker)
		if not answers:
			return ""
		return _("Pastor") if answers.is_minister else _("Staff")

	def get_table(self, payday: date) -> frappe._dict | None:
		if payday not in self.tables:
			self.tables[payday] = get_table(self.employer.country, payday)
		return self.tables[payday]

	def get_tax_table(self, payday: date) -> str | None:
		table = self.get_table(payday)
		return table and table.name

	def get_lines(self, slip: Document, worker: Document) -> list[dict]:
		if not self.is_calculated(slip, worker):
			return [self.with_owed_to(line) for line in super().get_lines(slip, worker)]

		typed = [line.as_dict() for line in slip.lines if line.is_typed]
		regular = [] if slip.no_regular_pay else get_regular_lines(worker, getdate(slip.period_to))
		if self.is_other_pay(typed) or any(line["item"] == STATE_TAX for line in typed):
			# The state's tax on the worker is for the usual pay only.
			regular = [line for line in regular if line["item"] != STATE_TAX]
		lines = [self.with_owed_to(line) for line in (*regular, *typed)]
		for line in lines:
			if line["kind"] == PAY:
				line["taxable_base"] = line["amount"] if self.is_taxable(line, slip) else 0
		return [
			*(line for line in lines if line["kind"] == PAY),
			*self.get_income_tax_lines(lines, slip, worker),
			*(line for line in lines if line["kind"] != PAY),
		]

	def is_other_pay(self, typed: list) -> bool:
		"""True when one of the *typed* lines changes the pay that is taxed."""
		return any(line.item in ITEMS and ITEMS[line.item].income_tax for line in typed)

	def with_owed_to(self, line: dict) -> dict:
		"""*line* with the one payee that its item has, so that one payment holds all of it."""
		item = ITEMS.get(line["item"])
		if item and item.is_owed_to_irs:
			return {**line, "owed_to": IRS}
		if line["item"] == STATE_TAX and not clean_text(line.get("owed_to")):
			return {**line, "owed_to": self.employer.us_state}
		return line

	def is_taxable(self, line: dict, slip: Document) -> bool:
		"""True unless *line* is housing that the church approved before the payday."""
		approved_on = line.get("approved_on")
		is_in_time = bool(approved_on) and getdate(approved_on) < getdate(slip.payday)
		return not (line["item"] == HOUSING and is_in_time)

	def get_taxable_pay(self, slip: Document, worker: Document) -> float:
		return self.add_up_taxable(slip.lines, self.is_calculated(slip, worker))

	def add_up_taxable(self, lines: list, is_calculated: bool) -> float:
		"""The pay of *lines* that federal income tax is taken from. Typed lines do not say whether the church approved
		the housing, so there none of it is taxed."""
		total = 0
		for line in lines:
			item = ITEMS.get(line.get("item"))
			if item and is_calculated and line.get("kind") == PAY:
				total += flt(line.get("taxable_base"))
			elif item and item.name != HOUSING:
				total += flt(line.get("amount")) * item.income_tax
		return round_amount(total)

	def get_income_tax_lines(self, lines: list[dict], slip: Document, worker: Document) -> list[dict]:
		"""The federal income tax of *lines*, when there is pay, the minister asked for it and the rates are there."""
		answers, table = self.get_answers(slip, worker), self.get_table(getdate(slip.payday))
		is_paid = any(line["kind"] == PAY and line["amount"] for line in lines)
		if not (is_paid and answers.withhold_federal_tax and table):
			return []

		taxable = self.add_up_taxable(lines, is_calculated=True)
		w4 = answers.get_w4(table.rates)
		if slip.no_regular_pay:
			# The regular payday takes the extra amount that the minister asked for.
			w4 = replace(w4, extra=to_decimal(0))
		tax = get_income_tax(
			table.rates,
			max(to_decimal(taxable), to_decimal(0)),
			PAYDAYS_IN_A_YEAR[slip.pay_frequency],
			w4,
		)
		if not tax:
			return []
		return [
			{
				"item": INCOME_TAX,
				"kind": WITHHELD,
				"amount": float(tax),
				"taxable_base": taxable,
				"owed_to": IRS,
			}
		]

	def get_problems(self, slip: Document, worker: Document) -> list[Problem]:
		if slip.run_type == REGULAR and not self.get_answers(slip, worker):
			return [
				Problem(
					_("answer the tax questions first."),
					route=f"/desk/cit-us-tax-answers/new?worker={worker.name}",
					button=_("Answer Them"),
				)
			]
		if not self.is_calculated(slip, worker):
			return [*self.get_item_problems(slip), *super().get_problems(slip, worker)]
		if slip.no_regular_pay and not slip.lines:
			return []
		if not any(line.kind == PAY for line in slip.lines):
			return [Problem(_("there is no pay yet. Open the worker and add their regular pay."))]
		return [
			*self.get_item_problems(slip, is_calculated=True),
			*self.get_regular_tax_problems(slip, worker),
			*self.get_tax_problems(slip, worker),
			*super().get_problems(slip, worker),
			*self.get_housing_notes(slip),
			*self.get_other_pay_notes(slip, worker),
			*self.get_first_tax_notes(slip),
		]

	def get_item_problems(self, slip: Document, is_calculated: bool = False) -> list[Problem]:
		"""Lines whose item says nothing about the tax, and money for nobody."""
		problems = []
		for line in slip.lines:
			item = ITEMS.get(line.item)
			if not item or line.kind not in item.kinds:
				message = _("{0} ({1}) is not a pay item. Choose one from the list.")
				problems.append(Problem(message.format(line.item, _(line.kind))))
			elif is_calculated and item.is_for_staff and line.is_typed:
				message = _("take off the line {0}. Churchit works out the tax of a minister.")
				problems.append(Problem(message.format(line.item)))
			elif line.kind in OWED_KINDS and line.amount and not clean_text(line.owed_to):
				problems.append(Problem(_("type who gets the {0}, in Owed To.").format(line.item)))
		return problems

	def get_regular_tax_problems(self, slip: Document, worker: Document) -> list[Problem]:
		"""Taxes in the regular pay of a minister, which would come on top of what Churchit works out."""
		if slip.no_regular_pay:
			return []
		message = _(
			"end the line {0} in the Regular Pay of this worker. Churchit works out the tax of a minister."
		)
		return [
			Problem(message.format(line["item"]))
			for line in get_regular_lines(worker, getdate(slip.period_to))
			if line["item"] in ITEMS and ITEMS[line["item"]].is_for_staff
		]

	def get_tax_problems(self, slip: Document, worker: Document) -> list[Problem]:
		"""What Churchit does not know about the federal and the state tax of a calculated *slip*."""
		problems = []
		payday = getdate(slip.payday)
		if self.get_answers(slip, worker).withhold_federal_tax and not self.get_table(payday):
			message = _("Churchit has no tax rates for {0} yet.").format(payday.year)
			problems.append(Problem(message, needs_tax_table=True))

		is_typed = any(line.item == STATE_TAX and line.is_typed for line in slip.lines)
		if not is_typed and any(asked.is_needed for asked in self.get_asked_amounts(slip, worker)):
			message = _("type the state tax, or tick No State Tax.")
			if self.is_other_pay([line for line in slip.lines if line.is_typed]):
				message = _("the pay is not the usual one. Type the state tax for this payday.")
			problems.append(Problem(message))
		return problems

	def get_check_reminders(self, slip: Document, worker: Document) -> list[Problem]:
		"""Those of the core, whatever comes once on this payday."""
		if not self.is_calculated(slip, worker):
			return super().get_check_reminders(slip, worker)
		if slip.no_regular_pay:
			return []
		return [*self.get_period_reminders(slip, worker), *self.get_state_reminders(slip, worker)]

	def get_state_reminders(self, slip: Document, worker: Document) -> list[Problem]:
		"""A reminder to look the state's tax up again: in a new year, after a raise and after new tax answers."""
		on_slip = {line.item for line in slip.lines if not line.is_typed and line.amount}
		rows = get_newest_rows(worker, getdate(slip.period_to)).values()
		taxes = [row for row in rows if row.item in (STATE_TAX, LOCAL_TAX) and row.item in on_slip]
		if not taxes:
			return []
		payday = getdate(slip.payday)
		changes = [getdate(row.from_date) for row in rows if row.kind == PAY]
		changed_on = max(
			(self.get_year_start(payday), getdate(self.get_answers(slip, worker).from_date), *changes)
		)
		checked_on = min(getdate(row.checked_on or row.from_date) for row in taxes)
		if checked_on >= changed_on:
			return []
		message = _(
			"the state tax was last looked up on {0}. The year, the pay or the tax answers changed since."
		)
		message = message.format(formatdate(checked_on, LONG_DATE_FORMAT))
		return [Problem(message, is_stop=False, can_mark_as_checked=True)]

	def get_housing_notes(self, slip: Document) -> list[Problem]:
		"""A note on housing that is taxed, because the church did not approve it before the payday."""
		if not any(line.item == HOUSING and flt(line.taxable_base) for line in slip.lines):
			return []
		message = _(
			"the housing is taxed like other pay, because no approval before this payday is recorded."
		)
		return [Problem(message, is_stop=False)]

	def get_other_pay_notes(self, slip: Document, worker: Document) -> list[Problem]:
		"""Notes on taxes that do not fit the pay of this payday, because it is not the usual one."""
		notes = []
		if slip.no_regular_pay and self.get_answers(slip, worker).withhold_federal_tax:
			notes.append(
				_(
					"the federal tax can be too low, because the regular pay is not on this pay slip. Add a gift to a regular payday instead."
				)
			)
		has_usual_local_tax = any(line.item == LOCAL_TAX and not line.is_typed for line in slip.lines)
		if has_usual_local_tax and self.is_other_pay([line for line in slip.lines if line.is_typed]):
			notes.append(_("the Local Tax is the usual amount, but the pay is not the usual one. Check it."))
		return [Problem(note, is_stop=False) for note in notes]

	def get_first_tax_notes(self, slip: Document) -> list[Problem]:
		"""A note on the first federal tax that the church ever withholds: a quarterly form starts with it."""
		if self.employer.us_filed_941 or not any(line.item == INCOME_TAX for line in slip.lines):
			return []
		if self.has_withheld():
			return []
		message = _("this is the church's first federal tax. From now on, it files Form 941 each quarter.")
		return [Problem(message, is_stop=False)]

	def has_withheld(self, until: date | None = None) -> bool:
		"""True when the church took money for the IRS on a payday, or on one *until* that day."""
		# church-scope: the slips of this pack's own employer
		Slip = frappe.qb.DocType("Cit Pay Slip")
		Line = frappe.qb.DocType("Cit Pay Slip Line")
		query = (
			frappe.qb.from_(Slip)
			.join(Line)
			.on((Line.parent == Slip.name) & (Line.parenttype == "Cit Pay Slip"))
			.select(Slip.name)
			.where((Slip.employer == self.employer.name) & (Slip.docstatus == 1))
			.where((Line.owed_to == IRS) & (Line.amount != 0))
			.limit(1)
		)
		if until:
			query = query.where(Slip.payday <= until)
		return bool(query.run())

	def get_payment_help(self, payee: str, run: Document) -> dict:
		if payee == IRS:
			return {
				"note": _("Use EFTPS, IRS Direct Pay or the IRS business tax account."),
				"due_date": self.get_irs_day(run) if self.employer.us_pays_irs == EACH_MONTH else None,
			}
		if payee == self.employer.us_state:
			return {"note": _("Use the state's own website.")}
		return {"note": _("Send it the way they ask for it.")}

	def get_irs_day(self, run: Document) -> date:
		"""The last day to pay the IRS for *run*. A correction takes the money today, not on the payday that it is
		about."""
		if run.run_type != CORRECTION:
			return get_deposit_day(getdate(run.payday))
		return get_deposit_day(getdate(run.modified) if run.docstatus else getdate())

	def get_forms_of_run(self, run: Document) -> list[Form]:
		"""Form 941 for the quarter of *run*, from the first tax that the church ever withheld on."""
		is_quarterly = self.employer.us_pays_irs == EACH_MONTH
		first, last = get_quarter(getdate(run.payday))
		months = _("{0} to {1}").format(formatdate(first, "MMMM"), formatdate(last, "MMMM yyyy"))
		return [
			Form(
				key=f"941 {last}",
				title=_("Form 941 for {0}").format(months),
				due_date=get_filing_day(last),
				note=_(
					"The Payroll Register has the numbers. Wait until after the last payday of the quarter."
				),
				is_needed=is_quarterly
				and (bool(self.employer.us_filed_941) or self.has_withheld(until=last)),
			)
		]

	def get_year_form(self, year: int) -> dict | None:
		if W2 not in get_map(year):
			return None
		return {
			"label": _("Form W-2"),
			"method": "churchit.cit_payroll_us.forms.api.download_w2",
			"by_hand": [
				_(
					"Churchit never keeps the whole Social Security number. Take it from the signed Form W-4 and type it yourself."
				),
				_("In the PDF, type it on Copy 1, if your state or city wants a paper form."),
				_("Type it at www.ssa.gov/bso too, where you file the form for free."),
				_(
					"The other copies show only the last four digits. If they are blank, type Tax ID Ending on the worker and download the form again."
				),
			],
		}

	def get_forms_of_worker(self, worker: Document) -> list[Form]:
		"""The report to the state that *worker* started, which it wants for a pastor too."""
		started_on = getdate(worker.start_date)
		return [
			Form(
				key=f"new hire {worker.name}",
				title=_("New Hire Report for {0}").format(worker.legal_name),
				due_date=getdate(add_days(started_on, NEW_HIRE_DAYS)),
				note=_("File it on the new hire website of the state. Some states want it sooner than this."),
				filed_since=getdate(add_days(started_on, -REHIRE_DAYS)),
			)
		]

	def get_asked_amounts(self, slip: Document, worker: Document) -> list[AskedAmount]:
		"""The state's income tax, where there is one and the worker's answers do not rule it out."""
		answers, state = self.get_answers(slip, worker), self.employer.us_state
		if answers.no_state_tax or state in STATES_WITHOUT_INCOME_TAX:
			return []
		is_needed = not any(line.item == STATE_TAX and not line.is_typed for line in slip.lines)
		page = STATE_TAX_PAGES.get(state, "")
		return [AskedAmount(STATE_TAX, state, is_needed, answers.state_tax_note or "", page)]

	def get_reasons(self, slip: Document, worker: Document) -> list[str]:
		answers = self.get_answers(slip, worker)
		reasons = []
		if housing := sum(
			flt(line.amount) - flt(line.taxable_base) for line in slip.lines if line.kind == PAY
		):
			reasons.append(
				_("{0} is housing that the church approved before the payday, so it is not taxed.").format(
					self.format_amount(housing)
				)
			)
		table = self.get_table(getdate(slip.payday))
		if not answers.withhold_federal_tax:
			reasons.append(_("No federal tax is withheld, because the worker did not ask for it."))
		elif table:
			extra = 0 if slip.no_regular_pay else flt(answers.extra_withholding)
			reasons.append(self.get_income_tax_reason(answers, table, extra))
		reasons.append(_("A church takes no Social Security or Medicare from a minister."))
		if any(line.item == STATE_TAX and line.amount for line in slip.lines):
			reasons.append(_("The state tax is the amount that somebody looked up and typed."))
		return reasons

	def get_income_tax_reason(self, answers: CitUSTaxAnswers, table: frappe._dict, extra: float) -> str:
		year = table.from_date.year
		is_old_form = getdate(answers.w4_signed_on) < NEW_FORM_SINCE
		status = _(answers.old_marital_status if is_old_form else answers.filing_status)
		if not extra:
			return _("The federal tax comes from the IRS tables of {0} for: {1}.").format(year, status)
		return _(
			"The federal tax comes from the IRS tables of {0} for: {1}. It includes {2} more on each payday, as the worker asked."
		).format(year, status, self.format_amount(extra))

	def format_amount(self, amount: float) -> str:
		return fmt_money(amount, currency=self.currency)
