# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Why the amounts of a pay slip that the US pack worked out are what they are, a sentence for each rule."""

from frappe import _
from frappe.model.document import Document
from frappe.utils import flt, formatdate, getdate

from churchit.cit_payroll.lines import PAY, WITHHELD
from churchit.cit_payroll_us.doctype.cit_us_tax_answers.cit_us_tax_answers import (
	NEW_FORM_SINCE,
	CitUSTaxAnswers,
)
from churchit.cit_payroll_us.items import MEDICARE, SOCIAL_SECURITY, STATE_TAX
from churchit.cit_payroll_us.social_security import LOWEST_YEARLY_PAY, add_up_pay
from churchit.utils import LONG_DATE_FORMAT


def get_reasons(pack, slip: Document, worker: Document) -> list[str]:
	"""The reasons for the lines of the calculated *slip* of *worker*, whose *pack* made them."""
	answers = pack.get_answers(slip, worker)
	reasons = [*get_housing_reasons(pack, slip), *get_income_tax_reasons(pack, slip, worker)]
	if answers.is_minister:
		reasons.append(_("A church takes no Social Security or Medicare from a minister."))
	else:
		reasons.extend(get_social_security_reasons(pack, slip, worker))
	if any(line.item == STATE_TAX and line.amount for line in slip.lines):
		reasons.append(_("The state tax is the amount that somebody looked up and typed."))
	return reasons


def get_housing_reasons(pack, slip: Document) -> list[str]:
	housing = sum(flt(line.amount) - flt(line.taxable_base) for line in slip.lines if line.kind == PAY)
	if not housing:
		return []
	message = _("{0} is housing that the church approved before the payday, so it is not taxed.")
	return [message.format(pack.format_amount(housing))]


def get_income_tax_reasons(pack, slip: Document, worker: Document) -> list[str]:
	answers, table = pack.get_answers(slip, worker), pack.get_table(getdate(slip.payday))
	if not answers.is_income_tax_withheld:
		return [_("No federal tax is withheld, because the worker did not ask for it.")]
	if pack.is_exempt(slip, worker):
		message = _("No federal tax is withheld, because the worker is exempt until {0}.")
		return [message.format(formatdate(answers.exemption_end, LONG_DATE_FORMAT))]
	if not (table and answers.has_the_whole_w4):
		return []
	year = table.from_date.year
	if not answers.is_w4_asked_for or answers.exemption_end:
		message = _(
			"The federal tax comes from the IRS tables of {0} for a single worker, because there is no valid Form W-4."
		)
		return [message.format(year)]
	extra = 0 if slip.no_regular_pay else flt(answers.extra_withholding)
	return [get_w4_reason(pack, answers, year, extra)]


def get_w4_reason(pack, answers: CitUSTaxAnswers, year: int, extra: float) -> str:
	is_old_form = getdate(answers.w4_signed_on) < NEW_FORM_SINCE
	status = _(answers.old_marital_status if is_old_form else answers.filing_status)
	if not extra:
		return _("The federal tax comes from the IRS tables of {0} for: {1}.").format(year, status)
	return _(
		"The federal tax comes from the IRS tables of {0} for: {1}. It includes {2} more on each payday, as the worker asked."
	).format(year, status, pack.format_amount(extra))


def get_social_security_reasons(pack, slip: Document, worker: Document) -> list[str]:
	"""What Social Security and Medicare are taken from, and why one of them can be missing."""
	if pack.has_opted_out:
		return [_("No Social Security or Medicare, because the church opted out with Form 8274.")]
	table = pack.get_table(getdate(slip.payday))
	if not table:
		return []
	bases = {line.item: flt(line.taxable_base) for line in slip.lines if line.kind == WITHHELD}
	medicare_base, social_security_base = bases.get(MEDICARE, 0), bases.get(SOCIAL_SECURITY, 0)
	pay = add_up_pay(slip.lines)
	if not (medicare_base or social_security_base):
		if pack.get_earlier_pay(slip, worker).total + pay >= LOWEST_YEARLY_PAY:
			return []
		message = _("No Social Security or Medicare, because the worker got less than {0} this year.")
		return [message.format(pack.format_amount(LOWEST_YEARLY_PAY))]
	reasons = []
	if medicare_base != pay:
		reasons.append(
			_("Both taxes also make up for earlier pay of this year that they were not taken from.")
		)
	if social_security_base == medicare_base:
		message = _("Social Security is 6.2% and Medicare is 1.45% of {0}. The church pays the same on top.")
		return [message.format(pack.format_amount(medicare_base)), *reasons]
	message = _(
		"Medicare is 1.45% of {0}. Social Security is 6.2% of {1}, because it stops once the year's pay reaches {2}. The church pays the same on top."
	)
	amounts = (medicare_base, social_security_base, table.rates["wage_base"])
	return [message.format(*map(pack.format_amount, amounts)), *reasons]
