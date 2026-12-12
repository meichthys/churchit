# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

import frappe
from frappe.utils import add_days, getdate

from churchit.cit_people.group_meetings import get_meets
from churchit.tests.helpers import (
	RollbackEachTest,
	make_address,
	make_event,
)


def make_group(name, **values):
	return frappe.get_doc({"doctype": "Cit Group", "group_name": name, **values}).insert(
		ignore_permissions=True
	)


class TestGetMeets(RollbackEachTest):
	def setUp(self):
		super().setUp()
		self.group = make_group("_Test Meets Group")

	def make_schedule(self, **values):
		rule = {"repeat_frequency": "Weekly", "repeat_day_of_week": "Tuesday", "start_time": "19:00:00"}
		return make_event("_Test Group Schedule", group=self.group.name, auto_repeat=1, **{**rule, **values})

	def test_a_group_with_no_schedule_has_no_meets(self):
		make_event("_Test One Off Meeting", group=self.group.name)

		self.assertEqual(get_meets(self.group.name), "")
		self.assertEqual(get_meets(None), "")

	def test_meets_names_the_day_the_time_and_the_place(self):
		self.make_schedule(address=make_address("_Test Main Hall").name)

		self.assertEqual(get_meets(self.group.name), "Weekly on Tuesday at 7:00 PM, _Test Main Hall")

	def test_meets_describes_other_rules(self):
		schedule = self.make_schedule(
			repeat_frequency="Monthly", repeat_monthly_by="Weekday", repeat_week_of_month="Second"
		)
		self.assertEqual(get_meets(self.group.name), "Monthly on the Second Tuesday at 7:00 PM")

		schedule.update({"repeat_frequency": "Weekly", "repeat_interval": 2, "all_day": 1})
		schedule.save(ignore_permissions=True)
		self.assertEqual(get_meets(self.group.name), "Every 2 weeks on Tuesday")

	def test_an_ended_schedule_is_left_out(self):
		self.make_schedule(start_date=add_days(getdate(), -30), repeat_until=add_days(getdate(), -1))

		self.assertEqual(get_meets(self.group.name), "")

	def test_the_group_form_shows_the_schedule_as_it_is_now(self):
		schedule = self.make_schedule()
		schedule.repeat_day_of_week = "Thursday"
		schedule.save(ignore_permissions=True)

		group = frappe.get_doc("Cit Group", self.group.name)
		group.run_method("onload")

		self.assertEqual(group.meets, "Weekly on Thursday at 7:00 PM")
