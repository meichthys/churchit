# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""When a church that pays the IRS each month has to pay and to file: IRS Publications 15 and 509.

A day that is a Saturday, a Sunday or a legal holiday moves to the next business day. The holidays are those of the
District of Columbia (26 U.S.C. 7503).
"""

from datetime import date, timedelta

from frappe.utils import add_months, get_first_day, get_last_day, getdate

MONDAY, THURSDAY, SATURDAY, SUNDAY = 0, 3, 5, 6
DEPOSIT_DAY = 15
NEW_HIRE_DAYS = 20
# Somebody who comes back after this many days counts as a new hire again.
REHIRE_DAYS = 60


def get_deposit_day(payday: date) -> date:
	"""The last day to pay the IRS what was withheld on *payday*."""
	return get_business_day(getdate(add_months(payday.replace(day=1), 1)).replace(day=DEPOSIT_DAY))


def get_quarter(day: date) -> tuple[date, date]:
	"""The first and the last day of the quarter that *day* falls in."""
	first = date(day.year, (day.month - 1) // 3 * 3 + 1, 1)
	return first, getdate(get_last_day(add_months(first, 2)))


def get_filing_day(quarter_end: date) -> date:
	"""The last day to file the return of the quarter that ends on *quarter_end*."""
	return get_business_day(getdate(get_last_day(add_months(get_first_day(quarter_end), 1))))


def get_business_day(day: date) -> date:
	"""*day*, or the first business day after it."""
	while day.weekday() >= SATURDAY or day in get_holidays(day.year):
		day += timedelta(days=1)
	return day


def get_holidays(year: int) -> set[date]:
	"""The legal holidays of *year*, on the days when offices close for them. New Year's Day of the next year can be
	one of them."""
	fixed = [(1, 1), (4, 16), (6, 19), (7, 4), (11, 11), (12, 25)]  # April 16: Emancipation Day
	days = [date(year, *day) for day in fixed] + [date(year + 1, 1, 1)]
	return {
		*(get_observed_day(day) for day in days),
		get_nth_weekday(year, 1, MONDAY, 3),  # Birthday of Martin Luther King, Jr.
		get_nth_weekday(year, 2, MONDAY, 3),  # Washington's Birthday
		get_nth_weekday(year, 6, MONDAY, 1) - timedelta(days=7),  # Memorial Day
		get_nth_weekday(year, 9, MONDAY, 1),  # Labor Day
		get_nth_weekday(year, 10, MONDAY, 2),  # Columbus Day
		get_nth_weekday(year, 11, THURSDAY, 4),  # Thanksgiving Day
	}


def get_observed_day(day: date) -> date:
	"""The Friday before a holiday on a Saturday, and the Monday after one on a Sunday."""
	return day + timedelta(days={SATURDAY: -1, SUNDAY: 1}.get(day.weekday(), 0))


def get_nth_weekday(year: int, month: int, weekday: int, number: int) -> date:
	first = date(year, month, 1)
	return first + timedelta(days=(weekday - first.weekday()) % 7 + 7 * (number - 1))
