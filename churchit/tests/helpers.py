# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Fixture helpers shared by the app's tests.

Tests run inside one transaction per test class, so records made by one test
are visible to the next. Helpers here either look up an existing record first
(``ensure``) or take names the caller keeps unique (``make_person``). A setUp
that saves the same email or phone every time needs ``RollbackEachTest``, since
an email or phone may be on one Person only.
"""

import csv
import io
import json

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import CallbackManager


class RollbackEachTest(FrappeTestCase):
	"""Undoes each test's writes, so the next setUp starts from the same state.

	A rollback to a savepoint skips Frappe's after_rollback callbacks, which drop
	the cached documents and doctypes a test changed. Each test collects its own
	and runs them after its rollback, so records made in setUpClass stay safe to share.
	"""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		# Frappe runs before_tests only ahead of classes that subclass FrappeTestCase directly.
		open_public_website()

	def setUp(self):
		# Frappe keeps the account it sends from for the request, also one that an earlier test rolled back.
		frappe.local.outgoing_email_account = {}
		frappe.db.savepoint("rollback_each_test")
		self.class_after_rollback = frappe.db.after_rollback
		frappe.db.after_rollback = CallbackManager()

	def tearDown(self):
		frappe.set_user("Administrator")
		frappe.db.rollback(save_point="rollback_each_test")
		test_after_rollback = frappe.db.after_rollback
		frappe.db.after_rollback = self.class_after_rollback
		test_after_rollback.run()


def open_public_website():
	"""Turn the public website on, which a new site starts with off. Writes only when it is off."""
	if frappe.db.get_single_value("Cit Features", "disable_public_website"):
		frappe.db.set_single_value("Cit Features", "disable_public_website", 0)
		frappe.db.commit()


def ensure(doctype, filters, values=None):
	"""Return the name of the record matching *filters*, inserting it if missing."""
	name = frappe.db.exists(doctype, filters)
	if name:
		return name
	doc = frappe.get_doc({"doctype": doctype, **(values or filters)})
	return doc.insert(ignore_permissions=True).name


def ensure_user(email, first_name, roles=("Church User",)):
	"""Return *email* after making sure a User with the given roles exists."""
	if frappe.db.exists("User", email):
		return email
	user = frappe.new_doc("User")
	user.update({"email": email, "first_name": first_name})
	user.flags.no_welcome_mail = True
	for role in roles:
		user.append("roles", {"role": role})
	user.insert(ignore_permissions=True)
	return email


def make_person(first_name, last_name=None, **values):
	return frappe.get_doc(
		{"doctype": "Cit Person", "first_name": first_name, "last_name": last_name, **values}
	).insert(ignore_permissions=True)


def make_restriction(child, restricted_person, **values):
	"""A Pickup Restriction that keeps *restricted_person* from collecting *child*."""
	return frappe.get_doc(
		{
			"doctype": "Cit Pickup Restriction",
			"child": child,
			"restricted_person": restricted_person,
			"description": "_Test Ask the office",
			**values,
		}
	).insert(ignore_permissions=True)


def make_smart_list(
	name, filters=(("Cit Person", "last_name", "=", "_Test Smart List"),), ref_doctype="Cit Person"
):
	"""A saved Report Builder report on *ref_doctype* with *filters*; on Person it is a smart list."""
	return frappe.get_doc(
		{
			"doctype": "Report",
			"report_name": name,
			"ref_doctype": ref_doctype,
			"report_type": "Report Builder",
			"is_standard": "No",
			"json": json.dumps({"filters": filters}),
		}
	).insert(ignore_permissions=True)


def make_primary_contact(person):
	"""Make *person* the primary contact of the family they are in, and return them."""
	family = frappe.get_doc("Cit Family", person.family)
	family.primary_contact = person.name
	family.save(ignore_permissions=True)
	return person


def make_event(event_name, **values):
	event_type = ensure("Cit Event Type", {"type": "_Test Event Type"})
	# A price needs a Sign-Up Fund, and a shared one suits an event of any church.
	fund = {"fund": "_Test Sign-Up Fund", "is_shared": 1}
	values.setdefault("sign_up_fund", ensure("Cit Fund", {"fund": fund["fund"]}, fund))
	return frappe.get_doc(
		{
			"doctype": "Cit Event",
			"event_name": event_name,
			"type": event_type,
			"start_date": "2031-05-01",
			**values,
		}
	).insert(ignore_permissions=True)


def make_translation(case, abbreviation, rows, free=False):
	"""A Bible Translation ready to read, whose text is *rows* of (book, chapter, verse, text).

	The text is a real private CSV file, read by the same code as a church's own import. A free
	one is marked free straight in the database, so no download is queued. The file on disk and
	the cached text are removed when *case* finishes: a test, or a test class from setUpClass.
	"""
	from churchit import scripture

	add_cleanup = case.addClassCleanup if isinstance(case, type) else case.addCleanup
	content = io.StringIO()
	csv.writer(content).writerows([scripture.CSV_COLUMNS, *rows])
	file = frappe.get_doc(
		{
			"doctype": "File",
			"file_name": f"{frappe.scrub(abbreviation)}.csv",
			"content": content.getvalue(),
			"is_private": 1,
		}
	).insert(ignore_permissions=True)
	add_cleanup(frappe.delete_doc, "File", file.name, force=True, ignore_permissions=True)
	add_cleanup(scripture.clear_cache, abbreviation)
	if frappe.db.exists("Cit Bible Translation", abbreviation):
		frappe.delete_doc("Cit Bible Translation", abbreviation, force=True, ignore_permissions=True)
	frappe.get_doc(
		{
			"doctype": "Cit Bible Translation",
			"abbreviation": abbreviation,
			"translation": f"{abbreviation} Test Version",
			"source": "User Import",
			"text_file": file.file_url,
		}
	).insert(ignore_permissions=True)
	if free:
		frappe.db.set_value(
			"Cit Bible Translation",
			abbreviation,
			{"source": scripture.FREE_USE_BIBLE_API, "source_id": "_TEST"},
		)
	return abbreviation


def make_address(title, **values):
	return frappe.get_doc(
		{
			"doctype": "Address",
			"address_title": title,
			"address_type": "Personal",
			"address_line1": "1 Main St",
			"city": "Springfield",
			"country": "United States",
			**values,
		}
	).insert(ignore_permissions=True)


def forget_website_settings():
	"""Drop the Website Settings that frappe.get_website_settings keeps for the request, so it reads them again."""
	if hasattr(frappe.local, "website_settings"):
		del frappe.local.website_settings


def ensure_root_church():
	"""Return the root Church, inserting a test one when the site has none."""
	from churchit.church_scope import root_church

	return root_church() or ensure(
		"Cit Church", {"church_name": "_Test Church"}, {"church_name": "_Test Church", "abbreviation": "TC"}
	)


def use_the_starter_church_name():
	"""Give the root church the name that a new site starts with, until the test transaction rolls back.

	The sample data renames the starter church, so a test of where the name shows sets it first.
	"""
	from churchit.patches.after_install import DEFAULT_CHURCH_NAME

	root = ensure_root_church()
	frappe.db.set_value("Cit Church", root, "church_name", DEFAULT_CHURCH_NAME)
	frappe.clear_document_cache("Cit Church", root)


def forget_cached_features():
	"""Drop the cached Church Features. The rollback at the end of a test class leaves its last value there."""
	frappe.clear_document_cache("Cit Features", "Cit Features")


def set_multi_church(enabled):
	"""Flip the Church Features switch through a real save so its hooks run.

	Saving clears every cache, so a switch already in place is left unsaved.
	"""
	features = frappe.get_single("Cit Features")
	if frappe.utils.cint(features.enable_multi_church) == int(bool(enabled)):
		forget_cached_features()
		return
	features.enable_multi_church = int(bool(enabled))
	features.save()


def set_private_people(private):
	"""Flip Keep People and Families Private through a real save so its setters follow."""
	features = frappe.get_single("Cit Features")
	if frappe.utils.cint(features.private_people) == int(bool(private)):
		return
	features.private_people = int(bool(private))
	features.save()


def force_single_church():
	"""Switch multi-church off for a test whatever the site holds; rolled back with the transaction."""
	features = frappe.get_single("Cit Features")
	if not frappe.utils.cint(features.enable_multi_church):
		forget_cached_features()
		return
	features.enable_multi_church = 0
	features.flags.ignore_validate = True
	features.save()


def make_branch(church_name, abbreviation, parent=None, **values):
	"""Return a branch Church under *parent* (the root by default), marking the parent a group."""
	parent = parent or ensure_root_church()
	if not frappe.db.get_value("Cit Church", parent, "is_group"):
		frappe.db.set_value("Cit Church", parent, "is_group", 1)
	return ensure(
		"Cit Church",
		{"church_name": church_name},
		{"church_name": church_name, "abbreviation": abbreviation, "parent_church": parent, **values},
	)


def make_two_churches():
	"""Turn multi-church on and return (root, branch_a, branch_b) for a scoping test."""
	root = ensure_root_church()
	set_multi_church(True)
	return root, make_branch("_Test Scope A", "TSA"), make_branch("_Test Scope B", "TSB")


def assert_scoped(case, doctype, reader, mine, theirs, **list_args):
	"""Assert *reader* sees the record *mine* and never *theirs*, in lists and one by one.

	The one-line way to prove a new church-scoped doctype really is scoped::

	    root, a, b = make_two_churches()
	    assert_scoped(self, "Cit Prayer Request", user_in_a, request_in_a, request_in_b)
	"""
	frappe.set_user(reader)
	try:
		visible = frappe.get_list(doctype, pluck="name", **list_args)
		case.assertIn(mine, visible, f"{reader} cannot see their own {doctype}")
		case.assertNotIn(theirs, visible, f"{doctype} from another church is listed for {reader}")
		case.assertTrue(frappe.has_permission(doctype, "read", doc=mine))
		case.assertFalse(
			frappe.has_permission(doctype, "read", doc=theirs),
			f"{reader} can open another church's {doctype}",
		)
	finally:
		frappe.set_user("Administrator")


def make_team_position(position_name, people, ministry_name="_Test Team Ministry", **values):
	"""A Ministry Team Position on *ministry_name* that *people* can fill."""
	ministry = ensure("Cit Ministry", {"ministry_name": ministry_name})
	return frappe.get_doc(
		{
			"doctype": "Cit Ministry Team Position",
			"position_name": position_name,
			"ministry": ministry,
			"people": [{"person": person} for person in people],
			**values,
		}
	).insert(ignore_permissions=True)


def make_team_assignment(event, position, person, **values):
	return frappe.get_doc(
		{
			"doctype": "Cit Ministry Team Assignment",
			"event": event,
			"position": position,
			"person": person,
			**values,
		}
	).insert(ignore_permissions=True)


def pop_logs(doctype, filters, field="name"):
	"""*field* of each *doctype* log row that matches *filters*, deleted, since a rollback may keep them.

	Error Log is MyISAM on Frappe 16; Frappe 17 keeps Error, Access and Activity Logs in a log database
	that frappe.db does not reach, and pages a plain get_all at 20 rows. This reads and deletes them
	through the document API instead.
	"""
	rows = frappe.get_all(doctype, filters=filters, fields=list({"name", field}), limit=1000)
	for row in rows:
		frappe.delete_doc(doctype, row.name, ignore_permissions=True)
	return [row[field] for row in rows]
