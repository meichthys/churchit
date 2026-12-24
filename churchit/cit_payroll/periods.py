# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The days that a payday pays for: a week, two weeks, half a month or a month, one period after the other.

Nothing here reads a pay slip. `paydays.py` learns from the slips where the periods end and which day pays for
them, and `turns.py` says whose turn it is.
"""

from calendar import monthrange
from datetime import date

from frappe.model.document import Document
from frappe.utils import add_days, add_months, date_diff, get_first_day, get_last_day, getdate

WEEKLY = "Weekly"
EVERY_OTHER_WEEK = "Every Other Week"
TWICE_A_MONTH = "Twice a Month"
MONTHLY = "Monthly"
DAYS = {WEEKLY: 7, EVERY_OTHER_WEEK: 14}

REGULAR = "Regular"
OPENING = "Opening"

MIDDLE = 15
# Day 31 stands for the last one of every month.
LAST_DAY = 31


def get_next_period(frequency: str, last_day: date) -> tuple[date, date]:
	"""The whole period that starts the day after *last_day*."""
	start = add_days(last_day, 1)
	if frequency in DAYS:
		return start, add_days(last_day, DAYS[frequency])
	if frequency == MONTHLY:
		return start, add_days(add_months(start, 1), -1)
	if start.day <= MIDDLE:
		return start, add_days(start, 14)
	# The second half of a month ends as many days into the next one as it started after the 16th.
	return start, add_days(get_last_day(start), start.day - 16)


def get_first_period(frequency: str, payday: date) -> tuple[date, date]:
	"""The usual period of *payday* where no earlier payday shows it. A payday in the first week of a month pays
	for the days before that month."""
	if frequency in DAYS:
		return add_days(payday, 1 - DAYS[frequency]), payday
	return get_calendar_period(frequency, add_days(payday, -7))


def get_calendar_period(frequency: str, day: date) -> tuple[date, date]:
	"""The month that *day* lies in, or the half of it for somebody paid twice a month."""
	first, last = get_first_day(day), get_last_day(day)
	if frequency == MONTHLY:
		return first, last
	middle = add_days(first, MIDDLE - 1)
	return (first, middle) if day <= middle else (add_days(middle, 1), last)


def get_end_days(frequency: str, end: date) -> tuple[int, ...]:
	"""The day of the month that the periods end on when one of them ends on *end*, or the two days of somebody who
	is paid twice a month."""
	day = LAST_DAY if end == get_last_day(end) else end.day
	if frequency == MONTHLY:
		return (day,)
	if day in (MIDDLE, LAST_DAY):
		return MIDDLE, LAST_DAY
	return (day - MIDDLE, day) if day > MIDDLE else (day, day + MIDDLE)


def get_ends(frequency: str, known_end: date, day: date) -> list[date]:
	"""The last days of the periods around *day* when one of them ends on *known_end*, the earliest first: two or
	more before *day*, and as many after it."""
	if frequency in DAYS:
		length = DAYS[frequency]
		nearest = add_days(known_end, date_diff(day, known_end) // length * length)
		return [add_days(nearest, length * number) for number in range(-2, 4)]
	return sorted(
		get_day_in_month(end_day, get_first_day(day, d_months=months))
		for months in range(-2, 4)
		for end_day in get_end_days(frequency, known_end)
	)


def get_day_in_month(day: int, month: date) -> date:
	"""*day* of the month of *month*, or its last day when the month is shorter."""
	return date(month.year, month.month, min(day, monthrange(month.year, month.month)[1]))


def clip_to_employment(worker: Document, start: date, end: date) -> tuple[date, date]:
	"""*start* to *end* without the days before *worker* started or after they left."""
	first = getdate(worker.start_date)
	while end < first:
		start, end = get_next_period(worker.pay_frequency, end)
	last = getdate(worker.end_date) if worker.end_date else end
	return max(start, first), max(start, min(end, last))


def is_employed_in_month(worker: Document, day: date) -> bool:
	"""True when *worker* worked here on some day of the month of *day*."""
	return getdate(worker.start_date) <= get_last_day(day) and (
		not worker.end_date or getdate(worker.end_date) >= get_first_day(day)
	)
