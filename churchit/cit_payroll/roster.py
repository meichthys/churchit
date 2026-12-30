# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The pay slips of a pay run.

A draft stores only the slips that somebody opened, and lists one of those only while the worker is due or somebody
typed on it, added it or skipped it. Every other worker who is due gets a fresh slip each time the run is read. The
days are worked out again too, unless somebody typed them. So a draft always shows the newest regular pay, and a new
worker appears by themselves. Submitting the run stores them all, and from then on nothing is worked out again.
"""

from datetime import date
from functools import cached_property

import frappe
from frappe.model.document import Document
from frappe.utils import add_days, get_first_day, get_last_day, getdate

from churchit.cit_payroll.packs import CALCULATE, RECORD_ONLY, get_pack
from churchit.cit_payroll.periods import (
	OPENING,
	REGULAR,
	clip_to_employment,
	get_first_period,
	is_employed_in_month,
)
from churchit.cit_payroll.turns import Turns, get_settled_slips, get_workers

# How long after they left a worker is still offered for a last payday.
OFFERED_AFTER_LEAVING_DAYS = 60


class Roster:
	"""Who is on the draft pay run *run*, with the pay slip of each."""

	def __init__(self, run: Document):
		self.run = run
		self.payday = getdate(run.payday)
		self.pack = get_pack(run.employer)

	@cached_property
	def workers(self) -> list[Document]:
		return get_workers(self.run.employer)

	@cached_property
	def turns(self) -> Turns:
		return Turns(self.workers, get_settled_slips(self.run.employer), self.payday)

	def get_slips(self) -> list[Document]:
		"""The pay slips that submitting the run now would make final, by worker name."""
		stored = {slip.worker: slip for slip in get_stored_slips(self.run)}
		slips = []
		for worker in self.workers:
			slip = stored.get(worker.name)
			if (slip and slip.is_by_hand) or self.is_expected(worker):
				slips.append(self.fill_slip(slip or self.new_slip(worker), worker))
		return slips

	def get_slip(self, worker: Document) -> Document:
		"""The pay slip of *worker*: the stored one, or a fresh one that is not saved."""
		name = frappe.db.get_value("Cit Pay Slip", {"pay_run": self.run.name, "worker": worker.name})
		slip = frappe.get_doc("Cit Pay Slip", name) if name else self.new_slip(worker)
		return slip if self.run.docstatus else self.fill_slip(slip, worker)

	def is_expected(self, worker: Document) -> bool:
		"""True when *worker* belongs on the run without anybody adding them."""
		if self.run.run_type == REGULAR:
			return self.turns.get_turn(worker).is_due
		return self.run.run_type == OPENING and is_employed_in_month(worker, self.payday)

	def get_workers_to_offer(self, slips: list[Document]) -> list[Document]:
		"""The workers without one of *slips* who can be added: they work here or left a short time ago."""
		listed = {slip.worker for slip in slips}
		oldest = add_days(self.payday, -OFFERED_AFTER_LEAVING_DAYS)
		return [
			worker
			for worker in self.workers
			if worker.name not in listed
			and (self.run.run_type != REGULAR or not worker.end_date or getdate(worker.end_date) >= oldest)
		]

	def new_slip(self, worker: Document) -> Document:
		return frappe.new_doc("Cit Pay Slip", pay_run=self.run.name, worker=worker.name)

	def fill_slip(self, slip: Document, worker: Document) -> Document:
		"""Give the draft *slip* the run's payday, the worker's newest name, the days and the lines that the pack works
		out. The slip keeps the worker's record at hand in its flags."""
		slip.update(
			{
				"worker_name": worker.legal_name,
				"employer": self.run.employer,
				"church": self.run.church,
				"pay_frequency": worker.pay_frequency,
			}
		)
		self.set_days(slip, worker)
		calculation = CALCULATE if self.pack.is_calculated(slip, worker) else RECORD_ONLY
		if slip.calculation and slip.calculation != calculation:
			# A typed slip holds all of the pay, and a calculated one only what comes on top. Neither is right as the other.
			slip.set("lines", [])
		slip.calculation = calculation
		slip.set("lines", self.pack.get_lines(slip, worker))
		for index, line in enumerate(slip.lines, 1):
			line.idx = index  # a line that somebody typed still has the place where it was stored
		slip.set_totals()
		slip.taxable_pay = self.pack.get_taxable_pay(slip, worker)
		slip.flags.worker = worker
		return slip

	def set_days(self, slip: Document, worker: Document) -> None:
		"""Give *slip* the run's payday and the days that it pays for. Days that somebody typed stay."""
		slip.update({"payday": self.run.payday, "run_type": self.run.run_type})
		if not slip.is_period_typed:
			slip.period_from, slip.period_to = self.get_usual_days(worker)

	def get_usual_days(self, worker: Document) -> tuple[date, date]:
		"""The days that *worker* is paid for until somebody types other ones: the whole month for an Opening run, and
		the days of the slip that a Correction run puts right."""
		if self.run.run_type == REGULAR:
			return self.turns.get_turn(worker).days
		if self.run.run_type == OPENING:
			return clip_to_employment(worker, get_first_day(self.payday), get_last_day(self.payday))
		corrected = frappe.db.get_value(
			"Cit Pay Slip",
			{"worker": worker.name, "payday": self.payday, "docstatus": 1, "run_type": REGULAR},
			["period_from", "period_to"],
		)
		first_period = get_first_period(worker.pay_frequency, self.payday)
		return tuple(corrected or clip_to_employment(worker, *first_period))


def get_stored_slips(run: Document) -> list[Document]:
	"""The pay slips of *run* in the database, by worker name."""
	# church-scope: the slips of one run, whose church the caller has checked
	names = frappe.get_all(
		"Cit Pay Slip", filters={"pay_run": run.name}, order_by="worker_name, name", pluck="name"
	)
	return [frappe.get_doc("Cit Pay Slip", name) for name in names]
