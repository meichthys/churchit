# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Who works out the lines of a pay slip: the treasurer, or the pack of the employer's country.

A pack is one class for one country, named in the `churchit_payroll_packs` hook under the country's code, such
as `{"nz": "some_app.pack.NewZealand"}`. It extends `RecordOnly`, which an employer set to Record Only uses in
every country: the treasurer types each line. The employer's country picks the pack, never the site's. The rest
of Cit Payroll knows no country: it stores, adds up, posts and protects the lines that a pack gives it.
"""

from dataclasses import dataclass
from datetime import date

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import add_days, add_years, date_diff, formatdate, getdate

from churchit.cit_payroll.lines import get_owed
from churchit.cit_payroll.periods import REGULAR, get_next_period
from churchit.cit_payroll.regular_pay import get_hourly_rows, get_regular_lines, get_unchecked_lines

RECORD_ONLY = "Record Only"
CALCULATE = "Calculate"
PACKS_HOOK = "churchit_payroll_packs"
# A month up to the 28th or the 31st is no longer than usual.
DAYS_THAT_MONTHS_DIFFER = 3


@dataclass(frozen=True)
class Problem:
	"""What somebody has to settle before a pay run is submitted, or only has to know when it is no stop."""

	message: str
	is_stop: bool = True
	can_mark_as_checked: bool = False
	# True when a tax table for the payday would settle it.
	needs_tax_table: bool = False
	# The page that settles it, and the words of its button.
	route: str = ""
	button: str = ""


@dataclass(frozen=True)
class AskedAmount:
	"""An amount that a pack cannot work out, so the window of a pay slip asks for it."""

	item: str
	owed_to: str
	# False while the regular pay has it, and no other pay on the slip makes that amount wrong.
	is_needed: bool
	# What to type, and where to look it up.
	note: str = ""
	address: str = ""


@dataclass(frozen=True)
class Form:
	"""A form that the church files with somebody, whatever number of pay runs it is about. Only one is open for
	each *key*. A form that was filed before *filed_since* was an earlier one."""

	key: str
	title: str
	due_date: date
	note: str = ""
	is_needed: bool = True
	filed_since: date | None = None


class RecordOnly:
	"""The treasurer types each line, from a payroll company or an accountant. A country's pack extends this."""

	# The currency a pack calculates in. Empty: the lines are typed, so any currency will do.
	currency = ""
	# The `tax_tables.TaxRates` of a pack that works out tax from yearly rates.
	tax_rates = None
	# The columns of the workers table for what a pack withholds: the label, and the items that add up in it.
	withheld_columns: tuple[tuple[str, tuple[str, ...]], ...] = ()
	# Whether one payment covers what all runs owe to the same payee for the same day.
	combines_payments = False

	def __init__(self, employer: Document):
		self.employer = employer

	def get_year_start(self, day: date) -> date:
		"""The first day of the tax year that *day* falls in."""
		first = getdate(self.employer.tax_year_starts_on or date(day.year, 1, 1))
		start = getdate(add_years(first, day.year - first.year))
		return start if start <= day else getdate(add_years(first, day.year - first.year - 1))

	def is_calculated(self, slip: Document, worker: Document) -> bool:
		"""True when this pack works out the lines of *slip*, and the treasurer types only what comes once."""
		return False

	def get_items(
		self, worker: Document | None = None, payday: date | None = None
	) -> dict[str, tuple[str, ...]]:
		"""{item: its kinds} to choose from for *worker*'s pay on *payday*, or today. Empty: any name will do."""
		return {}

	def get_kind_of_worker(self, slip: Document, worker: Document) -> str:
		"""What the workers table says of *worker*, such as "Staff"."""
		return ""

	def get_asked_amounts(self, slip: Document, worker: Document) -> list[AskedAmount]:
		"""The amounts that the window of a calculated *slip* asks for."""
		return []

	def get_reasons(self, slip: Document, worker: Document) -> list[str]:
		"""Why the amounts of a calculated *slip* are what they are, a sentence for each."""
		return []

	def get_tax_table(self, payday: date) -> str | None:
		"""The name of the tax table that a run on *payday* uses."""
		return None

	def get_lines(self, slip: Document, worker: Document) -> list[dict]:
		"""The lines of a draft *slip*: the ones typed for this payday, else *worker*'s regular pay."""
		typed = [line.as_dict() for line in slip.lines if line.is_typed]
		if typed or slip.no_regular_pay or slip.run_type != REGULAR:
			return typed
		return get_regular_lines(worker, getdate(slip.period_to))

	def get_taxable_pay(self, slip: Document, worker: Document) -> float:
		"""The part of the pay on *slip* that income tax is taken from, or 0 when the pack does not know it."""
		return 0

	def get_taxed_pay(self, lines: list) -> dict[str, float]:
		"""{column of the Payroll Register: pay} for each tax that is taken from another part of the pay on the *lines* of
		a slip than the income tax."""
		return {}

	def get_problems(self, slip: Document, worker: Document) -> list[Problem]:
		"""What stops *slip*, and what the treasurer should know about it."""
		if slip.no_regular_pay and not slip.lines:
			return []
		if not slip.lines or self.has_untyped_hours(slip, worker):
			return [Problem(_("type the amounts."))]
		if slip.run_type == REGULAR and slip.take_home_pay < 0:
			return [Problem(_("more is taken out than is paid. Check the amounts."))]
		return self.get_check_reminders(slip, worker)

	def has_untyped_hours(self, slip: Document, worker: Document) -> bool:
		"""True when *worker* is paid by the hour and this pack does not work out *slip*, so its regular pay is not all."""
		if self.is_calculated(slip, worker) or any(line.is_typed for line in slip.lines):
			return False
		return bool(get_hourly_rows(worker, getdate(slip.period_to)))

	def get_check_reminders(self, slip: Document, worker: Document) -> list[Problem]:
		"""A reminder while *slip* uses regular pay for fewer or more days than usual, and one while it uses amounts
		that nobody checked since this tax year started."""
		if any(line.is_typed for line in slip.lines):
			return []
		return [*self.get_period_reminders(slip, worker), *self.get_amount_reminders(slip, worker)]

	def get_period_reminders(self, slip: Document, worker: Document) -> list[Problem]:
		"""A reminder that *slip* pays for fewer or more days than usual."""
		usual_end = get_next_period(worker.pay_frequency, add_days(getdate(slip.period_from), -1))[1]
		extra_days = date_diff(slip.period_to, usual_end)
		if extra_days < 0:
			return [Problem(_("the pay period is shorter than usual. Check the amounts."), is_stop=False)]
		if extra_days > DAYS_THAT_MONTHS_DIFFER:
			return [Problem(_("the pay period is longer than usual. Check the amounts."), is_stop=False)]
		return []

	def get_amount_reminders(self, slip: Document, worker: Document) -> list[Problem]:
		"""A reminder that nobody checked the typed taxes on *slip* since this tax year started."""
		year_start = self.get_year_start(getdate(slip.payday))
		unchecked = get_unchecked_lines(worker, slip, year_start)
		if not unchecked:
			return []
		last_checked = min(getdate(row.checked_on or row.from_date) for row in unchecked)
		message = _("these lines were last checked in {0}. Tax tables can change in {1}.").format(
			last_checked.year, formatdate(year_start, "MMMM")
		)
		return [Problem(message, is_stop=False, can_mark_as_checked=True)]

	def get_due_items(self, run: Document, slips: list[Document]) -> list[dict]:
		"""The payments, and the forms about this run alone, that submitting *run* adds to Payments and Forms."""
		return [
			{
				"item_type": "Payment",
				"title": owed_to,
				"amount": amount,
				**self.get_payment_help(owed_to, run),
			}
			for owed_to, amount in get_owed(slips).items()
			if amount
		]

	def get_payment_help(self, payee: str, run: Document) -> dict:
		"""How to pay *payee* what *run* owes them, as `note`, and by when, as `due_date`, if the pack knows it."""
		return {}

	def get_forms_of_run(self, run: Document) -> list[Form]:
		"""The forms that *run* and others are about. They are looked at again when a run is submitted or canceled."""
		return []

	def get_year_form(self, year: int) -> dict | None:
		"""The form that this pack fills in for each worker and *year*: its `label`, its download `method` and `by_hand`.

		`by_hand` lists in sentences what the user still types. The Payroll Register shows it after the download.
		"""
		return None

	def get_forms_of_worker(self, worker: Document) -> list[Form]:
		"""The forms about *worker*, such as one that says that they started."""
		return []


def get_pack_classes() -> dict[str, type[RecordOnly]]:
	"""{country code: pack class}. For one country, the pack of the app that was installed last wins."""
	return {code: frappe.get_attr(paths[-1]) for code, paths in frappe.get_hooks(PACKS_HOOK, {}).items()}


def get_pack_class(country: str | None) -> type[RecordOnly] | None:
	"""The pack class of *country*, or None while no app has one."""
	code = country and frappe.get_cached_value("Country", country, "code")
	return get_pack_classes().get(code) if code else None


def get_pack(employer: Document | str) -> RecordOnly:
	"""What works out *employer*'s lines: its country's pack, or `RecordOnly`."""
	if isinstance(employer, str):
		employer = frappe.get_cached_doc("Cit Payroll Employer", employer)
	pack_class = get_pack_class(employer.country) if employer.calculation == CALCULATE else None
	return (pack_class or RecordOnly)(employer)


def extend_bootinfo(bootinfo) -> None:
	"""Name the countries with a pack, so the employer form offers Calculate only for those."""
	codes = list(get_pack_classes())
	countries = frappe.get_all("Country", filters={"code": ("in", codes)}, pluck="name") if codes else []
	bootinfo.churchit["payroll_countries"] = countries
