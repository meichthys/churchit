# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

import io

from pypdf import PdfReader

from churchit.cit_payroll_us.forms import fill_pdf, form_year, get_blank, get_map


class TestForms:
	def test_the_2027_map_names_the_w2_boxes(self):
		m = get_map(2027)["w2"]
		self.assertEqual(
			{m["ssn"], m["box1"], m["box2"], m["employer"]},
			{"f1_01", "f1_09", "f1_10", "f1_03"},
		)

	def test_the_year_of_a_payday_is_its_tax_year(self):
		self.assertEqual(form_year("2027-03-15"), 2027)
		self.assertEqual(form_year("2026-12-31"), 2027)

	def test_filling_writes_values_into_the_right_boxes(self):
		blank, _ = get_blank("w2", 2027)
		filled = fill_pdf(blank, 1, {"f1_01": "123-45-6789", "f1_09": "12,345.00"})
		reader = PdfReader(io.BytesIO(filled))
		values = {
			name.rsplit(".", 1)[-1].split("[")[0]: field.get("/V")
			for name, field in (reader.get_fields() or {}).items()
		}
		self.assertEqual(values.get("f1_01"), "123-45-6789")
		self.assertEqual(values.get("f1_09"), "12,345.00")