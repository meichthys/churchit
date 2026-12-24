# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""A comment, a file, a message and a tag show their record only to someone who may read it."""

import frappe
from frappe import client
from frappe.desk.doctype.tag.tag import add_tag, get_documents_for_tag

from churchit.annotations import SUBJECT_FIELDS
from churchit.tests.helpers import (
	RollbackEachTest,
	ensure,
	ensure_user,
	make_person,
	make_two_churches,
	set_private_people,
)

PERSON, REQUEST, NOTE = "Cit Person", "Cit Care Request", "Cit Person Note"
TAG = "_Test Needs Visit"
ANNOTATIONS = {
	"Comment": {"comment_type": "Comment", "content": "_Test"},
	"Communication": {"communication_medium": "SMS", "subject": "_Test", "content": "_Test"},
	"File": {"file_name": "_test_lease.txt", "content": "_Test", "is_private": 1},
}


class TestAnnotations(RollbackEachTest):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		_root, cls.church_a, cls.church_b = make_two_churches()
		set_private_people(False)
		cls.addClassCleanup(frappe.clear_cache)
		cls.member = ensure_user("_test_tags_member@example.com", "Member")
		cls.own_person = make_person("Member", "_Test Tags", church=cls.church_a, user=cls.member).name
		cls.person = make_person("Thomas", "_Test Tags", church=cls.church_b).name
		category = ensure("Cit Care Request Type", {"type": "_Test Rent"})
		request = frappe.new_doc(REQUEST, person=cls.person, category=category, description="Rent")
		cls.request = request.insert(ignore_permissions=True).name
		for doctype, name in ((PERSON, cls.own_person), (PERSON, cls.person), (REQUEST, cls.request)):
			add_tag(TAG, doctype, name)
		cls.pastor_a = cls.make_pastor("a", cls.church_a)
		cls.pastor_b = cls.make_pastor("b", cls.church_b)

	@classmethod
	def make_pastor(cls, key: str, church: str) -> str:
		# The last two list messages and comments.
		roles = ("Church Staff", "Church Pastoral Care", "Inbox User", "Website Manager")
		user = ensure_user(f"_test_tags_{key}@example.com", key, roles)
		make_person(f"Pastor {key}", "_Test Tags", church=church, user=user)
		return user

	def find_tagged(self, user: str) -> set[str]:
		"""The records that *user* finds with the tag: in the search bar, as in the list of Tag Links and by name."""
		frappe.set_user(user)
		found = {row["name"] for row in get_documents_for_tag(f"#{TAG}")}
		links = client.get_list("Tag Link", filters={"tag": TAG}, fields=["document_name"])
		self.assertEqual({link.document_name for link in links}, found)
		every_link = frappe.get_all("Tag Link", filters={"tag": TAG}, fields=["name", "document_name"])
		opened = {
			link.document_name for link in every_link if frappe.has_permission("Tag Link", "read", link.name)
		}
		self.assertEqual(opened, found)
		return found

	def annotate(self, doctype: str, name: str, kinds=tuple(ANNOTATIONS), **values):
		"""Put one of each of *kinds* on a record. *values* change the file."""
		for kind in kinds:
			type_field, name_field = SUBJECT_FIELDS[kind]
			fields = {**ANNOTATIONS[kind], **(values if kind == "File" else {})}
			frappe.new_doc(kind, **{type_field: doctype, name_field: name}, **fields).insert(
				ignore_permissions=True
			)

	def find_annotations(self, user: str, name: str) -> set[str]:
		"""The kinds that *user* lists on the record *name*."""
		frappe.set_user(user)
		return {
			kind for kind in ANNOTATIONS if client.get_list(kind, filters={SUBJECT_FIELDS[kind][1]: name})
		}

	def test_staff_find_what_is_on_the_records_that_they_may_read(self):
		self.annotate(REQUEST, self.request)
		self.assertEqual(self.find_annotations(self.pastor_b, self.request), set(ANNOTATIONS))
		self.assertEqual(self.find_annotations(self.pastor_a, self.request), set())

	def test_what_is_on_a_message_is_listed_with_the_message(self):
		"""Frappe keeps a second File for each attachment of an email, on the message."""
		self.annotate(REQUEST, self.request)
		message = frappe.db.get_value("Communication", {"reference_name": self.request})
		self.annotate("Communication", message, ("Comment", "File"))
		self.assertEqual(self.find_annotations(self.pastor_b, message), {"Comment", "File"})
		self.assertEqual(self.find_annotations(self.pastor_a, message), set())

	def test_a_private_note_keeps_what_is_on_it(self):
		"""Its author alone reads the note, in a church on its own too."""
		private = ensure("Cit Note Category", {"category_name": "_Test Mine Only", "is_private": 1})
		note = frappe.new_doc(NOTE, person=self.person, category=private, note="_Test", church=self.church_b)
		note.insert(ignore_permissions=True)
		note.db_set("owner", self.pastor_b)
		colleague = self.make_pastor("c", self.church_b)
		self.annotate(NOTE, note.name)
		self.assertEqual(self.find_annotations(self.pastor_b, note.name), set(ANNOTATIONS))
		self.assertEqual(self.find_annotations(colleague, note.name), set())

	def test_settings_and_a_removed_app_keep_what_is_on_them(self):
		"""The doctypes of a removed app are gone, and the rights to its records with them."""
		self.annotate(REQUEST, self.request)
		for subject in ("System Settings", "_Test Removed Doctype"):
			for kind in ANNOTATIONS:
				type_field, name_field = SUBJECT_FIELDS[kind]
				frappe.db.set_value(kind, {name_field: self.request}, type_field, subject)
			with self.subTest(subject=subject):
				self.assertEqual(self.find_annotations(self.pastor_b, self.request), set())
				self.assertEqual(self.find_annotations("Administrator", self.request), set(ANNOTATIONS))

	def test_a_public_file_stays_in_the_list(self):
		"""The website shows it to everybody, so staff can choose it again as a picture."""
		self.annotate(REQUEST, self.request, is_private=0)
		self.assertEqual(self.find_annotations(self.pastor_a, self.request), {"File"})

	def test_a_member_finds_no_tag(self):
		"""A member may read their own Person, and Frappe then lists the tags of every Person."""
		self.assertEqual(self.find_tagged(self.member), set())

	def test_staff_find_the_tags_of_the_records_that_they_may_read(self):
		"""Every church reads the shared directory, but a care request stays with the person's church."""
		people = {self.own_person, self.person}
		self.assertEqual(self.find_tagged(self.pastor_a), people)
		self.assertEqual(self.find_tagged(self.pastor_b), {*people, self.request})

	def test_a_private_directory_keeps_its_tags(self):
		set_private_people(True)
		self.addCleanup(set_private_people, False)
		self.assertEqual(self.find_tagged(self.pastor_a), {self.own_person})

	def test_the_tagged_records_of_a_doctype_are_those_that_the_user_may_read(self):
		method = frappe.override_whitelisted_method("frappe.desk.doctype.tag.tag.get_tagged_docs")
		get_tagged_docs = frappe.get_attr(method)
		people = {self.own_person, self.person}
		for user, expected in (
			(self.member, {self.own_person}),
			(self.pastor_a, people),
			(self.pastor_b, {*people, self.request}),
		):
			frappe.set_user(user)
			names = {row[0] for doctype in (PERSON, REQUEST) for row in get_tagged_docs(doctype, f"%{TAG}%")}
			self.assertEqual(names, expected, user)

	def test_a_second_tag_leaves_the_first_as_it_is(self):
		"""Frappe compares the tags of a record with those that the user lists before it adds one."""
		frappe.set_user(self.pastor_b)
		add_tag("_Test Second Tag", REQUEST, self.request)
		tags = frappe.get_all("Tag Link", filters={"document_name": self.request}, pluck="tag")
		self.assertEqual(sorted(tags), [TAG, "_Test Second Tag"])
