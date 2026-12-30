# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

import threading
from unittest.mock import PropertyMock, patch

import frappe
from frappe.model.naming import getseries
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_to_date, get_datetime, now_datetime

from churchit.cit_ministries.doctype.cit_event_sign_up.cit_event_sign_up import (
	CANCELLED,
	CONFIRMED,
	HOLD_HOURS,
	PENDING,
	UNPAID,
	WAITLISTED,
	CitEventSignUp,
	get_event_item_totals,
	get_item_status,
	release_expired_holds,
)
from churchit.tests.helpers import RollbackEachTest, ensure, make_event, make_person

SIGN_UP = "Cit Event Sign-Up"


def make_sign_up(event, person=None, attendees=(), items=(), **values):
	"""A desk sign-up of *person* for *event*, with extra *attendees* rows and *items* (item, quantity)."""
	sign_up = frappe.get_doc({"doctype": SIGN_UP, "event": event, "person": person, **values})
	for attendee in attendees:
		sign_up.append("attendees", attendee)
	for item, quantity in items:
		sign_up.append("table_iprj", {"item": item, "my_quantity": quantity})
	return sign_up.insert(ignore_permissions=True)


def take_payments_online(test):
	"""Give every payment church a gateway for the rest of *test*, so an amount due waits in a payment hold."""
	online = patch.object(CitEventSignUp, "has_online_payment", new_callable=PropertyMock, return_value=True)
	online.start()
	test.addCleanup(online.stop)


def event_attendance(event):
	return {row.person: row.attendance_type for row in frappe.get_doc("Cit Event", event).attendance}


class TestSignUpSeats(RollbackEachTest):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.people = [make_person("_Test Seat", name).name for name in ("Ann", "Ben", "Cal", "Dee", "Eve")]
		cls.dish = ensure("Cit Sign-Up Item", {"item": "_Test Seat Dish"})

	def make_event(self, **values):
		return make_event("_Test Seats", allow_sign_ups=1, **values)

	def test_the_registrant_attends_while_attending_is_ticked(self):
		event = self.make_event()
		sign_up = make_sign_up(event.name, self.people[0])
		self.assertEqual([row.person for row in sign_up.attendees], [self.people[0]])
		self.assertTrue(sign_up.attendees[0].attendee_name)

		sign_up.attending = 0
		sign_up.save(ignore_permissions=True)
		self.assertEqual(sign_up.attendees, [])

	def test_a_changed_registrant_takes_over_the_registrant_row(self):
		event = self.make_event(capacity=1)
		sign_up = make_sign_up(event.name, self.people[0])

		sign_up.person = self.people[1]
		sign_up.save(ignore_permissions=True)

		self.assertEqual([row.person for row in sign_up.attendees], [self.people[1]])
		self.assertEqual(event_attendance(event.name), {self.people[1]: "Signed-Up"})

		guest = make_sign_up(
			self.make_event().name, registrant_name="_Test Seat Nmae", email="_test_seat@example.com"
		)
		guest.registrant_name = "_Test Seat Name"
		guest.save(ignore_permissions=True)
		self.assertEqual([row.attendee_name for row in guest.attendees], ["_Test Seat Name"])

	def test_an_event_confirms_until_full_then_waits(self):
		event = self.make_event(capacity=2)
		first = make_sign_up(event.name, self.people[0])
		second = make_sign_up(event.name, self.people[1])
		third = make_sign_up(event.name, self.people[2])

		self.assertEqual([first.status, second.status, third.status], [CONFIRMED, CONFIRMED, WAITLISTED])

	def test_a_party_larger_than_the_capacity_is_refused(self):
		event = self.make_event(capacity=1)
		with self.assertRaises(frappe.ValidationError):
			make_sign_up(event.name, self.people[0], attendees=[{"person": self.people[1]}])

	def test_an_attendee_selection_must_be_one_of_the_events(self):
		event = self.make_event(selections=[{"selection": "Adult"}])
		with self.assertRaises(frappe.ValidationError):
			make_sign_up(
				event.name, self.people[0], attendees=[{"person": self.people[0], "selection": "VIP"}]
			)
		with self.assertRaises(frappe.ValidationError):
			make_sign_up(event.name, self.people[0])  # the registrant's row has no selection

		sign_up = make_sign_up(
			event.name, self.people[0], attendees=[{"person": self.people[0], "selection": "Adult"}]
		)
		self.assertEqual([row.selection for row in sign_up.attendees], ["Adult"])

	def test_a_selection_fills_on_its_own(self):
		event = self.make_event(selections=[{"selection": "Child", "capacity": 1}, {"selection": "Adult"}])
		child = {"attendee_name": "_Test Seat Kid", "selection": "Child"}
		make_sign_up(
			event.name,
			attendees=[child],
			attending=0,
			registrant_name="_Test Seat Parent",
			email="parent@example.com",
		)

		self.assertEqual(
			make_sign_up(
				event.name, self.people[0], attendees=[{"person": self.people[0], "selection": "Adult"}]
			).status,
			CONFIRMED,
		)
		self.assertEqual(
			make_sign_up(
				event.name, self.people[1], attendees=[{"person": self.people[1], "selection": "Child"}]
			).status,
			WAITLISTED,
		)

	def test_a_sign_up_over_a_limited_items_quantity_is_refused(self):
		event = self.make_event(table_cxhh=[{"item": self.dish, "quantity_needed": 3, "is_limited": 1}])
		make_sign_up(event.name, self.people[0], items=[(self.dish, 2)])
		with self.assertRaises(frappe.ValidationError):
			make_sign_up(event.name, self.people[1], items=[(self.dish, 2)])
		self.assertEqual(make_sign_up(event.name, self.people[1], items=[(self.dish, 1)]).status, CONFIRMED)

	def test_an_unlimited_item_takes_any_quantity(self):
		event = self.make_event(table_cxhh=[{"item": self.dish, "quantity_needed": 1}])
		make_sign_up(event.name, self.people[0], items=[(self.dish, 1)])
		self.assertEqual(make_sign_up(event.name, self.people[1], items=[(self.dish, 5)]).status, CONFIRMED)

	def test_an_items_only_sign_up_is_confirmed_when_the_event_is_full(self):
		event = self.make_event(capacity=1, table_cxhh=[{"item": self.dish, "quantity_needed": 5}])
		make_sign_up(event.name, self.people[0])
		bringer = make_sign_up(event.name, self.people[1], attending=0, items=[(self.dish, 2)])

		self.assertEqual(bringer.status, CONFIRMED)
		self.assertEqual(bringer.attendees, [])

	def test_only_sign_ups_that_hold_seats_count_their_items(self):
		event = self.make_event(capacity=1, table_cxhh=[{"item": self.dish, "quantity_needed": 5}])
		make_sign_up(event.name, self.people[0], items=[(self.dish, 1)])
		waiting = make_sign_up(event.name, self.people[1], items=[(self.dish, 4)])

		self.assertEqual(waiting.status, WAITLISTED)
		self.assertEqual(get_item_status(event.name, self.dish)["quantity_signed_up"], 1)
		self.assertEqual(get_event_item_totals(event.name)[self.dish]["quantity_signed_up"], 1)

	def test_an_amount_due_holds_the_seats_until_the_hold_expires(self):
		take_payments_online(self)
		event = self.make_event(capacity=1, selections=[{"selection": "Adult", "price": 20}])
		adult = {"selection": "Adult"}
		held = make_sign_up(event.name, self.people[0], attendees=[{**adult, "person": self.people[0]}])

		self.assertEqual(held.status, PENDING)
		expected = add_to_date(now_datetime(), hours=HOLD_HOURS)
		self.assertLess(abs((get_datetime(held.hold_expires_on) - expected).total_seconds()), 60)
		self.assertEqual(
			make_sign_up(event.name, self.people[1], attendees=[{**adult, "person": self.people[1]}]).status,
			WAITLISTED,
		)

		frappe.db.set_value(SIGN_UP, held.name, "hold_expires_on", add_to_date(now_datetime(), hours=-1))
		self.assertEqual(
			make_sign_up(event.name, self.people[2], attendees=[{**adult, "person": self.people[2]}]).status,
			PENDING,
		)

	def test_a_confirmed_sign_up_cannot_grow_past_the_capacity(self):
		event = self.make_event(capacity=2)
		sign_up = make_sign_up(event.name, self.people[0])
		make_sign_up(event.name, self.people[1])

		sign_up.append("attendees", {"person": self.people[2]})
		with self.assertRaises(frappe.ValidationError):
			sign_up.save(ignore_permissions=True)

	def test_each_attendee_person_has_an_attendance_row_while_confirmed(self):
		event = self.make_event(capacity=2)
		guest = {"attendee_name": "_Test Seat Friend"}
		sign_up = make_sign_up(event.name, self.people[0], attendees=[{"person": self.people[1]}])
		waiting = make_sign_up(event.name, self.people[2], attendees=[guest])

		self.assertEqual(event_attendance(event.name), dict.fromkeys(self.people[:2], "Signed-Up"))
		self.assertEqual(waiting.status, WAITLISTED)

		sign_up.remove(next(row for row in sign_up.attendees if row.person == self.people[1]))
		sign_up.save(ignore_permissions=True)
		self.assertEqual(event_attendance(event.name), {self.people[0]: "Signed-Up"})

		sign_up.delete(ignore_permissions=True)
		self.assertNotIn(self.people[0], event_attendance(event.name))

	def test_a_person_is_signed_up_once_for_an_event(self):
		event = self.make_event()
		make_sign_up(event.name, self.people[0], attendees=[{"person": self.people[1]}])

		with self.assertRaises(frappe.ValidationError):
			make_sign_up(event.name, self.people[1])
		with self.assertRaises(frappe.ValidationError):
			make_sign_up(event.name, self.people[2], attendees=[{"person": self.people[1]}])
		with self.assertRaises(frappe.ValidationError):
			make_sign_up(
				event.name,
				self.people[3],
				attendees=[{"person": self.people[4]}, {"person": self.people[4]}],
			)

	def test_a_sign_up_moved_into_a_full_event_waits(self):
		full, other = self.make_event(capacity=1), self.make_event(capacity=1)
		make_sign_up(full.name, self.people[0])
		moving = make_sign_up(other.name, self.people[1])
		waiting = make_sign_up(other.name, self.people[2])

		moving.event = full.name
		moving.save(ignore_permissions=True)

		self.assertEqual(moving.status, WAITLISTED)
		self.assertEqual(frappe.db.get_value(SIGN_UP, waiting.name, "status"), CONFIRMED)
		self.assertEqual(event_attendance(full.name), {self.people[0]: "Signed-Up"})
		self.assertEqual(event_attendance(other.name), {self.people[2]: "Signed-Up"})

	def test_a_cancelled_sign_up_leaves_the_persons_later_sign_up_alone(self):
		event = self.make_event()
		cancelled = make_sign_up(event.name, self.people[0])
		cancelled.cancel_registration()
		make_sign_up(event.name, self.people[0])

		cancelled.notes = "_Test note"
		cancelled.save(ignore_permissions=True)
		self.assertEqual(event_attendance(event.name), {self.people[0]: "Signed-Up"})

		cancelled.delete(ignore_permissions=True)
		self.assertEqual(event_attendance(event.name), {self.people[0]: "Signed-Up"})

	def test_a_sign_up_cancels_after_its_event_adds_selections(self):
		event = self.make_event()
		sign_up = make_sign_up(event.name, self.people[0])
		event.reload()
		event.append("selections", {"selection": "Adult"})
		event.save(ignore_permissions=True)

		sign_up.cancel_registration()
		self.assertEqual(sign_up.status, CANCELLED)

	def test_without_online_payment_an_amount_due_confirms_the_seats_and_no_hold_cancels_them(self):
		event = self.make_event(selections=[{"selection": "Adult", "price": 20}])
		adult = {"selection": "Adult"}
		offline = patch.object(
			CitEventSignUp, "has_online_payment", new_callable=PropertyMock, return_value=False
		)
		with offline:
			sign_up = make_sign_up(
				event.name, self.people[0], attendees=[{**adult, "person": self.people[0]}]
			)

		self.assertEqual(
			(sign_up.status, sign_up.hold_expires_on, sign_up.payment_status, sign_up.amount_to_pay),
			(CONFIRMED, None, UNPAID, 20),
		)
		release_expired_holds()
		self.assertEqual(frappe.db.get_value(SIGN_UP, sign_up.name, "status"), CONFIRMED)
		self.assertEqual(event_attendance(event.name), {self.people[0]: "Signed-Up"})

	def test_a_held_sign_up_that_grows_keeps_its_hold(self):
		take_payments_online(self)
		event = self.make_event(selections=[{"selection": "Adult", "price": 20}])
		adult = {"selection": "Adult"}
		held = make_sign_up(event.name, self.people[0], attendees=[{**adult, "person": self.people[0]}])
		hold = get_datetime(held.hold_expires_on)

		held.append("attendees", {**adult, "person": self.people[1]})
		held.save(ignore_permissions=True)
		self.assertEqual((held.status, get_datetime(held.hold_expires_on)), (PENDING, hold))

	def test_a_paid_sign_up_cannot_grow_into_a_balance(self):
		event = self.make_event(selections=[{"selection": "Adult", "price": 10}])
		adult = {"selection": "Adult"}
		paid = make_sign_up(event.name, self.people[0], attendees=[{**adult, "person": self.people[0]}])
		paid_values = {
			"status": CONFIRMED,
			"hold_expires_on": None,
			"amount_paid": 10,
			"payment_status": "Paid",
		}
		frappe.db.set_value(SIGN_UP, paid.name, paid_values)
		paid.reload()

		paid.append("attendees", {**adult, "person": self.people[1]})
		with self.assertRaises(frappe.ValidationError):
			paid.save(ignore_permissions=True)


class TestSignUpSeatRace(FrappeTestCase):
	"""Two requests, each with its own connection, for the last seat. Commits real data, deleted at the end."""

	def test_two_requests_for_the_last_seat_confirm_one(self):
		event = make_event("_Test Seat Race", allow_sign_ups=1, capacity=1).name
		start_series()
		people = [make_person("_Test Seat Racer", name).name for name in ("Fay", "Gus")]
		frappe.db.commit()
		try:
			statuses = race_for_seats(event, people)
			self.assertCountEqual(statuses, [CONFIRMED, WAITLISTED])
		finally:
			delete_race_data(event, people)

	def test_two_requests_for_the_same_person_sign_up_once(self):
		event = make_event("_Test Seat Race", allow_sign_ups=1).name
		person = make_person("_Test Seat Racer", "Hal").name
		frappe.db.commit()
		try:
			statuses = race_for_seats(event, [person, person])
			self.assertEqual(statuses.count(CONFIRMED), 1)
			self.assertIsInstance(
				next(status for status in statuses if status != CONFIRMED), frappe.ValidationError
			)
		finally:
			delete_race_data(event, [person])


def delete_race_data(event: str, people: list[str]) -> None:
	frappe.db.rollback()
	records = [(SIGN_UP, name) for name in frappe.get_all(SIGN_UP, {"event": event}, pluck="name")]
	for doctype, name in [*records, ("Cit Event", event), *(("Cit Person", person) for person in people)]:
		frappe.delete_doc(doctype, name, force=True, ignore_permissions=True, delete_permanently=True)
	frappe.db.commit()


def start_series() -> None:
	"""Number one sign-up first: on a new site, two first inserts at once deadlock on the missing Series row."""
	getseries("ESU-", 6)


def race_for_seats(event: str, people: list[str]) -> list:
	"""Sign each of *people* up at once, each in a thread with its own connection. Returns each status."""
	site, sites_path = frappe.local.site, frappe.local.sites_path
	# Each request reads before either commits, so a plain count would answer from a snapshot without the other.
	barrier = threading.Barrier(len(people), timeout=30)
	statuses = []

	def sign_up(person):
		frappe.init(site, sites_path=sites_path)
		frappe.connect()
		try:
			frappe.db.get_value("Cit Event", event, "capacity")
			barrier.wait()
			statuses.append(make_sign_up(event, person).status)
			frappe.db.commit()
		except Exception as error:
			statuses.append(error)
		finally:
			frappe.destroy()

	threads = [threading.Thread(target=sign_up, args=(person,)) for person in people]
	for thread in threads:
		thread.start()
	for thread in threads:
		thread.join(timeout=60)
	return statuses
