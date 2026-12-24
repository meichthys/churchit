# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Which day usually pays for a period, learned from the last paydays.

What most of them agree on counts. So the next payday stays where it was after one that moved for a holiday, came
late or had other days typed on it.
"""

from bisect import bisect_right
from dataclasses import dataclass
from datetime import date
from functools import cached_property
from statistics import mode

from frappe.utils import add_days, add_months, date_diff, get_first_day

from churchit.cit_payroll.periods import (
	DAYS,
	LAST_DAY,
	MIDDLE,
	get_day_in_month,
	get_end_days,
	get_ends,
	get_next_period,
)

FRIDAY = 4
# So many show the weekday or the day of the month, even when two holidays in a row moved it.
PAYDAYS_TO_LEARN_FROM = 6
# How long after a period its payday comes can change on purpose, so fewer decide on that.
LAST_THREE = 3


class PaydayPattern:
	"""Where the periods of a worker end, and which day usually pays for each of them.

	*paid* holds the payday and the last day of the period of earlier pay slips, the newest first. They can be those
	of colleagues, so *ends* names the last days of the periods with this *frequency* again.
	"""

	def __init__(self, frequency: str, paid: list[tuple[date, date]], ends: list[date]):
		self.frequency = frequency
		self.paid = paid
		self.ends = ends

	@cached_property
	def known_end(self) -> date:
		"""The last day of a usual period. Without an earlier one, that of a month."""
		ends = self.ends[:PAYDAYS_TO_LEARN_FROM] or [date(2000, 1, LAST_DAY)]
		if self.frequency in DAYS:
			places = [end.toordinal() % DAYS[self.frequency] for end in ends]
		else:
			places = [get_end_days(self.frequency, end) for end in ends]
		return ends[places.index(mode(places))]

	def get_end_from(self, day: date) -> date:
		"""The last day of the period that *day* lies in."""
		return next(end for end in get_ends(self.frequency, self.known_end, day) if end >= day)

	def get_end_after(self, end: date) -> date:
		"""The last day of the period that follows one up to *end*. After odd days that somebody typed, the usual
		last day that is nearest to a whole period later."""
		whole = get_next_period(self.frequency, end)[1]
		later = [day for day in get_ends(self.frequency, self.known_end, whole) if day > end]
		return min(later, key=lambda day: abs(date_diff(day, whole)))

	def get_end_before(self, end: date) -> date:
		"""The last day of the period before the one that *end* lies in."""
		return [day for day in get_ends(self.frequency, self.known_end, end) if day < end][-1]

	def get_payday(self, end: date) -> date:
		"""The day that usually pays for the period up to *end*."""
		if self.frequency in DAYS:
			return add_days(end, self.days_after)
		if place := self.places.get(is_first_half(end)):
			day, months = place
			return get_payday_in_month(day, add_months(end, months))
		return move_off_weekend(add_days(end, self.days_after_half))

	@cached_property
	def weekday(self) -> int:
		"""The weekday of the paydays, a Friday until one shows it."""
		weekdays = [payday.weekday() for payday, _end in self.paid[:PAYDAYS_TO_LEARN_FROM]]
		return mode(weekdays[::-1] or [FRIDAY])

	@cached_property
	def days_after(self) -> int:
		"""How many days after a period by the week its payday comes."""
		paid = self.paid[:LAST_THREE][::-1]
		return mode([date_diff(move_to_weekday(payday, self.weekday), end) for payday, end in paid] or [0])

	@cached_property
	def places(self) -> dict[bool, tuple[int, int]]:
		"""{is it the first half of the month: (the day of the month that pays for it, how many months later)}, for the
		periods that a payday shows."""
		places = {}
		for in_first_half in (True, False):
			paid = [pair for pair in self.paid if is_first_half(pair[1]) == in_first_half]
			if paid:
				day = get_usual_day([payday for payday, _end in paid[:PAYDAYS_TO_LEARN_FROM]])
				months = mode(get_months_after(day, *pair) for pair in paid[:LAST_THREE])
				places[in_first_half] = day, months
		return places

	@cached_property
	def days_after_half(self) -> int:
		"""How many days after a half of the month its payday comes, while only a payday for the other half shows it."""
		if not self.paid:
			return 0
		end = self.paid[0][1]
		day, months = self.places[is_first_half(end)]
		return date_diff(get_day_in_month(day, add_months(end, months)), end)


@dataclass(frozen=True)
class Series:
	"""The usual paydays of somebody who is paid by the week: every *length* days around *known*, from *first* to
	*last*."""

	known: date
	length: int
	first: date
	last: date

	def get_around(self, day: date) -> list[date]:
		nearest = add_days(self.known, date_diff(day, self.known) // self.length * self.length)
		paydays = (add_days(nearest, self.length * number) for number in range(-6, 7))
		return [payday for payday in paydays if self.first <= payday <= self.last]


class WeeklyPaydays:
	"""The paydays of the workers who are paid by the week. The others are paid on one of them too, unless the church
	pays those on another day.

	*used* holds the paydays on which somebody was paid by the week.
	"""

	def __init__(self, series: set[Series], used: set[date]):
		self.series = series
		self.used = used
		self._around = {}

	def get_around(self, day: date) -> list[date]:
		"""The usual paydays around *day*, the earliest first."""
		if day not in self._around:
			self._around[day] = sorted(
				{payday for series in self.series for payday in series.get_around(day)}
			)
		return self._around[day]

	def is_running(self, end: date) -> bool:
		"""True when somebody is paid by the week around *end*, the last day of a period."""
		return any(
			0 <= date_diff(end, payday) < series.length
			for series in self.series
			for payday in series.get_around(end)
		)

	def get_payday(self, pattern: PaydayPattern, end: date) -> date:
		"""The payday for the month or the half up to *end* of somebody with this *pattern*: as many weekly paydays
		before or after its last day as the last times."""
		usual = pattern.get_payday(end)
		if not self.is_running(end):
			return usual
		weekly = self.get_around(end)
		pairs = [pair for pair in pattern.paid[:PAYDAYS_TO_LEARN_FROM] if self.is_running(pair[1])]
		if not pairs:
			# The first time beside somebody who is paid by the week.
			latest = usual if pattern.paid else end
			return max((payday for payday in weekly if payday <= latest), default=usual)

		places = [self.get_place(*pair) for pair in pairs if pair[0] in self.used]
		own_days = sum(pattern.get_payday(paid_end) == payday for payday, paid_end in pairs)
		if not places or places.count(mode(places)) < own_days:
			return usual
		number = bisect_right(weekly, end) + mode(places)
		return weekly[number] if 0 <= number < len(weekly) else usual

	def get_place(self, payday: date, end: date) -> int:
		"""How many weekly paydays after *end* the *payday* is: 0 for the first one, -1 for the last one before."""
		weekly = self.get_around(end)
		nearest = min(weekly, key=lambda day: abs(date_diff(day, payday)))
		return weekly.index(nearest) - bisect_right(weekly, end)


def is_first_half(end: date) -> bool:
	"""True for a period that ends in the first half of a month."""
	return end.day <= MIDDLE


def get_months_after(day: int, payday: date, end: date) -> int:
	"""How many months after *end* the *day* of the month comes that *payday* is nearest to."""
	return min(
		range(-1, 4),
		key=lambda months: abs(date_diff(payday, get_payday_in_month(day, add_months(end, months)))),
	)


def get_usual_day(paydays: list[date]) -> int:
	"""The day of the month that most of *paydays*, the newest first, stand for. Of two that fit as many, the one that
	fits the oldest, then the last day of the month and the 15th."""

	def get_fit(day: int) -> tuple[int, bool]:
		return sum(stands_for(payday, day) for payday in paydays), stands_for(paydays[-1], day)

	# A Friday can stand for the Saturday or the Sunday after it.
	days = (add_days(payday, later).day for payday in reversed(paydays) for later in range(3))
	return max(dict.fromkeys((LAST_DAY, MIDDLE, *days)), key=get_fit)


def stands_for(payday: date, day: int) -> bool:
	"""True when *payday* is *day* of its month or of the next one, off the weekend."""
	return payday in (
		get_payday_in_month(day, payday),
		get_payday_in_month(day, get_first_day(payday, d_months=1)),
	)


def get_payday_in_month(day: int, month: date) -> date:
	"""*day* of the month of *month*, off the weekend. Day 31 is the last one of every month."""
	return move_off_weekend(get_day_in_month(day, month))


def move_off_weekend(day: date) -> date:
	"""*day*, or the Friday before it when it is a Saturday or a Sunday."""
	return add_days(day, -max(0, day.weekday() - FRIDAY))


def move_to_weekday(day: date, weekday: int) -> date:
	"""The *weekday* that the payday *day* stands for: two days later at the most, or four days earlier, like the
	Friday before a long weekend for the Tuesday after it."""
	days_later = (weekday - day.weekday()) % 7
	return add_days(day, days_later if days_later <= 2 else days_later - 7)
