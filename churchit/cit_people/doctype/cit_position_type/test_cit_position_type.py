# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

from unittest.mock import patch

import frappe
from frappe.utils import add_years, today

from churchit.cit_people.doctype.cit_position_type.cit_position_type import (
	AGED_OUT_NOTIFICATION,
	assign_position_to_person,
	create_position_aged_out_notification,
	end_aged_out_positions,
)
from churchit.tests.helpers import (
	RollbackEachTest,
	ensure,
	ensure_user,
	force_single_church,
	make_person,
	make_two_churches,
)

STAFF = "_test_position_staff@example.com"
SINGLE_ROLE = {"position": "_Test Single Role", "is_single_person_role": 1}


def birth(years_ago):
	"""A Birth life event row *years_ago* years before today, for `life_events=`."""
	return frappe._dict(event_type="Birth", date=add_years(today(), -years_ago), year_unknown=0)


def make_position_type(position, **restrictions):
	"""A Position Type named *position* with the restrictions in *restrictions*."""
	return ensure("Cit Position Type", {"position": position}, {"position": position, **restrictions})


class TestPositionType(RollbackEachTest):
	def test_assigning_a_position_keeps_a_blank_start_date(self):
		position_type = ensure("Cit Position Type", {"position": "_Test Assigned Role"})
		person = make_person("_Test Assigned", "Role")

		assign_position_to_person(position_type, person.name)

		self.assertIsNone(frappe.db.get_value("Cit Position", {"parent": person.name}, "start_date"))

	def test_only_a_user_who_may_change_the_person_assigns_a_position(self):
		position_type = ensure("Cit Position Type", {"position": "_Test Assigned Role"})
		person = make_person("_Test Refused", "Role")
		ensure_user(STAFF, "Position Staff", ("Church Staff",))
		frappe.set_user(STAFF)

		with self.assertRaises(frappe.PermissionError):
			assign_position_to_person(position_type, person.name)
		frappe.set_user("Administrator")
		self.assertFalse(frappe.db.exists("Cit Position", {"parent": person.name}))

	def test_each_church_has_its_own_holder_of_a_single_person_role(self):
		_root, church_a, church_b = make_two_churches()
		position_type = ensure("Cit Position Type", SINGLE_ROLE)
		assign_position_to_person(position_type, make_person("_Test Holder", "Role", church=church_a).name)

		branch_holder = make_person("_Test Branch", "Role", church=church_b).name
		assign_position_to_person(position_type, branch_holder)
		self.assertTrue(
			frappe.db.exists("Cit Position", {"parent": branch_holder, "position": position_type})
		)

		with self.assertRaisesRegex(frappe.ValidationError, "held by _Test Holder Role"):
			assign_position_to_person(
				position_type, make_person("_Test Hopeful", "Role", church=church_a).name
			)

	def test_a_site_with_one_church_has_one_holder_of_a_single_person_role(self):
		force_single_church()
		position_type = ensure("Cit Position Type", SINGLE_ROLE)
		assign_position_to_person(position_type, make_person("_Test Holder", "Role").name)

		with self.assertRaisesRegex(frappe.ValidationError, "held by _Test Holder Role"):
			assign_position_to_person(position_type, make_person("_Test Hopeful", "Role").name)

	def test_the_person_form_refuses_a_second_holder_and_still_saves_an_older_one(self):
		force_single_church()
		position_type = ensure("Cit Position Type", SINGLE_ROLE)
		assign_position_to_person(position_type, make_person("_Test Holder", "Role").name)

		hopeful = make_person("_Test Hopeful", "Role")
		hopeful.append("positions", {"position": position_type})
		with self.assertRaisesRegex(frappe.ValidationError, "held by _Test Holder Role"):
			hopeful.save()

		hopeful.reload()
		hopeful.append("positions", {"position": position_type, "end_date": today()})
		hopeful.save()
		hopeful.positions[0].end_date = None
		with self.assertRaisesRegex(frappe.ValidationError, "held by _Test Holder Role"):
			hopeful.save()

		older = make_person("_Test Older", "Role")
		row = {"parenttype": "Cit Person", "parentfield": "positions", "parent": older.name, "idx": 1}
		frappe.get_doc({"doctype": "Cit Position", "position": position_type, **row}).db_insert()
		older.reload()
		older.nickname = "_Test Old"
		older.save()

	def test_moving_a_holder_to_a_church_that_has_one_is_refused(self):
		_root, church_a, church_b = make_two_churches()
		position_type = ensure("Cit Position Type", SINGLE_ROLE)
		assign_position_to_person(position_type, make_person("_Test Holder", "Role", church=church_a).name)
		mover = make_person("_Test Mover", "Role", church=church_b)
		assign_position_to_person(position_type, mover.name)

		mover.reload()
		mover.church = church_a
		with self.assertRaisesRegex(frappe.ValidationError, "held by _Test Holder Role"):
			mover.save()


class TestPositionRestrictions(RollbackEachTest):
	def test_refuses_a_person_whose_membership_does_not_match(self):
		position_type = make_position_type("_Test Members Only", membership_requirement="Member")
		person = make_person("_Test Visitor", "Role", membership="Visitor")
		person.append("positions", {"position": position_type})
		with self.assertRaisesRegex(frappe.ValidationError, "Membership is Member"):
			person.save()

	def test_refuses_a_person_of_the_wrong_gender(self):
		position_type = make_position_type("_Test Women Only", gender="Female")
		person = make_person("_Test Male", "Role", gender="Male")
		person.append("positions", {"position": position_type})
		with self.assertRaisesRegex(frappe.ValidationError, "Gender is Female"):
			person.save()

	def test_refuses_a_person_of_the_wrong_marital_status(self):
		position_type = make_position_type("_Test Marrieds Only", marital_status="Married")
		person = make_person("_Test Single", "Role", marital_status="Single")
		person.append("positions", {"position": position_type})
		with self.assertRaisesRegex(frappe.ValidationError, "Marital Status is Married"):
			person.save()

	def test_refuses_a_person_younger_than_the_minimum_age(self):
		position_type = make_position_type("_Test Adults Only", minimum_age=18)
		person = make_person("_Test Teen", "Role", life_events=[birth(15)])
		person.append("positions", {"position": position_type})
		with self.assertRaisesRegex(frappe.ValidationError, "at least 18 years old"):
			person.save()

	def test_refuses_a_person_older_than_the_maximum_age(self):
		position_type = make_position_type("_Test Youth Only", maximum_age=25)
		person = make_person("_Test Adult", "Role", life_events=[birth(30)])
		person.append("positions", {"position": position_type})
		with self.assertRaisesRegex(frappe.ValidationError, "no older than 25 years"):
			person.save()

	def test_allows_the_person_who_meets_every_restriction(self):
		position_type = make_position_type(
			"_Test Married Adult Member",
			membership_requirement="Member",
			gender="Female",
			marital_status="Married",
			minimum_age=18,
			maximum_age=65,
		)
		person = make_person(
			"_Test Qualified",
			"Role",
			membership="Member",
			gender="Female",
			marital_status="Married",
			life_events=[birth(35)],
		)
		person.append("positions", {"position": position_type})
		person.save()
		self.assertTrue(frappe.db.exists("Cit Position", {"parent": person.name, "position": position_type}))

	def test_allows_an_unknown_age(self):
		position_type = make_position_type("_Test Any Age", minimum_age=18)
		person = make_person("_Test No Birth", "Role")
		person.append("positions", {"position": position_type})
		person.save()
		self.assertTrue(frappe.db.exists("Cit Position", {"parent": person.name, "position": position_type}))

	def test_a_person_with_a_position_added_before_a_restriction_still_saves(self):
		position_type = make_position_type("_Test Later Restricted")
		person = make_person("_Test Kept", "Role", gender="Male")
		row = {"parenttype": "Cit Person", "parentfield": "positions", "parent": person.name, "idx": 1}
		frappe.get_doc({"doctype": "Cit Position", "position": position_type, **row}).db_insert()
		frappe.db.set_value("Cit Position Type", position_type, "gender", "Female")

		person.reload()
		person.nickname = "_Test Kept Role"
		person.save()

	def test_end_aged_out_positions_ends_open_positions_of_over_age_holders(self):
		position_type = make_position_type("_Test Nursery", maximum_age=25)
		over_age = make_person("_Test Over", "Role", life_events=[birth(30)])
		row = {"parenttype": "Cit Person", "parentfield": "positions", "parent": over_age.name, "idx": 1}
		frappe.get_doc({"doctype": "Cit Position", "position": position_type, **row}).db_insert()
		in_age = make_person("_Test In", "Role", life_events=[birth(20)])
		assign_position_to_person(position_type, in_age.name)

		end_aged_out_positions()

		self.assertEqual(
			frappe.db.get_value("Cit Position", {"parent": over_age.name}, "end_date"),
			frappe.utils.getdate(today()),
		)
		self.assertIsNone(frappe.db.get_value("Cit Position", {"parent": in_age.name}, "end_date"))

	def test_end_aged_out_positions_leaves_closed_positions_alone(self):
		position_type = make_position_type("_Test Closed Nursery", maximum_age=25)
		person = make_person("_Test Closed", "Role", life_events=[birth(30)])
		year_ago = add_years(today(), -1)
		row = {
			"parenttype": "Cit Person",
			"parentfield": "positions",
			"parent": person.name,
			"idx": 1,
			"end_date": year_ago,
		}
		frappe.get_doc({"doctype": "Cit Position", "position": position_type, **row}).db_insert()

		end_aged_out_positions()

		self.assertEqual(
			frappe.db.get_value("Cit Position", {"parent": person.name}, "end_date"),
			frappe.utils.getdate(year_ago),
		)

	def test_end_aged_out_positions_emails_the_church_manager(self):
		ensure_user("_test_aged_out_manager@example.com", "_Test Manager", roles=("Church Manager",))
		create_position_aged_out_notification()
		position_type = make_position_type("_Test Youth Group Leader", maximum_age=25)
		over_age = make_person("_Test Aged Out", "Role", life_events=[birth(30)])
		row = {"parenttype": "Cit Person", "parentfield": "positions", "parent": over_age.name, "idx": 1}
		frappe.get_doc({"doctype": "Cit Position", "position": position_type, **row}).db_insert()
		in_age = make_person("_Test Still In", "Role", life_events=[birth(20)])
		assign_position_to_person(position_type, in_age.name)

		# A Notification sends no email while the site has no outgoing account.
		with (
			patch("churchit.cit_communications.outgoing_email.can_send_email", return_value=True),
			patch("frappe.sendmail") as sendmail,
		):
			end_aged_out_positions()
		aged = [call.kwargs for call in sendmail.call_args_list if "aged out" in call.kwargs["subject"]]
		self.assertEqual(len(aged), 1, "one email per aged-out person, none for in-age rows")
		self.assertIn("_Test Aged Out", aged[0]["subject"])
		self.assertIn("_Test Youth Group Leader", aged[0]["message"])

	def test_the_aged_out_notification_is_not_standard_and_enabled(self):
		create_position_aged_out_notification()
		notification = frappe.get_doc("Notification", AGED_OUT_NOTIFICATION)
		self.assertEqual((notification.is_standard, notification.enabled), (0, 1))
		self.assertEqual((notification.event, notification.method), ("Method", "position_aged_out"))
