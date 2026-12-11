# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

import frappe

from churchit.ai import triage
from churchit.church_scope import scoped_doctypes
from churchit.cit_people.ai import get_open_follow_ups
from churchit.tests.helpers import (
	RollbackEachTest,
	force_single_church,
	make_person,
	make_two_churches,
)

NAME = "_Test Same Name"
# Keys that the code makes, so no church can type one that another church uses.
GENERATED_KEYS = {"response_key", "reference", "key", "team_calendar_key"}
REMINDERS = frappe.get_app_path("churchit", "cit_people", "doctype", "cit_people_settings", "reminders")
SHAREABLE = ("Cit Vendor", "Cit Sermon Series", "Cit Belief", "Cit Ministry")


class TestChurchNames(RollbackEachTest):
	"""Two churches may each keep a record of the same name, and one church may not keep two."""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.root, cls.branch_a, cls.branch_b = make_two_churches()
		smart_list = frappe.db.get_value(
			"Report", {"ref_doctype": "Cit Person", "report_type": "Report Builder"}
		)
		# The doctypes whose ID is their name.
		cls.named = {
			"Cit Vendor": {"vendor_name": NAME},
			"Cit Sermon Series": {"series_name": NAME},
			"Cit Follow-up Workflow": {"workflow_name": NAME, "steps": [{"step": "Call"}]},
			"Cit Pathway": {"pathway_name": NAME, "steps": [{"step": "Visit", "smart_list": smart_list}]},
		}
		cls.records = {
			**cls.named,
			"Cit Belief": {"title": NAME, "belief_statement": "We believe.", "is_shared": 0},
			"Cit Ministry": {"ministry_name": NAME},
			"Cit Missionary": {"title": NAME},
		}

	def make(self, doctype, church, **values):
		return frappe.get_doc(
			{"doctype": doctype, "church": church, **self.records[doctype], **values}
		).insert(ignore_permissions=True)

	def assert_refused(self, doctype, church, **values):
		with self.assertRaises(frappe.ValidationError) as caught:
			self.make(doctype, church, **values)
		self.assertIn("There is already", str(caught.exception))

	def test_each_church_keeps_its_own_record_of_a_name(self):
		for doctype in self.records:
			with self.subTest(doctype=doctype):
				self.make(doctype, self.branch_a)
				self.make(doctype, self.branch_b)
				self.assert_refused(doctype, self.branch_a)

	def test_a_shared_name_is_refused_to_every_church(self):
		for doctype in SHAREABLE:
			with self.subTest(doctype=doctype):
				self.make(doctype, "", is_shared=1, shared_by_church=self.branch_b)
				self.assert_refused(doctype, self.branch_a)

	def test_no_church_record_has_a_name_that_is_unique_on_the_whole_site(self):
		"""Such an index refuses one church a name that another uses, and tells it so."""
		unique = {
			f"{doctype}.{field.fieldname}"
			for doctype in scoped_doctypes()
			for field in frappe.get_meta(doctype).fields
			if field.unique and field.fieldname not in GENERATED_KEYS
		}
		self.assertEqual(unique, set())

	def test_the_id_carries_the_church(self):
		for doctype in self.named:
			with self.subTest(doctype=doctype):
				self.assertEqual(self.make(doctype, self.branch_a).name, f"{NAME} - TSA")
				self.assertEqual(self.make(doctype, self.branch_b).name, f"{NAME} - TSB")

		self.assertEqual(self.make("Cit Belief", self.branch_a).name, "-test-same-name - TSA")

	def test_the_id_of_a_shared_record_carries_the_church_that_shares_it(self):
		vendor = self.make("Cit Vendor", "", is_shared=1, shared_by_church=self.branch_b)
		self.assertEqual(vendor.name, f"{NAME} - TSB")
		# A record shared as it is made is shared by the church it is made in.
		series = self.make("Cit Sermon Series", self.branch_b, is_shared=1)
		self.assertEqual((series.name, series.shared_by_church), (f"{NAME} - TSB", self.branch_b))

	def test_a_single_church_id_is_the_name(self):
		force_single_church()
		for doctype in self.named:
			with self.subTest(doctype=doctype):
				self.assertEqual(self.make(doctype, self.root).name, NAME)

	def test_a_name_that_was_given_up_can_be_used_again(self):
		first = self.make("Cit Vendor", self.branch_a)
		first.vendor_name = "_Test New Name"
		first.save(ignore_permissions=True)
		self.assertEqual(first.name, f"{NAME} - TSA")

		self.assertEqual(self.make("Cit Vendor", self.branch_a).name, f"{NAME} - TSA-1")

	def test_a_corrected_accent_or_case_is_no_second_record(self):
		"""The database reads "Jose" and "José" as one name, so the sermon must not meet itself."""
		force_single_church()
		sermon = frappe.get_doc({"doctype": "Cit Sermon", "title": "_Test Draft", "church": self.root})
		sermon.insert(ignore_permissions=True)
		for title in ("_Test Dios de Jose", "_Test Dios de José", "_Test DIOS de José"):
			sermon.title = title
			sermon.save(ignore_permissions=True)
			self.assertEqual(sermon.name, title)
			self.assertTrue(frappe.db.exists("Cit Sermon", {"title": title}))

	def test_a_name_as_long_as_its_field_still_gets_the_church(self):
		for number in ("", "-1"):
			vendor = self.make("Cit Vendor", self.branch_a, vendor_name="_Test " + "x" * 134)
			self.assertTrue(vendor.name.endswith(f"x - TSA{number}"))
			vendor.vendor_name = f"_Test Shorter {number}"
			vendor.save(ignore_permissions=True)

	def test_a_record_with_no_name_is_refused(self):
		for doctype, values in self.named.items():
			with self.subTest(doctype=doctype), self.assertRaises(frappe.MandatoryError):
				self.make(doctype, self.branch_a, **{next(iter(values)): None})

	def test_a_sermon_takes_its_new_title_with_the_church(self):
		names = []
		for church in (self.branch_a, self.branch_b):
			sermon = frappe.get_doc({"doctype": "Cit Sermon", "title": "_Test Draft", "church": church})
			sermon.insert(ignore_permissions=True)
			sermon.title = NAME
			sermon.save(ignore_permissions=True)
			names.append(sermon.name)
		self.assertEqual(names, [f"{NAME} - TSA", f"{NAME} - TSB"])

	def test_people_read_the_name_without_the_church(self):
		workflow = self.make("Cit Follow-up Workflow", self.branch_a).name
		person = make_person("_Test Named", church=self.branch_a).name
		card = {"doctype": "Cit Follow-up Card", "person": person, "workflow": workflow}
		first = frappe.get_doc(card).insert(ignore_permissions=True)
		with self.assertRaises(frappe.DuplicateEntryError) as caught:
			frappe.get_doc(card).insert(ignore_permissions=True)
		self.assertIn(f"on {NAME}: {first.name}", str(caught.exception))

		follow_ups = get_open_follow_ups(person)
		self.assertEqual([row["workflow"] for row in follow_ups], [NAME])
		self.assertIn(NAME, triage.get_choices("Cit Follow-up Workflow", pluck="workflow_name"))

		vendor = self.make("Cit Vendor", self.branch_a).name
		expense = frappe.get_doc({"doctype": "Cit Expense", "vendor": vendor, "amount": 5})
		voucher = frappe.db.get_value("Print Format", "Expense Voucher", "html")
		notice = frappe.get_doc("Notification", "Expense Pending Approval").get_template(md_as_html=True)
		overdue = frappe.read_file(f"{REMINDERS}/follow_up_card_overdue/follow_up_card_overdue.html")
		for doc, template in ((expense, voucher), (expense, notice), (first, overdue)):
			text = frappe.render_template(template, {"doc": doc})
			self.assertIn(NAME, text)
			self.assertNotIn("TSA", text)
