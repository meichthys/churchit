# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

import json
from io import BytesIO
from unittest.mock import patch

import frappe
from frappe.utils.print_format import download_multi_pdf
from frappe.www.printview import get_html_and_style
from pypdf import PdfReader, PdfWriter

from churchit.cit_foundations.church_access import set_user_church
from churchit.cit_payroll.access import EDITOR, READER
from churchit.tests.helpers import RollbackEachTest, ensure_user, force_single_church, make_two_churches
from churchit.tests.payroll_helpers import (
	INCOME_TAX,
	PENSION,
	WAGES,
	make_employer,
	make_run,
	make_worker,
	submit_run,
	type_amounts,
)

SLIP = "Cit Pay Slip"


def print_slip(name):
	return frappe.get_print(SLIP, name, "Pay Slip")


def money(amount):
	"""*amount* in the currency of the site, or nothing."""
	return "" if amount is None else frappe.format(amount, {"fieldtype": "Currency"})


class TestPaySlipPrint(RollbackEachTest):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		force_single_church()
		cls.employer = make_employer("_Test Grace & Truth")
		cls.worker = make_worker(
			cls.employer,
			"_Test Printed Worker",
			WAGES,
			address_line_1="12 Tentmaker Street",
			city="Corinth",
			postal_code="20100",
			tax_id_ending="1234",
		)

	def get_slip(self, payday="2026-02-27", *lines, worker=None):
		"""The name of the worker's final pay slip on *payday*."""
		run = make_run(self.employer, payday)
		type_amounts(run, worker or self.worker, *(lines or [WAGES]))
		submit_run(run)
		return frappe.db.get_value(SLIP, {"pay_run": run.name, "worker": (worker or self.worker).name})

	def test_the_slip_shows_every_line_with_the_amounts_of_the_payday_and_the_year(self):
		self.get_slip("2026-01-30", WAGES, INCOME_TAX, ("Christmas Gift", "Pay", 77))
		name = self.get_slip("2026-02-27", WAGES, INCOME_TAX, PENSION, ("Parsonage", "Shown Only", 1200))
		frappe.db.set_value(SLIP, name, "check_number", "1042")

		html = print_slip(name)

		for text in (
			"_Test Grace &amp; Truth",
			"12 Tentmaker Street",
			"Corinth, 20100",
			"Payday: Friday, February 27, 2026",
			"Check Number: 1042",
			"Tax ID Ending: 1234",
			"For Your Information",
			'"The labourer is worthy of his reward." (1 Timothy 5:18, KJV)',
		):
			self.assertIn(text, html)
		for item, amount, year_amount in (
			("Wages", 1000, 2000),
			("Christmas Gift", None, 77),
			("Income Tax", 200, 400),
			("Pension", 50, 50),
			("Parsonage", 1200, 1200),
			("Total", 1000, 2077),
			("Total", 200, 400),
		):
			self.assertIn(self.get_cells(item, amount, year_amount), html)
		self.assertIn(f'<td class="amount now">{money(800)}</td>', html)
		self.assertIn(f'<td class="amount year">{money(1677)}</td>', html)

	def get_cells(self, item, *amounts):
		return f"<td>{item}</td>" + "".join(f'<td class="amount">{money(amount)}</td>' for amount in amounts)

	def test_a_typed_text_cannot_add_markup_to_the_page(self):
		worker = make_worker(self.employer, "_Test <img src=x>", address_line_1="<script>alert(1)</script>")
		name = self.get_slip("2026-02-27", ("Wages <b>", "Pay", 10), worker=worker)
		frappe.db.set_value(SLIP, name, "check_number", "<i>7")

		html = print_slip(name)

		for markup in ("<img src=x>", "<script>alert", "Wages <b>", "<i>7"):
			self.assertNotIn(markup, html)
		self.assertIn("Wages &lt;b&gt;", html)

	def test_a_slip_leaves_out_what_the_worker_does_not_have(self):
		name = self.get_slip(worker=make_worker(self.employer, "_Test Plain Worker"))

		html = print_slip(name)

		for text in ("Check Number", "Tax ID", "Withheld", "Church's Share", "For Your Information", "None"):
			self.assertNotIn(text, html)

	def test_a_draft_and_a_slip_without_pay_say_why_they_show_no_amounts(self):
		run = make_run(self.employer, "2026-02-27")
		type_amounts(run, self.worker, WAGES)
		colleague = make_worker(self.employer, "_Test Unpaid Worker")
		type_amounts(run, colleague, no_regular_pay=1)
		draft, unpaid = (
			frappe.db.get_value(SLIP, {"pay_run": run.name, "worker": worker.name})
			for worker in (self.worker, colleague)
		)

		self.assertIn("its pay run is not submitted", print_slip(draft))
		self.assertNotIn("Wages", print_slip(draft))
		submit_run(run)
		self.assertIn("_Test Unpaid Worker was not paid on this payday", print_slip(unpaid))

	def test_only_the_payroll_roles_print_the_slips_of_a_run(self):
		"""The Pay Run form asks Frappe for one PDF with a slip on each page."""
		names = json.dumps([self.get_slip("2026-01-30"), self.get_slip("2026-02-27")])
		self.addCleanup(setattr, frappe.local, "response", frappe.local.response)
		frappe.local.response = frappe._dict()

		for role in (READER, EDITOR):
			frappe.set_user(ensure_user(f"_test_print_{frappe.scrub(role)}@example.com", role, (role,)))
			with patch("frappe.utils.pdf.get_pdf", side_effect=add_a_page):
				download_multi_pdf(SLIP, names, format="Pay Slip")
			self.assertEqual(len(PdfReader(BytesIO(frappe.local.response.filecontent)).pages), 2)

		for role in ("Church Manager", "Church Finance", "System Manager"):
			frappe.set_user(ensure_user(f"_test_print_{frappe.scrub(role)}@example.com", role, (role,)))
			with self.assertRaises(frappe.PermissionError, msg=role):
				download_multi_pdf(SLIP, names, format="Pay Slip")

	def test_a_branch_prints_only_its_own_workers(self):
		"""The print page sends the whole slip, so a browser can name the worker of another church in it."""
		_root, branch, other = make_two_churches()
		self.addCleanup(frappe.clear_cache)
		slips = {}
		for church in (branch, other):
			employer = make_employer(f"_Test Employer {church}", church)
			run = make_run(employer, "2026-01-30")
			type_amounts(run, make_worker(employer, f"_Test Worker {church}"), WAGES)
			submit_run(run)
			slips[church] = frappe.get_doc(SLIP, {"pay_run": run.name})
		reader = ensure_user("_test_print_branch@example.com", "Branch", (READER,))
		set_user_church(reader, branch)
		own, theirs = slips[branch], slips[other]

		frappe.set_user(reader)
		self.assertIn("Wages", get_html_and_style(own.as_json(), print_format="Pay Slip")["html"])
		own.update({"worker": theirs.worker, "employer": theirs.employer})
		for slip, error in ((own, frappe.PrintFormatError), (theirs, frappe.PermissionError)):
			with self.assertRaises(error):
				get_html_and_style(slip.as_json(), print_format="Pay Slip")


def add_a_page(html, options=None, output: PdfWriter | None = None, **_more):
	"""What Frappe's PDF engine does, for a server without one."""
	output.add_blank_page(width=100, height=100)
	return output
