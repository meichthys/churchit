# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Whose turn it is on a payday, for which days, and which payday comes next.

A submitted Regular run settles the periods that it pays or skips. `Cit Pay Slip.settles_period` keeps that answer
(`settling.py`), so a later change on a worker moves nothing that is past. The next period of a worker follows the
last settled one. It is due from its usual payday on, until it is settled or the next one is due.

These are only the first answers: the treasurer can add somebody, and type another payday and other days.
"""

from dataclasses import dataclass
from datetime import date
from functools import cached_property

import frappe
from frappe.model.document import Document
from frappe.utils import add_days, date_diff, getdate

from churchit.cit_payroll.paydays import PaydayPattern, Series, WeeklyPaydays
from churchit.cit_payroll.periods import (
	DAYS,
	MONTHLY,
	REGULAR,
	TWICE_A_MONTH,
	get_calendar_period,
	get_first_period,
	get_next_period,
)

# How long before its usual day a payday can be: it moves off a holiday, and a month is often paid a week early.
EARLY_DAYS = 3
EARLY_DAYS_IN_A_HALF = 4
EARLY_DAYS_IN_A_MONTH = 8
CHRISTMAS_EVE = (12, 24)
# The first payday of a new worker by the week can miss this many days of a whole period.
MISSING_DAYS = 5
# The first period of a new worker, or after another How Often Paid, reaches back to the first unpaid day, unless that
# is longer ago than two months.
TWO_MONTHS = 62


@dataclass(frozen=True)
class Turn:
	"""The days that a payday pays a worker for, and whether it is their turn."""

	start: date
	end: date
	is_due: bool = False

	@property
	def days(self) -> tuple[date, date]:
		return self.start, self.end


class Turns:
	"""The turns of all workers of one employer on one *payday*.

	*slips* are those of the employer's submitted Regular runs that settle a period.
	"""

	def __init__(self, workers: list[Document], slips: list[frappe._dict], payday: date):
		self.workers = workers
		self.payday = payday
		self.slips = sorted(
			(slip for slip in slips if slip.payday < payday), key=lambda slip: slip.payday, reverse=True
		)
		self.later_slips = [slip for slip in slips if slip.payday >= payday]
		self.telling_slips = self.get_telling_slips()
		self.paid = self.get_paid()
		self._patterns = {}
		self.weekly = self.get_weekly_paydays()

	def get_telling_slips(self) -> list[frappe._dict]:
		"""The paid slips that show the usual paydays, the newest first. One for days that were paid already, or before
		ones that were settled, came late, and the last one of somebody who left can end on any day."""
		left_on = {worker.name: get_employment(worker)[1] for worker in self.workers}
		newest = {}
		telling = []
		for slip in reversed(self.slips):
			before = newest.get(slip.worker, (date.min, False))
			is_late = (slip.period_to, False) < before
			if not (is_late or slip.no_regular_pay or slip.period_to == left_on.get(slip.worker)):
				telling.append(slip)
			newest[slip.worker] = max(before, (slip.period_to, not slip.no_regular_pay))
		return telling[::-1]

	def get_paid(self) -> dict[str, dict[tuple[date, date], set[str]]]:
		"""{How Often Paid: {(payday, last day of the period): the workers who were paid}}, the newest first."""
		paid = {}
		for slip in self.telling_slips:
			pairs = paid.setdefault(slip.pay_frequency, {})
			pair = slip.payday, slip.period_to
			if pair in pairs or len(pairs) < 24:
				pairs.setdefault(pair, set()).add(slip.worker)
		return paid

	def get_weekly_paydays(self) -> WeeklyPaydays:
		"""The paydays of the workers who are paid by the week, which the others are paid on too."""
		series = set()
		for worker in self.workers:
			if worker.pay_frequency in DAYS:
				length = DAYS[worker.pay_frequency]
				pattern = self.get_pattern(worker)
				started_on, left_on = get_employment(worker)
				end = pattern.known_end if pattern.ends else self.get_first_week(worker)[1]
				last = date.max if left_on == date.max else add_days(left_on, length + pattern.days_after - 1)
				first = add_days(started_on, pattern.days_after)
				series.add(Series(pattern.get_payday(end), length, first, last))
		return WeeklyPaydays(series, {slip.payday for slip in self.slips if slip.pay_frequency in DAYS})

	def get_turn(self, worker: Document) -> Turn:
		"""The days that the payday pays *worker* for."""
		started_on, left_on = get_employment(worker)
		if self.is_fully_paid(worker):
			last = self.get_last_slip(worker)
			return Turn(last.period_from, last.period_to)

		start, end = self.get_open_period(worker)
		if end < left_on and (settled_until := self.get_settled_until(worker)) and settled_until >= end:
			# The colleagues have been paid for these days, so an early payday is the one for the next period.
			following = self.get_pattern(worker).get_end_after(end)
			if self.has_come(worker, following):
				start, end = add_days(end, 1), following
		is_due = self.is_first_payday(worker, end) or self.has_come(worker, end)
		if left_on < start:
			# They left before the first payday in Churchit.
			pattern = self.get_pattern(worker)
			end = pattern.get_end_from(left_on)
			start, is_due = add_days(pattern.get_end_before(end), 1), False
		start, end = max(start, started_on), min(end, left_on)
		is_due = is_due and started_on <= self.payday and not self.is_settled_later(worker, start, end)
		return Turn(start, end, is_due)

	@property
	def suggested_payday(self) -> date | None:
		"""The first usual payday from this one on that pays somebody."""
		paydays = (self.get_next_payday(worker) for worker in self.workers)
		return min((payday for payday in paydays if payday), default=None)

	def get_next_payday(self, worker: Document) -> date | None:
		"""The first usual payday from this one on that pays *worker*, or None when they left and are fully paid."""
		started_on, left_on = get_employment(worker)
		start, end = self.get_open_period(worker)
		if self.is_fully_paid(worker) or left_on < start:
			return None

		earliest = max(self.payday, started_on)
		pattern = self.get_pattern(worker)
		if worker.pay_frequency in DAYS and not pattern.ends:
			return self.get_first_weekly_payday(worker, earliest)
		# The colleagues can be paid already for the period in which a new worker started.
		settled_until = (not self.get_last_slip(worker) and self.get_settled_until(worker)) or date.min
		while (payday := self.get_usual_payday(worker, end)) < earliest or end <= settled_until:
			end = pattern.get_end_after(end)
		return payday

	def get_last_slip(self, worker: Document) -> frappe._dict | None:
		"""The slip that settled the last days of *worker*. One from before the Start Date belongs to an earlier time
		here."""
		own = [
			slip
			for slip in self.slips
			if slip.worker == worker.name and slip.period_to >= getdate(worker.start_date)
		]
		return max(own, key=lambda slip: slip.period_to, default=None)

	def is_fully_paid(self, worker: Document) -> bool:
		"""True when *worker* left and got the pay for their last days."""
		last = self.get_last_slip(worker)
		return bool(last) and last.period_to >= get_employment(worker)[1]

	def get_open_period(self, worker: Document) -> tuple[date, date]:
		"""The first period of *worker* that is not settled, or the newest one whose usual payday has come."""
		pattern = self.get_pattern(worker)
		last = self.get_last_slip(worker)
		unpaid_from = self.get_unpaid_from(worker)
		if last and last.pay_frequency == worker.pay_frequency:
			start, end = unpaid_from, pattern.get_end_after(last.period_to)
			unpaid_from = None
		elif worker.pay_frequency in DAYS and not pattern.ends:
			return self.get_first_week(worker)
		elif not pattern.paid and not self.weekly.is_running(self.payday):
			return self.get_first_months(worker)
		else:
			end = self.get_first_end(worker)
			start = add_days(pattern.get_end_before(end), 1)

		while end < get_employment(worker)[1]:
			following = pattern.get_end_after(end)
			following_payday = self.get_usual_payday(worker, following)
			# Two halves can share a payday when it falls on February 15. The second one then waits for the next payday.
			if following_payday > self.payday or following_payday <= self.get_usual_payday(worker, end):
				break
			start, end = add_days(end, 1), following

		return self.get_first_day(worker, start) if unpaid_from else start, end

	def get_unpaid_from(self, worker: Document) -> date | None:
		"""The first day of *worker* that no payday settled, or None for somebody who worked here before the first payday
		in Churchit: nothing shows what they got then."""
		if last := self.get_last_slip(worker):
			return add_days(last.period_to, 1)
		started_on = getdate(worker.start_date)
		first_day = min((slip.period_from for slip in self.slips), default=date.max)
		return started_on if started_on >= first_day else None

	def get_first_day(self, worker: Document, start: date) -> date:
		"""The first day of the first period of *worker* that usually starts on *start*. No unpaid day stays out."""
		unpaid_from = self.get_unpaid_from(worker)
		return unpaid_from if unpaid_from and date_diff(start, unpaid_from) <= TWO_MONTHS else start

	def get_settled_until(self, worker: Document) -> date | None:
		"""The last day of a period like the ones of *worker* that colleagues are paid for, or None."""
		ends = [slip.period_to for slip in self.telling_slips if is_same_kind(slip, worker)]
		return self.get_pattern(worker).get_end_before(add_days(max(ends), 1)) if ends else None

	def get_first_end(self, worker: Document) -> date:
		"""The last day of the first period of *worker*: the same as the colleagues'."""
		pattern = self.get_pattern(worker)
		unpaid_from = self.get_unpaid_from(worker)
		settled_until = self.get_settled_until(worker)
		if settled_until and not (unpaid_from and unpaid_from > pattern.get_end_before(settled_until)):
			return pattern.get_end_after(settled_until)
		if unpaid_from:
			end = pattern.get_end_from(unpaid_from)
			# They can start after the payday for their first days.
			return pattern.get_end_after(end) if self.get_usual_payday(worker, end) < unpaid_from else end

		end = pattern.get_end_before(self.payday)
		while self.get_usual_payday(worker, end) < add_days(self.payday, -EARLY_DAYS):
			end = pattern.get_end_after(end)
		return end

	def get_first_months(self, worker: Document) -> tuple[date, date]:
		"""The period of *worker* on the first payday for months or halves here."""
		start, end = get_first_period(worker.pay_frequency, self.payday)
		if unpaid_from := self.get_unpaid_from(worker):
			# What they worked already comes first, so the end that is nearest to the payday.
			periods = [get_calendar_period(worker.pay_frequency, unpaid_from)]
			while periods[-1][1] < self.payday:
				periods.append(get_next_period(worker.pay_frequency, periods[-1][1]))
			start, end = min(periods, key=lambda period: abs(date_diff(period[1], self.payday)))
		return self.get_first_day(worker, start), end

	def is_first_payday(self, worker: Document, end: date) -> bool:
		"""True when this is the first payday for months or halves here, which shows when the church pays, and *end* its
		period. A month is paid together with its second half."""
		if (
			worker.pay_frequency in DAYS
			or self.get_pattern(worker).paid
			or self.weekly.is_running(self.payday)
		):
			return False
		has_halves = any(
			other.pay_frequency == TWICE_A_MONTH and is_employed(other, self.payday) for other in self.workers
		)
		return end == get_first_period(TWICE_A_MONTH if has_halves else MONTHLY, self.payday)[1]

	def get_first_week(self, worker: Document) -> tuple[date, date]:
		"""The period of *worker* on the first payday of its kind here. That payday shows the weekday."""
		pattern = self.get_pattern(worker)
		end = add_days(self.payday, -pattern.days_after)
		start = add_days(end, 1 - DAYS[worker.pay_frequency])
		unpaid_from = self.get_unpaid_from(worker)
		if not unpaid_from:
			return start, end
		first_payday = self.get_first_weekly_payday(worker, unpaid_from)
		if self.payday < add_days(first_payday, -EARLY_DAYS):
			return unpaid_from, add_days(first_payday, -pattern.days_after)
		return self.get_first_day(worker, start), end

	def get_first_weekly_payday(self, worker: Document, earliest: date) -> date:
		"""The first payday from *earliest* on that pays a new *worker* by the week for most of a whole period."""
		pattern = self.get_pattern(worker)
		if unpaid_from := self.get_unpaid_from(worker):
			days = DAYS[worker.pay_frequency] - MISSING_DAYS + pattern.days_after
			earliest = max(earliest, add_days(unpaid_from, days))
		return add_days(earliest, (pattern.weekday - earliest.weekday()) % 7)

	def is_settled_later(self, worker: Document, start: date, end: date) -> bool:
		"""True when a run for this or a later payday settled some of these days."""
		return any(
			slip.worker == worker.name and slip.period_from <= end and slip.period_to >= start
			for slip in self.later_slips
		)

	def has_come(self, worker: Document, end: date) -> bool:
		"""True when this payday can be the one for the period of *worker* up to *end*. It can come early, unless it is
		nearer to the last usual one that somebody still waits for."""
		usual = self.get_usual_payday(worker, end)
		if self.payday >= usual:
			return True
		if worker.pay_frequency in DAYS or self.weekly.is_running(end):
			early = EARLY_DAYS
		elif worker.pay_frequency == MONTHLY or (usual.month, usual.day) >= CHRISTMAS_EVE:
			early = EARLY_DAYS_IN_A_MONTH
		else:
			early = EARLY_DAYS_IN_A_HALF
		return date_diff(usual, self.payday) <= min(early, self.days_since_usual_payday)

	@cached_property
	def days_since_usual_payday(self) -> int:
		"""How long ago the last usual payday was that somebody still waits for: 0 when it is this one."""
		usual_paydays = (
			self.get_usual_payday(worker, self.get_open_period(worker)[1])
			for worker in self.workers
			if self.get_pattern(worker).paid
			and getdate(worker.start_date) <= self.payday
			and not self.is_fully_paid(worker)
		)
		return min(
			(date_diff(self.payday, usual) for usual in usual_paydays if usual <= self.payday),
			default=EARLY_DAYS_IN_A_MONTH,
		)

	def get_usual_payday(self, worker: Document, end: date) -> date:
		"""The day that usually pays *worker* for the period up to *end*."""
		pattern = self.get_pattern(worker)
		if worker.pay_frequency in DAYS:
			return pattern.get_payday(end)
		return self.weekly.get_payday(pattern, end)

	def get_pattern(self, worker: Document) -> PaydayPattern:
		"""What the last paydays show of *worker* and of the colleagues who are paid with them."""
		if worker.name not in self._patterns:
			paid = self.paid.get(worker.pay_frequency, {})
			own = {
				end: payday
				for (payday, end), names in paid.items()
				if worker.name in names and end >= getdate(worker.start_date)
			}
			together, apart = set(), set()
			for (payday, end), names in paid.items():
				if end in own:
					(together if own[end] == payday else apart).update(names)
			grid = PaydayPattern(worker.pay_frequency, [], list(own))
			pairs = [
				(payday, end)
				for (payday, end), names in paid.items()
				if own.get(end, payday) == payday
				and names - (apart - together)
				and (len(own) < 2 or grid.get_end_from(end) == end)
			]
			ends = [end for _payday, end in pairs]
			pairs = pairs or [
				(slip.payday, slip.period_to) for slip in self.telling_slips if is_same_kind(slip, worker)
			]
			self._patterns[worker.name] = PaydayPattern(worker.pay_frequency, pairs, ends)
		return self._patterns[worker.name]


def is_same_kind(slip: frappe._dict, worker: Document) -> bool:
	"""True when both are paid by the week, or both by the month or its halves. Somebody paid in the middle of a month
	for all of it says nothing about its second half."""
	if (slip.pay_frequency in DAYS) != (worker.pay_frequency in DAYS):
		return False
	is_early = date_diff(slip.period_to, slip.payday) > EARLY_DAYS_IN_A_MONTH
	return not (is_early and slip.pay_frequency == MONTHLY and worker.pay_frequency == TWICE_A_MONTH)


def get_employment(worker: Document) -> tuple[date, date]:
	"""The first and the last day of *worker* here. While they work here, the last one is the end of all days."""
	return getdate(worker.start_date), getdate(worker.end_date) if worker.end_date else date.max


def is_employed(worker: Document, day: date) -> bool:
	started_on, left_on = get_employment(worker)
	return started_on <= day <= left_on


def get_workers(employer: str) -> list[Document]:
	"""Every worker of *employer*, by name."""
	# church-scope: the workers of one employer, whose church the caller has checked
	names = frappe.get_all(
		"Cit Payroll Worker", filters={"employer": employer}, order_by="legal_name, name", pluck="name"
	)
	return [frappe.get_doc("Cit Payroll Worker", name) for name in names]


def get_settled_slips(employer: str) -> list[frappe._dict]:
	"""The slips of the submitted Regular runs of *employer* that settle a period."""
	# church-scope: the slips of one employer, whose church the caller has checked
	return frappe.get_all(
		"Cit Pay Slip",
		filters={"employer": employer, "run_type": REGULAR, "docstatus": 1, "settles_period": 1},
		fields=[
			"name",
			"worker",
			"payday",
			"period_from",
			"period_to",
			"pay_frequency",
			"no_regular_pay",
		],
		order_by="payday, creation",
	)


def get_turns(employer: str, payday: date) -> Turns:
	"""The turns of the workers of *employer* on *payday*."""
	return Turns(get_workers(employer), get_settled_slips(employer), payday)


def get_suggested_payday(employer: str) -> date | None:
	"""The first payday after the last run of *employer* that pays somebody again. A draft counts as if it was
	submitted."""
	runs = frappe.get_list(
		"Cit Pay Run",
		filters={"employer": employer, "run_type": REGULAR, "docstatus": ("<", 2)},
		fields=["payday", "docstatus"],
		order_by="payday desc",
	)
	if not runs:
		return None
	workers, slips = get_workers(employer), get_settled_slips(employer)
	last_submitted = max((run.payday for run in runs if run.docstatus), default=date.min)
	for run in reversed(runs):
		if run.payday > last_submitted:
			slips = [*slips, *get_expected_slips(Turns(workers, slips, run.payday))]
	return Turns(workers, slips, add_days(runs[0].payday, 1)).suggested_payday


def get_expected_slips(turns: Turns) -> list[frappe._dict]:
	"""What the slips of a draft will settle when nobody types anything else."""
	expected = [(worker, turns.get_turn(worker)) for worker in turns.workers]
	return [
		frappe._dict(
			worker=worker.name,
			payday=turns.payday,
			period_from=turn.start,
			period_to=turn.end,
			pay_frequency=worker.pay_frequency,
			no_regular_pay=0,
		)
		for worker, turn in expected
		if turn.is_due
	]
