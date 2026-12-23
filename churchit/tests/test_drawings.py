# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The small drawings in public/drawings, which the website includes and the member app shows."""

import re
from pathlib import Path

import frappe
from frappe.tests.utils import FrappeTestCase

APP = Path(frappe.get_app_path("churchit"))
DRAWINGS = sorted((APP / "public" / "drawings").glob("*.svg"))
# A color of the page, with the member app's own as the fallback where a page has none.
PAGE_COLOR = re.compile(r"none|currentColor|var\(--(?:accent|surface-base), #[0-9a-f]{3,6}\)")


class TestDrawings(FrappeTestCase):
	def test_a_drawing_has_no_color_of_its_own(self):
		"""One would stay the same in the dark mode and in every palette of a Website Theme."""
		for drawing in DRAWINGS:
			colors = re.findall(r"(?:fill|stroke)=\"([^\"]*)\"", drawing.read_text())
			with self.subTest(drawing.name):
				self.assertEqual([color for color in colors if not PAGE_COLOR.fullmatch(color)], [])

	def test_a_screen_reader_skips_a_drawing(self):
		self.assertEqual([d.name for d in DRAWINGS if 'aria-hidden="true"' not in d.read_text()], [])

	def test_a_drawing_stays_small_with_an_older_stylesheet(self):
		"""A visitor's browser keeps one for a day or longer, and an SVG without a width fills the page."""
		self.assertEqual(
			[d.name for d in DRAWINGS if not re.match(r"<svg[^>]* width=\"\d+\"", d.read_text())], []
		)

	def test_a_page_includes_only_drawings_that_exist(self):
		"""A missing one breaks the page, and an empty page is one that nobody opens before the release."""
		pages = [*APP.rglob("*.html"), APP.parent / "frontend" / "index.html"]
		included = {
			name for page in pages for name in re.findall(r"public/drawings/([\w-]+)\.svg", page.read_text())
		}
		self.assertTrue(included)
		self.assertEqual(included - {drawing.stem for drawing in DRAWINGS}, set())

	def test_the_member_app_knows_each_drawing_by_name(self):
		component = (APP.parent / "frontend/src/components/Drawing.vue").read_text()
		names = re.findall(r'\| "([\w-]+)"', component)
		self.assertEqual(names, [drawing.stem for drawing in DRAWINGS])
