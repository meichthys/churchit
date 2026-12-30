# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Fills in the blank Form W-2 of the IRS from a minister's final pay slips and the worker and employer records.

The map of boxes belongs to the year, like the tax rate tables: `maps/<year>.json` names the page of each copy with
the start of its field names, and the number of each box. `blank/w2-<year>.pdf` is the form of that year from irs.gov.
A filled form is returned as bytes and never stored, because it holds a worker's pay.

Churchit never asks for the whole Social Security number, so nobody can read it here or in a backup. The IRS lets the
copies of the employee show only its last four digits. A copy in `copies_without_ssn` goes to a state office, which
may want the whole number, so somebody types it in the PDF. Copy A has no line in the map: the Social Security
Administration refuses it from this PDF. Each page has two forms, for two employees, and only the upper one is used.

Only a minister's form: other staff also need their Social Security and Medicare wages, which Churchit doesn't know.
"""

import json
from datetime import date
from functools import cache
from io import BytesIO
from pathlib import Path

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt, formatdate
from pypdf import PdfReader, PdfWriter

from churchit.cit_payroll.lines import PAY, round_amount
from churchit.cit_payroll.packs import get_pack
from churchit.cit_payroll_us.doctype.cit_us_tax_answers.cit_us_tax_answers import get_answers
from churchit.cit_payroll_us.items import (
	HOUSING,
	INCOME_TAX,
	ITEMS,
	MEDICARE,
	SOCIAL_SECURITY,
	TAX_CORRECTION,
)
from churchit.utils import LONG_DATE_FORMAT

W2 = "w2"
FORMS = Path(__file__).parent
SUFFIXES = {"JR", "SR", "II", "III", "IV", "V"}


@cache
def get_map(year: int) -> dict:
	"""{form: its copies and boxes} of *year*, empty while Churchit has none. Read only: every request shares it."""
	path = FORMS / "maps" / f"{year}.json"
	return json.loads(path.read_text()) if path.exists() else {}


def fill_w2(worker: Document, year: int) -> bytes:
	"""The Form W-2 of *worker* for *year* as a PDF, without Copy A. Never store it."""
	form = get_map(year).get(W2)
	if not form:
		frappe.throw(_("Churchit has no Form W-2 for {0} yet.").format(year))
	values = get_w2_values(worker, year)
	copies = {}
	for page, prefix in form["copies"].items():
		left_out = {"ssn"} if page in form["copies_without_ssn"] else set()
		copies[int(page)] = {
			f"{prefix}{form['boxes'][box]}": value for box, value in values.items() if box not in left_out
		}
	return fill_pdf((FORMS / "blank" / f"{W2}-{year}.pdf").read_bytes(), copies)


def fill_pdf(blank: bytes, copies: dict[int, dict[str, str]]) -> bytes:
	"""*blank* with the values of *copies*, {page: {short field name: text}}. A name that the page lacks is an error."""
	writer = PdfWriter(clone_from=PdfReader(BytesIO(blank)))
	for page_number, values in copies.items():
		page = writer.pages[page_number]
		names = get_field_names(page)
		filled = {names[short]: value for short, value in values.items() if value}
		writer.update_page_form_field_values(page, filled, auto_regenerate=True)
	out = BytesIO()
	writer.write(out)
	return out.getvalue()


def get_field_names(page) -> dict[str, str]:
	"""{short name, such as f1_01: full name} of each field on *page*."""
	names = {}
	for reference in page.get("/Annots", []):
		node, parts = reference.get_object(), []
		while node is not None:
			if title := node.get("/T"):
				parts.append(str(title))
			node = node["/Parent"].get_object() if "/Parent" in node else None
		if parts:
			names[parts[0].split("[")[0]] = ".".join(reversed(parts))
	return names


def get_w2_values(worker: Document, year: int) -> dict[str, str]:
	"""{box: its text} for *worker* and *year*."""
	employer = frappe.get_cached_doc("Cit Payroll Employer", worker.employer)
	figures = get_w2_figures(worker, year)
	first_name, last_name, suffix = split_name(worker.legal_name)
	housing = figures["housing"]
	return {
		"ssn": get_masked_ssn(worker.tax_id_ending),
		"ein": format_ein(employer.us_ein),
		"employer": get_employer_text(employer),
		"first_name": first_name,
		"last_name": last_name,
		"suffix": suffix,
		"address": get_address_text(
			worker.address_line_1, worker.address_line_2, worker.city, worker.state, worker.postal_code
		),
		"box1": format_money(figures["wages"]),
		"box2": format_money(figures["income_tax"]),
		# The form is in English, whatever the language of the user.
		"box14": f"{HOUSING} {format_money(housing)}" if housing else "",
	}


def get_w2_figures(worker: Document, year: int) -> dict[str, float]:
	"""The taxable pay, the federal income tax and the untaxed housing on *worker*'s final pay slips of *year*.

	Form W-2 is for the calendar year of the paydays, whatever tax year the employer has.
	"""
	pack = get_pack(worker.employer)
	# church-scope: the slips of one worker, whom the caller has checked
	slips = frappe.get_all(
		"Cit Pay Slip",
		filters={
			"worker": worker.name,
			"employer": worker.employer,
			"docstatus": 1,
			"payday": ("between", (date(year, 1, 1), date(year, 12, 31))),
		},
		fields=["name", "payday", "taxable_pay"],
		order_by="payday",
	)
	if not slips:
		frappe.throw(_("{0} has no final pay slip in {1}.").format(worker.legal_name, year))
	lines = {slip.name: [] for slip in slips}
	for line in frappe.get_all(
		"Cit Pay Slip Line",
		filters={"parenttype": "Cit Pay Slip", "parent": ("in", list(lines))},
		fields=["parent", "item", "kind", "amount", "taxable_base"],
	):
		lines[line.parent].append(line)
	refuse_other_staff(worker, slips, lines)
	refuse_unknown_pay(slips, lines)

	every_line = [line for slip in slips for line in lines[slip.name]]
	return {
		# A slip from before the employer chose Calculate stored no taxable pay.
		"wages": round_amount(
			sum(flt(slip.taxable_pay) or pack.add_up_taxable(lines[slip.name], False) for slip in slips)
		),
		"income_tax": round_amount(
			sum(flt(line.amount) for line in every_line if line.item in (INCOME_TAX, TAX_CORRECTION))
		),
		"housing": round_amount(
			sum(flt(line.amount) - flt(line.taxable_base) for line in every_line if line.item == HOUSING)
		),
	}


def refuse_other_staff(worker: Document, slips: list, lines: dict[str, list]) -> None:
	"""Refuse a *worker* who is not a minister on each payday, or whose pay had a tax that a minister's never has."""
	answers = [get_answers(worker.name, slip.payday) for slip in slips]
	is_minister = {answer.is_minister for answer in answers if answer} == {True}
	items = {line.item for slip_lines in lines.values() for line in slip_lines if line.amount}
	if not is_minister or items & {SOCIAL_SECURITY, MEDICARE}:
		frappe.throw(
			_(
				"Churchit fills in Form W-2 only for a pastor or other minister, and {0} was not one on every payday of the year. Use the Payroll Register to fill it in yourself."
			).format(worker.legal_name)
		)


def refuse_unknown_pay(slips: list, lines: dict[str, list]) -> None:
	"""Refuse pay with an item that says nothing about the tax, from before the employer chose Calculate."""
	for slip in slips:
		for line in lines[slip.name]:
			if line.kind == PAY and line.item not in ITEMS:
				frappe.throw(
					_(
						"Churchit does not know if {0} on the pay slip of {1} is taxed, so it can't fill in Form W-2. Use the Payroll Register to fill it in yourself."
					).format(line.item, formatdate(slip.payday, LONG_DATE_FORMAT))
				)


def split_name(legal_name: str) -> tuple[str, str, str]:
	"""The first name with the middle ones, the last name and the suffix, such as Jr., of *legal_name*."""
	names = legal_name.replace(",", " ").split()
	suffix = names.pop() if len(names) > 2 and names[-1].rstrip(".").upper() in SUFFIXES else ""
	last_name = names.pop() if len(names) > 1 else ""
	return " ".join(names), last_name, suffix


def get_employer_text(employer: Document) -> str:
	"""The legal name of *employer*, above the address of its church when there is one."""
	address = employer.church and frappe.db.get_value("Cit Church", employer.church, "address")
	fields = ("address_line1", "address_line2", "city", "state", "pincode")
	lines = frappe.db.get_value("Address", address, fields) if address else None
	return "\n".join(filter(None, (employer.legal_name, get_address_text(*lines) if lines else "")))


def get_address_text(line_1: str, line_2: str, city: str, state: str, postal_code: str) -> str:
	"""An address on up to three lines, without the parts that are blank."""
	place = ", ".join(filter(None, (city, " ".join(filter(None, (state, postal_code))))))
	return "\n".join(filter(None, (line_1, line_2, place)))


def get_masked_ssn(ending: str | None) -> str:
	"""A Social Security number that shows only its *ending*, or blank when that is not four digits."""
	return f"***-**-{ending}" if ending and ending.isdecimal() and len(ending) == 4 else ""


def format_ein(number: str | None) -> str:
	"""The employer's nine digits as 12-3456789, or blank when nobody typed them."""
	if not number:
		return ""
	digits = "".join(character for character in number if character.isdecimal())
	if len(digits) != 9:
		frappe.throw(_("The Employer Identification Number (EIN) must have nine digits."))
	return f"{digits[:2]}-{digits[2:]}"


def format_money(amount: float) -> str:
	"""*amount* the way the form wants it: with cents, and no dollar sign or comma."""
	return f"{amount:.2f}"
