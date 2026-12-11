# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

import frappe

from churchit.tests.helpers import RollbackEachTest, force_single_church, make_two_churches

NAME = "_Test Same Name"


class TestChurchNames(RollbackEachTest):
	"""Two churches may each keep a record of the same name, so a multi-church name carries the church."""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.root, cls.branch_a, cls.branch_b = make_two_churches()
		smart_list = frappe.db.get_value(
			"Report", {"ref_doctype": "Cit Person", "report_type": "Report Builder"}
		)
		cls.records = {
			"Cit Vendor": {"vendor_name": NAME},
			"Cit Sermon Series": {"series_name": NAME},
			"Cit Follow-up Workflow": {"workflow_name": NAME, "steps": [{"step": "Call"}]},
			"Cit Pathway": {"pathway_name": NAME, "steps": [{"step": "Visit", "smart_list": smart_list}]},
		}

	def make(self, doctype, church, **values):
		return frappe.get_doc(
			{"doctype": doctype, "church": church, **self.records[doctype], **values}
		).insert(ignore_permissions=True)

	def test_each_church_keeps_its_own_record_of_a_name(self):
		for doctype in self.records:
			with self.subTest(doctype=doctype):
				self.assertEqual(self.make(doctype, self.branch_a).name, f"{NAME} - TSA")
				self.assertEqual(self.make(doctype, self.branch_b).name, f"{NAME} - TSB")

	def test_a_church_is_still_refused_a_second_record_of_a_name(self):
		for doctype in self.records:
			with self.subTest(doctype=doctype):
				self.make(doctype, self.branch_a)
				with self.assertRaises(frappe.ValidationError) as caught:
					self.make(doctype, self.branch_a)
				self.assertIn("There is already", str(caught.exception))

	def test_a_shared_record_carries_the_church_that_shares_it(self):
		for doctype in ("Cit Vendor", "Cit Sermon Series"):
			with self.subTest(doctype=doctype):
				shared = self.make(doctype, "", is_shared=1, shared_by_church=self.branch_b)
				self.assertEqual(shared.name, f"{NAME} - TSB")

	def test_a_single_church_name_has_no_abbreviation(self):
		force_single_church()
		for doctype in self.records:
			with self.subTest(doctype=doctype):
				self.assertEqual(self.make(doctype, self.root).name, NAME)

	def test_a_sermon_takes_its_new_title_with_the_church(self):
		names = []
		for church in (self.branch_a, self.branch_b):
			sermon = frappe.get_doc({"doctype": "Cit Sermon", "title": "_Test Draft", "church": church})
			sermon.insert(ignore_permissions=True)
			sermon.title = NAME
			sermon.save(ignore_permissions=True)
			names.append(sermon.name)
		self.assertEqual(names, [f"{NAME} - TSA", f"{NAME} - TSB"])
