# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Fill in the blank IRS forms from the Payroll Register and the employer and worker records.

The map of boxes belongs to the year, like the tax rate tables: one JSON file per year in ``maps/`` names each box
and the short AcroForm field that takes it, and the blank form for that year sits in ``blank/``. A filled form is
returned as bytes and never stored, because it holds a worker's wages (the privacy rule the register follows).
"""

import json
import os
from io import BytesIO

import frappe
import pypdf
from frappe import _
from frappe.utils import flt, getdate

from churchit.cit_payroll.packs import get_pack
from churchit.cit_payroll_us.items import HOUSING, INCOME_TAX

FORMS_DIR = os.path.dirname(__file__)
BLANK_DIR = os.path.join(FORMS_DIR, "blank")
MAPS_DIR = os.path.join(FORMS_DIR, "maps")


def get_map(year: int) -> dict:
	"""The box map of *year*: ``{"w2": {...}, "941": {...}}``, empty when no form has been added for it yet."""
	path = os.path.join(MAPS_DIR, f"{year}.json")
	if not os.path.exists(path):
		return {}
	with open(path) as handle:
		return json.load(handle)


def blank_pdf(year: int, form: str) -> bytes:
	"""The blank *form* ("w2" or "941") PDF of *year*, as bytes."""
	names = {"w2": f"w2-{year}.pdf", "941": f"941-{year}.pdf"}
	path = os.path.join(BLANK_DIR, names[form])
	if not os.path.exists(path):
		frappe.throw(_("Churchit has no blank {0} for {1} yet.").format(form, year))
	with open(path, "rb") as handle:
		return handle.read()


def _full_names(page) -> list[str]:
	"""The full AcroForm name of every field annotation on *page*, in order."""
	names = []
	annots = page.get("/Annots")
	if annots is None:
		return names
	for ref in annots.get_object():
		field = ref.get_object()
		parts, node = [], field
		while node is not None:
			title = node.get("/T")
			if title:
				parts.append(str(title))
			parent = node.get("/Parent")
			node = parent.get_object() if parent is not None else None
		if parts:
			names.append(".".join(reversed(parts)))
	return names


def fill_pdf(blank: bytes, page_index: int, fields: dict[str, str]) -> bytes:
	"""Write *fields* (short field name to text) onto *page_index* of *blank* and return the filled PDF bytes.

	A short name that no field on that page wears is skipped, so a map may name a box the form does not have.
	"""
	reader = pypdf.PdfReader(BytesIO(blank))
	writer = pypdf.PdfWriter(clone_from=reader)
	page = writer.pages[page_index]
	available = _full_names(page)
	update = {}
	for short, value in fields.items():
		for name in available:
			if name.rsplit(".", 1)[-1].split("[")[0] == short:
				update[name] = value
				break
	if update:
		writer.update_page_form_field_values(page, update, auto_regenerate=True)
	out = BytesIO()
	writer.write(out)
	return out.getvalue()


def money(amount: float) -> str:
	"""An amount the way the IRS forms want it: dollars and cents, no dollar sign."""
	return f"{flt(amount):,.2f}"


def get_w2_figures(worker, year: int) -> dict[str, float]:
	"""The W-2 numbers of *worker* for tax year *year*, added up from the submitted pay slips."""
	employer = worker.employer
	pack = get_pack(employer)
	start, end = _year_bounds(employer, year)
	Slip = frappe.qb.DocType("Cit Pay Slip")
	Line = frappe.qb.DocType("Cit Pay Slip Line")
	slips = (
		frappe.qb.from_(Slip)
		.select(Slip.name)
		.where(Slip.employer == employer.name)
		.where(Slip.worker == worker.name)
		.where(Slip.docstatus == 1)
		.where(Slip.payday[start:end])
		.run(plist=True)
	)
	wages = fed_tax = housing = 0.0
	for name in slips:
		slip = frappe.get_doc("Cit Pay Slip", name)
		wages += flt(pack.get_taxable_pay(slip))
		for line in slip.lines:
			if line.item == INCOME_TAX:
				fed_tax += flt(line.amount)
			elif line.item == HOUSING:
				housing += flt(line.amount)
	return {"wages": wages, "fed_tax": fed_tax, "housing": housing}


def _year_bounds(employer, year: int) -> tuple:
	"""The first and last payday of tax year *year*, from the employer's tax year start."""
	starts_on = getdate(employer.tax_year_starts_on) if employer.tax_year_starts_on else None
	month = starts_on.month if starts_on else 1
	day = starts_on.day if starts_on else 1
	first = f"{year - (0 if month == 1 else 1)}-{month:02d}-{day:02d}"
	# the year runs from this month/day to the day before next year's
	second = f"{year + 1}-{month:02d}-{day:02d}"
	return first, second


def fill_w2(worker, year: int) -> bytes:
	"""The filled Form W-2 of *worker* for tax year *year*, as PDF bytes. Never store it."""
	box_map = get_map(year).get("w2")
	if not box_map:
		frappe.throw(_("Churchit has no Form W-2 map for {0} yet.").format(year))
	employer = worker.employer
	figures = get_w2_figures(worker, year)
	name = (worker.legal_name or "").split(" ")
	first = name[0] if name else ""
	last = " ".join(name[1:]) if len(name) > 1 else ""
	address = " ".join(
		part for part in (worker.address_line_1, worker.address_line_2, f"{worker.city}, {worker.state} {worker.postal_code}") if part
	)
	values = {
		box_map["ssn"]: worker.us_ssn or "",
		box_map["ein"]: employer.us_ein or "",
		box_map["employer"]: employer.legal_name or "",
		box_map["first_name"]: first,
		box_map["last_name"]: last,
		box_map["address"]: address,
		box_map["box1"]: money(figures["wages"]),
		box_map["box2"]: money(figures["fed_tax"]),
	}
	return fill_pdf(blank_pdf(year, "w2"), box_map.get("page", 1), values)