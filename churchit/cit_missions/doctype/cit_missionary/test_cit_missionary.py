# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

from unittest.mock import call, patch

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, add_months, today

from churchit.cit_missions.doctype.cit_missionary.cit_missionary import (
	MAP_EVENT,
	create_missionary_expenses,
	get_map_markers,
	get_public_map_markers,
)
from churchit.cit_website.live import EVENT
from churchit.tests.helpers import ensure_user, make_address

TEST_POINT_GEOJSON = (
	'{"type":"FeatureCollection","features":[{"type":"Feature",'
	'"geometry":{"type":"Point","coordinates":[-77.03, 38.9]},"properties":{}}]}'
)

TEST_FUND = "Test Missions Fund"
TEST_EXPENSE_TYPE = "Test Missionary Support"
TEST_PERSON_NAME = "Test Missionary Person"
TEST_MISSIONARY_TITLE = "Test Missionary"
TEST_FAMILY_NAME = "Test Missionary Family"


def _ensure(doctype, filters, values):
	name = frappe.db.exists(doctype, filters)
	if name:
		return name
	return frappe.get_doc({"doctype": doctype, **values}).insert(ignore_permissions=True).name


class TestMissionary(FrappeTestCase):
	def setUp(self):
		# Tree-doctype (Expense Type) inserts commit, so rollback can't fully isolate
		# these tests, so clear any leftover missionary/expenses up front instead.
		for missionary in frappe.get_all(
			"Cit Missionary", filters={"title": ["like", f"{TEST_MISSIONARY_TITLE}%"]}, pluck="name"
		):
			frappe.db.delete("Cit Expense", {"missionary": missionary})
			frappe.delete_doc("Cit Missionary", missionary, force=True, ignore_permissions=True)

		fund = _ensure("Cit Fund", {"fund": TEST_FUND}, {"fund": TEST_FUND})
		self.expense_type = _ensure(
			"Cit Expense Type", {"type": TEST_EXPENSE_TYPE}, {"type": TEST_EXPENSE_TYPE, "fund": fund}
		)
		self.person = _ensure(
			"Cit Person", {"first_name": TEST_PERSON_NAME}, {"first_name": TEST_PERSON_NAME}
		)

	def tearDown(self):
		# A commit() elsewhere in the same test run ends the whole session's rollback
		# scope, which would otherwise leave this test's Missionary/Expense records
		# committed for real. Delete and commit explicitly rather than rely on it.
		for missionary in frappe.get_all(
			"Cit Missionary", filters={"title": ["like", f"{TEST_MISSIONARY_TITLE}%"]}, pluck="name"
		):
			frappe.db.delete("Cit Expense", {"missionary": missionary})
			frappe.delete_doc("Cit Missionary", missionary, force=True, ignore_permissions=True)
		frappe.db.commit()

	def _make_missionary(self, **overrides):
		data = {
			"doctype": "Cit Missionary",
			"title": TEST_MISSIONARY_TITLE,
			"people": [{"person": self.person}],
			"support_amount": 100,
			"support_frequency": "Monthly",
			"support_start_date": add_days(today(), -70),
			"auto_create_expenses": 1,
			"expense_type": self.expense_type,
		}
		data.update(overrides)
		return frappe.get_doc(data).insert(ignore_permissions=True)

	def test_auto_create_backfills_due_draft_expenses(self):
		missionary = self._make_missionary()
		create_missionary_expenses()

		expenses = frappe.get_all(
			"Cit Expense",
			filters={"missionary": missionary.name},
			fields=["amount", "docstatus", "type"],
		)
		# Start 70 days ago, monthly -> 3 periods due on/before today.
		self.assertEqual(len(expenses), 3)
		for expense in expenses:
			self.assertEqual(expense.amount, 100)
			self.assertEqual(expense.docstatus, 0)  # left as draft for review
			self.assertEqual(expense.type, missionary.expense_type)

	def test_auto_create_is_idempotent(self):
		missionary = self._make_missionary()
		create_missionary_expenses()
		create_missionary_expenses()
		self.assertEqual(frappe.db.count("Cit Expense", {"missionary": missionary.name}), 3)

	def test_auto_create_stops_after_support_end_date(self):
		# End exactly one period after the start, so the periods on/before it are
		# the start and +1 month whatever the length of the months in between.
		start = add_days(today(), -70)
		missionary = self._make_missionary(support_start_date=start, support_end_date=add_months(start, 1))
		create_missionary_expenses()
		self.assertEqual(frappe.db.count("Cit Expense", {"missionary": missionary.name}), 2)

	def test_disabled_missionary_creates_nothing(self):
		missionary = self._make_missionary(auto_create_expenses=0)
		create_missionary_expenses()
		self.assertEqual(frappe.db.count("Cit Expense", {"missionary": missionary.name}), 0)

	def test_requires_positive_amount_when_enabled(self):
		from frappe.exceptions import ValidationError

		with self.assertRaises(ValidationError):
			self._make_missionary(support_amount=0)

	def test_map_markers_only_include_located_missionaries(self):
		located = self._make_missionary(
			auto_create_expenses=0, geolocation=TEST_POINT_GEOJSON, country="United States"
		)
		self._make_missionary(auto_create_expenses=0, title=f"{TEST_MISSIONARY_TITLE} Unlocated")

		markers = [m for m in get_map_markers() if m["name"] == located.name]
		self.assertEqual(len(markers), 1)
		marker = markers[0]
		self.assertEqual(marker["title"], TEST_MISSIONARY_TITLE)
		self.assertEqual(marker["country"], "United States")
		self.assertAlmostEqual(marker["latitude"], 38.9)
		self.assertAlmostEqual(marker["longitude"], -77.03)

	def test_public_map_markers_exclude_unpublished_and_sensitive(self):
		hidden_count_before = get_public_map_markers()["hidden_count"]

		self._make_missionary(
			auto_create_expenses=0,
			title=f"{TEST_MISSIONARY_TITLE} Published",
			geolocation=TEST_POINT_GEOJSON,
			publish=1,
		)
		self._make_missionary(
			auto_create_expenses=0,
			title=f"{TEST_MISSIONARY_TITLE} Sensitive",
			geolocation=TEST_POINT_GEOJSON,
			publish=1,
			sensitive=1,
		)
		self._make_missionary(
			auto_create_expenses=0,
			title=f"{TEST_MISSIONARY_TITLE} Unpublished",
			geolocation=TEST_POINT_GEOJSON,
			publish=0,
		)

		result = get_public_map_markers()
		titles = {m["title"] for m in result["markers"]}
		self.assertIn(f"{TEST_MISSIONARY_TITLE} Published", titles)
		self.assertNotIn(f"{TEST_MISSIONARY_TITLE} Sensitive", titles)
		self.assertNotIn(f"{TEST_MISSIONARY_TITLE} Unpublished", titles)
		self.assertEqual(result["hidden_count"], hidden_count_before + 1)

		published_marker = next(
			m for m in result["markers"] if m["title"] == f"{TEST_MISSIONARY_TITLE} Published"
		)
		self.assertNotIn("name", published_marker)

	def test_public_map_markers_leave_out_inactive_missionaries(self):
		hidden_count_before = get_public_map_markers()["hidden_count"]
		for title, sensitive in (("Gone", 0), ("Gone Sensitive", 1)):
			self._make_missionary(
				auto_create_expenses=0,
				title=f"{TEST_MISSIONARY_TITLE} {title}",
				geolocation=TEST_POINT_GEOJSON,
				publish=1,
				sensitive=sensitive,
				status="Inactive",
			)
		self._make_missionary(
			auto_create_expenses=0,
			title=f"{TEST_MISSIONARY_TITLE} Kept",
			geolocation=TEST_POINT_GEOJSON,
			publish=1,
		)

		result = get_public_map_markers()
		titles = {marker["title"] for marker in result["markers"]}
		self.assertIn(f"{TEST_MISSIONARY_TITLE} Kept", titles)
		self.assertNotIn(f"{TEST_MISSIONARY_TITLE} Gone", titles)
		self.assertEqual(result["hidden_count"], hidden_count_before)

	def test_map_markers_round_the_pin_so_it_never_marks_a_home(self):
		self._make_missionary(
			auto_create_expenses=0,
			geolocation=TEST_POINT_GEOJSON.replace("-77.03, 38.9", "-77.036543, 38.897676"),
			publish=1,
		)

		marker = next(m for m in get_public_map_markers()["markers"] if m["title"] == TEST_MISSIONARY_TITLE)
		self.assertEqual((marker["latitude"], marker["longitude"]), (38.9, -77.04))

	def test_turning_on_auto_create_queues_the_due_expenses(self):
		missionary = self._make_missionary(auto_create_expenses=0)

		with patch("frappe.enqueue") as enqueue:
			missionary.reload()
			missionary.save()
			enqueue.assert_not_called()

			missionary.auto_create_expenses = 1
			missionary.save()
			enqueue.assert_called_once()
			self.assertEqual(enqueue.call_args.kwargs["missionary_name"], missionary.name)

			enqueue.reset_mock()
			missionary.mission_statement = "Plain edit"
			missionary.save()
			enqueue.assert_not_called()

	def _ensure_family(self):
		"""A family of self.person and two more people, so one member is already listed."""
		members = [self.person] + [
			_ensure("Cit Person", {"first_name": name}, {"first_name": name})
			for name in ("Test Missionary Spouse", "Test Missionary Child")
		]
		family = _ensure(
			"Cit Family",
			{"family_name": TEST_FAMILY_NAME},
			{"family_name": TEST_FAMILY_NAME, "members": [{"member": member} for member in members]},
		)
		return family, members

	def test_add_family_lists_members_not_listed_yet(self):
		family, members = self._ensure_family()
		missionary = frappe.get_doc(
			{"doctype": "Cit Missionary", "title": TEST_MISSIONARY_TITLE, "people": [{"person": self.person}]}
		)

		self.assertEqual(missionary.add_family(family), members[1:])
		self.assertEqual([row.person for row in missionary.people], members)
		self.assertEqual(missionary.add_family(family), [])

	def test_add_family_needs_read_on_the_family(self):
		family, _members = self._ensure_family()
		missionary = frappe.get_doc({"doctype": "Cit Missionary", "title": TEST_MISSIONARY_TITLE})
		outsider = ensure_user("test-missionary-outsider@example.com", "Outsider", roles=())

		frappe.set_user(outsider)
		try:
			with self.assertRaises(frappe.PermissionError):
				missionary.add_family(family)
		finally:
			frappe.set_user("Administrator")


class TestMissionaryRules(FrappeTestCase):
	def missionary(self, **values):
		return frappe.get_doc({"doctype": "Cit Missionary", "title": "_Test Rules Missionary", **values})

	def test_a_second_missionary_with_the_name_is_refused(self):
		first = self.missionary().insert(ignore_permissions=True)
		self.addCleanup(first.delete)

		with self.assertRaises(frappe.ValidationError) as caught:
			self.missionary().insert(ignore_permissions=True)

		self.assertIn("There is already a missionary called", str(caught.exception))

	def test_a_map_address_sets_the_country(self):
		address = make_address("_Test Missionary Field", country="Kenya")
		self.addCleanup(address.delete)
		doc = self.missionary(country="United States", location_address=address.name)
		doc.insert(ignore_permissions=True)
		self.addCleanup(doc.delete)

		self.assertEqual(doc.country, "Kenya")

	def test_no_map_address_keeps_the_country(self):
		doc = self.missionary(country="Kenya").insert(ignore_permissions=True)
		self.addCleanup(doc.delete)

		self.assertEqual(doc.country, "Kenya")

	def test_a_support_end_before_its_start_is_refused(self):
		doc = self.missionary(support_start_date="2026-06-01", support_end_date="2026-05-01")
		self.assertRaises(frappe.ValidationError, doc.insert, ignore_permissions=True)


class TestMissionaryMapHints(FrappeTestCase):
	"""A save that can move a pin tells the desk's open Missionary Maps, and the public Missions map."""

	def setUp(self):
		self.publish = self.enterContext(patch("frappe.publish_realtime"))
		self.doc = frappe.get_doc(
			{"doctype": "Cit Missionary", "title": "_Test Map Hint Missionary", "publish": 1}
		).insert(ignore_permissions=True)
		self.addCleanup(frappe.delete_doc, "Cit Missionary", self.doc.name, ignore_missing=True, force=True)
		self.publish.reset_mock()

	def events(self, event):
		return [sent for sent in self.publish.call_args_list if sent.args[:1] == (event,)]

	def test_a_new_location_tells_the_desk_maps_after_the_commit(self):
		self.doc.geolocation = TEST_POINT_GEOJSON
		self.doc.save(ignore_permissions=True)

		self.assertEqual(
			self.events(MAP_EVENT),
			[call(MAP_EVENT, {"doctype": "Cit Missionary"}, room="all", after_commit=True)],
		)

	def test_a_change_off_the_map_tells_the_desk_maps_nothing(self):
		self.doc.notes = "Prays for the team on Tuesdays."
		self.doc.save(ignore_permissions=True)

		self.assertEqual(self.events(MAP_EVENT), [])

	def test_deleting_a_missionary_tells_the_desk_maps(self):
		self.doc.delete(ignore_permissions=True)

		self.assertEqual(len(self.events(MAP_EVENT)), 1)

	def test_a_published_missionary_hints_the_public_missions_page(self):
		self.doc.geolocation = TEST_POINT_GEOJSON
		self.doc.save(ignore_permissions=True)

		self.assertEqual([sent.args[1] for sent in self.events(EVENT)], [{"doctype": "Cit Missionary"}])
