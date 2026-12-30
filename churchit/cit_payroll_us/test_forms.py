# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

from io import BytesIO
from unittest import TestCase

import frappe
from frappe.utils.response import build_response
from freezegun import freeze_time
from pypdf import PdfReader

from churchit.cit_foundations.church_access import set_user_church
from churchit.cit_payroll.access import EDITOR, READER
from churchit.cit_payroll.report.payroll_register.payroll_register import execute
from churchit.cit_payroll_us.forms import (
	FORMS,
	W2,
	fill_pdf,
	format_ein,
	get_address_text,
	get_field_names,
	get_map,
	get_masked_ssn,
	get_w2_figures,
	split_name,
)
from churchit.cit_payroll_us.forms.api import download_w2
from churchit.cit_payroll_us.test_pack import PastorTest
from churchit.tests.helpers import ensure_user, make_two_churches
from churchit.tests.payroll_helpers import make_answers, make_employer, make_worker, pay

JANUARY, FEBRUARY = "2027-01-29", "2027-02-26"
BOXES = {"ssn", "ein", "employer", "first_name", "last_name", "suffix", "address", "box1", "box2", "box14"}


def get_filled(pdf: bytes) -> dict[int, dict[str, str]]:
	"""{page: {short field name: its text}} of the fields on *pdf* that hold a text."""
	pages = {}
	for number, page in enumerate(PdfReader(BytesIO(pdf)).pages):
		fields = [reference.get_object() for reference in page.get("/Annots", [])]
		values = {field["/T"].split("[")[0]: field["/V"] for field in fields if field.get("/V")}
		if values:
			pages[number] = values
	return pages


class TestFormFiles(TestCase):
	def test_each_map_names_boxes_that_are_on_the_blank_form(self):
		for path in (FORMS / "maps").glob("*.json"):
			form = get_map(int(path.stem))[W2]
			pages = PdfReader(FORMS / "blank" / f"{W2}-{path.stem}.pdf").pages
			self.assertEqual(set(form["boxes"]), BOXES)
			self.assertLessEqual(set(form["copies_without_ssn"]), set(form["copies"]))
			self.assertIn(path.stem, pages[1].extract_text())
			for page, prefix in form["copies"].items():
				names = get_field_names(pages[int(page)])
				for box, number in form["boxes"].items():
					self.assertIn(f"{prefix}{number}", names, f"{path.stem}, page {page}, {box}")

	def test_a_box_that_the_form_lacks_is_an_error(self):
		blank = (FORMS / "blank" / "w2-2027.pdf").read_bytes()
		with self.assertRaises(KeyError):
			fill_pdf(blank, {1: {"f9_99": "1"}})

	def test_names_addresses_and_numbers(self):
		self.assertEqual(split_name("John Mark Smith"), ("John Mark", "Smith", ""))
		self.assertEqual(split_name("John Mark Smith, Jr."), ("John Mark", "Smith", "Jr."))
		self.assertEqual(split_name("Aquila"), ("Aquila", "", ""))
		self.assertEqual(get_address_text(None, None, None, None, None), "")
		self.assertEqual(
			get_address_text("1 Main St", "", "Mesa", "AZ", "85201"), "1 Main St\nMesa, AZ 85201"
		)
		self.assertEqual(get_masked_ssn("6789"), "***-**-6789")
		self.assertEqual([get_masked_ssn(ending) for ending in (None, "", "89", "A789")], [""] * 4)
		self.assertEqual(format_ein("12 3456789"), "12-3456789")
		self.assertEqual(format_ein(None), "")
		self.assertRaises(frappe.ValidationError, format_ein, "1234")


@freeze_time("2028-01-10")
class TestFormW2(PastorTest):
	"""The forms of 2027, made in January 2028, when a church has to hand them out."""

	def download(self, worker, year=2027):
		frappe.local.response = frappe._dict(docs=[])
		self.addCleanup(setattr, frappe.local, "response", frappe._dict(docs=[]))
		download_w2(worker.name, year)
		return build_response()

	def test_the_download_fills_in_every_copy_but_copy_a(self):
		self.employer.db_set("us_ein", "123456789")
		pastor = self.make_pastor()
		pastor.update(
			{
				"tax_id_ending": "6789",
				"address_line_1": "1 Main St",
				"city": "Mesa",
				"state": "AZ",
				"postal_code": "85201",
			}
		)
		pastor.save()
		pay(pastor, JANUARY)
		pay(pastor, FEBRUARY)
		pay(pastor, FEBRUARY, ("Federal Tax Correction", "Withheld", -100), run_type="Correction")

		response = self.download(pastor)
		self.assertEqual((response.status_code, response.mimetype), (200, "application/pdf"))
		pages = get_filled(response.data)

		self.assertEqual(list(pages), [2, 3, 5, 7, 9])
		boxes = get_map(2027)[W2]["boxes"]
		for page, values in pages.items():
			prefix = get_map(2027)[W2]["copies"][str(page)]
			found = {box: values.get(f"{prefix}{number}") for box, number in boxes.items()}
			self.assertTrue(found.pop("employer").startswith("_Test US Church"))
			self.assertEqual(
				found,
				{
					# The state's copy, page 2, leaves it for somebody to type.
					"ssn": None if page == 2 else "***-**-6789",
					"ein": "12-3456789",
					"first_name": "_Test",
					"last_name": "Aquila",
					"suffix": None,
					"address": "1 Main St\nMesa, AZ 85201",
					"box1": "8000.00",
					"box2": "1846.66",
					"box14": "Housing Allowance 4000.00",
				},
			)
		self.assertFalse(frappe.db.exists("File", {"attached_to_name": pastor.name}))

	def test_the_figures_are_those_of_the_register(self):
		"""Also when the answers change in the year: each slip counts with the answers of its own payday."""
		pastor = self.make_pastor(approved_on="2027-06-01")
		pay(pastor, JANUARY)
		make_answers(pastor, "2027-02-01", is_rare_case=1)
		pay(pastor, FEBRUARY, ("Ministry Pay", "Pay", 3000), ("Federal Income Tax", "Withheld", 300, "IRS"))
		pay(pastor, "2028-01-07", ("Ministry Pay", "Pay", 9999))

		figures = get_w2_figures(pastor, 2027)

		rows = execute({"worker": pastor.name, "show": "Year", "to_date": "2027-12-31"})[1]
		self.assertEqual(figures["wages"], 9000)
		self.assertEqual(figures["wages"], rows[0]["taxable_pay"])
		self.assertEqual(figures["income_tax"], rows[0]["withheld"])
		self.assertEqual(figures["housing"], 0)

	def test_a_slip_from_before_calculate_counts(self):
		pastor = self.make_pastor()
		self.employer.db_set("calculation", "Record Only")
		pay(pastor, JANUARY, ("Ministry Pay", "Pay", 4000), ("Housing Allowance", "Pay", 2000))
		self.employer.db_set("calculation", "Calculate")
		frappe.clear_document_cache("Cit Payroll Employer", self.employer.name)
		pay(pastor, FEBRUARY)
		figures = get_w2_figures(pastor, 2027)
		self.assertEqual((figures["wages"], figures["housing"]), (8000, 4000))

	def test_a_form_that_would_be_wrong_is_refused(self):
		pastor = self.make_pastor()
		with self.assertRaisesRegex(frappe.ValidationError, "no final pay slip"):
			self.download(pastor)
		pay(pastor, JANUARY)
		with self.assertRaisesRegex(frappe.ValidationError, "no Form W-2 for 2025"):
			self.download(pastor, 2025)

		staff = make_worker(self.employer, "_Test Tabitha")
		make_answers(staff, kind="Other Staff", withhold_federal_tax=0)
		pay(staff, FEBRUARY, ("Ordinary Wages", "Pay", 3000))
		with self.assertRaisesRegex(frappe.ValidationError, "only for a pastor"):
			self.download(staff)

	def test_only_an_editor_of_the_church_gets_the_form(self):
		_root, branch_a, branch_b = make_two_churches()
		reader = ensure_user("_test_w2_reader@example.com", "Reader", (READER,))
		editor = ensure_user("_test_w2_editor@example.com", "Editor", (EDITOR,))
		for user in (reader, editor):
			set_user_church(user, branch_a)
		workers = []
		for church in (branch_a, branch_b):
			employer = make_employer(
				f"_Test W-2 {church}",
				church,
				country="United States",
				calculation="Calculate",
				us_state="Arizona",
			)
			worker = make_worker(employer, f"_Test {church}", ("Ministry Pay", "Pay", 4000))
			make_answers(worker)
			pay(worker, JANUARY)
			workers.append(worker)
		mine, other = workers

		frappe.set_user(reader)
		self.assertRaises(frappe.PermissionError, self.download, mine)
		self.assertNotIn("year_form", execute({"show": "Year"})[1][0])

		frappe.set_user(editor)
		self.assertEqual(self.download(mine).status_code, 200)
		self.assertRaises(frappe.PermissionError, self.download, other)
		form = execute({"show": "Year"})[1][0]["year_form"]
		self.assertEqual(form["year"], 2027)
		self.assertIn("Social Security number", form["by_hand"][0])
		self.assertNotIn("year_form", execute({"show": "Payday"})[1][0])
