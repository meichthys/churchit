# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Federal income tax for one payday: Worksheet 1A of IRS Publication 15-T, the percentage method.

Plain Python with exact decimals and no database, so that the tests can compare thousands of printed IRS amounts.
*rates* is the `rates` part of a file in `rates/`.
"""

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from itertools import pairwise

SINGLE, MARRIED, HEAD_OF_HOUSEHOLD = "single", "married", "head_of_household"
STATUSES = (SINGLE, MARRIED, HEAD_OF_HOUSEHOLD)
ONE_JOB, TWO_JOBS = "one_job", "two_jobs"
PERCENTS = (0, 10, 12, 22, 24, 32, 35, 37)


@dataclass(frozen=True)
class W4:
	"""The answers on a Form W-4 from 2020 or later. The yearly amounts are for the whole year, *extra* for a payday."""

	status: str = SINGLE
	has_two_jobs: bool = False
	credits: Decimal = Decimal(0)
	other_income: Decimal = Decimal(0)
	deductions: Decimal = Decimal(0)
	extra: Decimal = Decimal(0)


def to_decimal(value) -> Decimal:
	"""*value* as the exact number that a person typed, not the nearest binary one."""
	return Decimal(str(value or 0))


def round_to_cent(amount: Decimal) -> Decimal:
	return amount.quantize(Decimal("0.01"), ROUND_HALF_UP)


def get_income_tax(rates: dict, taxable_pay: Decimal, paydays: int, w4: W4) -> Decimal:
	"""The tax to withhold from *taxable_pay* of one payday, for somebody with this many *paydays* in a year."""
	return round_to_cent(get_exact_income_tax(rates, taxable_pay, paydays, w4))


def get_exact_income_tax(rates: dict, taxable_pay: Decimal, paydays: int, w4: W4) -> Decimal:
	"""The same before it is rounded. The worksheet rounds only once, at its end."""
	adjustment = 0 if w4.has_two_jobs else get_adjustment(rates, w4.status)
	yearly_pay = taxable_pay * paydays + w4.other_income - w4.deductions - adjustment
	yearly_tax = get_yearly_tax(rates, max(yearly_pay, Decimal(0)), w4)
	return max((yearly_tax - w4.credits) / paydays, Decimal(0)) + w4.extra


def get_adjustment(rates: dict, status: str) -> Decimal:
	"""What the worksheet takes off the yearly pay, unless the box for two jobs is ticked."""
	return to_decimal(rates["adjustment"][MARRIED if status == MARRIED else "other"])


def get_yearly_tax(rates: dict, yearly_pay: Decimal, w4: W4) -> Decimal:
	brackets = rates["brackets"][TWO_JOBS if w4.has_two_jobs else ONE_JOB][w4.status]
	start, tax, percent = next(row for row in map(to_decimals, reversed(brackets)) if yearly_pay >= row[0])
	return tax + (yearly_pay - start) * percent / 100


def to_decimals(row: list) -> tuple[Decimal, ...]:
	return tuple(to_decimal(value) for value in row)


def convert_old_form(rates: dict, is_married: bool, allowances: int, extra: Decimal) -> W4:
	"""A Form W-4 from before 2020 as the answers of a newer one, by the "computational bridge" of the IRS."""
	status = MARRIED if is_married else SINGLE
	return W4(
		status=status,
		other_income=get_adjustment(rates, status),
		deductions=to_decimal(rates["allowance"]) * allowances,
		extra=extra,
	)


def make_brackets(starts: list) -> list[list]:
	"""The rows of one tax table, [start, tax on the pay below it, percent], from the seven *starts* above $0."""
	rows, tax = [[0, 0, PERCENTS[0]]], Decimal(0)
	for start, percent in zip(starts, PERCENTS[1:], strict=True):
		below, _tax, percent_below = rows[-1]
		tax += (to_decimal(start) - to_decimal(below)) * percent_below / 100
		rows.append([start, float(round_to_cent(tax)), percent])
	return rows


def check_rates(rates: dict) -> None:
	"""Raise a ValueError when *rates* cannot be right: a missing table, or brackets that do not follow each other."""
	for jobs in (ONE_JOB, TWO_JOBS):
		for status in STATUSES:
			rows = [to_decimals(row) for row in rates["brackets"][jobs][status]]
			name = f"{jobs} {status}"
			if tuple(int(percent) for _start, _tax, percent in rows) != PERCENTS:
				raise ValueError(f"{name}: the percentages are not {PERCENTS}")
			for (start, tax, percent), (next_start, next_tax, _next) in pairwise(rows):
				if next_start <= start:
					raise ValueError(f"{name}: {next_start} is not above {start}")
				# The IRS adds up from amounts that it did not round, so its own tables differ by a few cents.
				if abs(tax + (next_start - start) * percent / 100 - next_tax) > 1:
					raise ValueError(f"{name}: the tax at {next_start} does not follow from the row above")
	if not 0 < to_decimal(rates["allowance"]) < to_decimal(rates["adjustment"]["other"]):
		raise ValueError("the allowance is not between 0 and the adjustment")
	if to_decimal(rates["adjustment"][MARRIED]) <= to_decimal(rates["adjustment"]["other"]):
		raise ValueError("the adjustment for a married couple is not the higher one")


def check_wage_base(rates: dict) -> None:
	"""Raise a ValueError when *rates* have no Social Security wage base, which Publication 15-T does not print."""
	if to_decimal(rates.get("wage_base")) <= to_decimal(rates["adjustment"]["other"]):
		raise ValueError("the Social Security wage base is missing or too low")


def check_examples(rates: dict, examples: list[dict]) -> None:
	"""Raise a ValueError when *rates* do not give the tax of a worked example, or when there is none."""
	if not examples:
		raise ValueError("there are no worked examples")
	for example in examples:
		w4 = W4(status=example["status"], has_two_jobs=example.get("two_jobs", False))
		tax = get_income_tax(rates, to_decimal(example["pay"]), example["paydays"], w4)
		if tax != to_decimal(example["tax"]):
			raise ValueError(f"the example {example} gives {tax}")
