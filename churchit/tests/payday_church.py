# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""A church in memory that runs one payday after the other, for the tests of whose turn it is.

It uses the real rules on plain records, so a test can go through years of paydays without a database. A worker has
the name that the test gives them, and Wages as their regular pay.
"""

import frappe
from frappe.utils import getdate

from churchit.cit_payroll.lines import PAY
from churchit.cit_payroll.periods import MONTHLY
from churchit.cit_payroll.settling import mark_settled
from churchit.cit_payroll.turns import Turns

SKIP = "skip"
LONG_AGO = "2020-01-01"


def get_days(start: str, end: str) -> tuple:
	return getdate(start), getdate(end)


class PaydayChurch:
	def __init__(self):
		self.workers = []
		self.slips = []

	def add_worker(self, name: str, pay_frequency: str = MONTHLY, start_date: str = LONG_AGO, **values):
		wages = frappe._dict(item="Wages", kind=PAY, amount=1000, owed_to=None, from_date=LONG_AGO)
		worker = frappe._dict(
			name=name, pay_frequency=pay_frequency, start_date=start_date, regular_pay=[wages], **values
		)
		self.workers.append(worker)
		return worker

	def get_turns(self, payday) -> Turns:
		return Turns(self.workers, [slip for slip in self.slips if slip.settles_period], getdate(payday))

	def get_due(self, payday) -> dict[str, tuple]:
		"""{name of each worker who is due on *payday*: (first day, last day)}."""
		turns = self.get_turns(payday)
		due = {worker.name: turns.get_turn(worker) for worker in self.workers}
		return {name: turn.days for name, turn in due.items() if turn.is_due}

	@property
	def suggested_payday(self):
		last = max(slip.payday for slip in self.slips)
		return self.get_turns(frappe.utils.add_days(last, 1)).suggested_payday

	def run(self, payday, **typed) -> dict[str, tuple]:
		"""Submit a run that pays everybody who is due, and return the days of each. *typed* says for a worker what is
		different: SKIP, the name of the only line of pay, or the (first day, last day) that somebody typed. It adds a
		worker who is not due."""
		turns = self.get_turns(payday)
		due = self.get_due(payday)
		slips = [
			self.make_slip(worker, turns, typed.get(worker.name))
			for worker in self.workers
			if worker.name in due or worker.name in typed
		]
		mark_settled(slips, turns)
		self.slips += slips
		return {slip.worker: (slip.period_from, slip.period_to) for slip in slips}

	def run_all(self, *paydays) -> None:
		for payday in paydays:
			self.run(payday)

	def make_slip(self, worker, turns: Turns, typed: str | tuple | None):
		start, end = get_days(*typed) if isinstance(typed, tuple) else turns.get_turn(worker).days
		item = typed if isinstance(typed, str) else worker.regular_pay[0].item
		return frappe._dict(
			name=f"{worker.name} {turns.payday}",
			worker=worker.name,
			payday=turns.payday,
			period_from=start,
			period_to=end,
			pay_frequency=worker.pay_frequency,
			no_regular_pay=int(item == SKIP),
			lines=[] if item == SKIP else [frappe._dict(item=item, kind=PAY)],
			flags=frappe._dict(worker=worker),
		)
