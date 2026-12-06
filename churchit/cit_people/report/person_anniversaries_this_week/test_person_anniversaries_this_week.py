# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

from unittest.mock import patch

from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_years, getdate, today

from churchit.cit_people.number_card.anniversaries_this_week import anniversaries_this_week
from churchit.cit_people.report.person_anniversaries_this_week import person_anniversaries_this_week
from churchit.tests.helpers import ensure, make_person

DEATH = {"event_type": "Death", "date": "2024-01-01"}


def marry(first_name, spouse, anniversary=None, **values):
	"""A person married to *spouse* on *anniversary* (twenty years ago today), who leads their new family."""
	return make_person(
		first_name,
		"_Test Anniversary",
		spouse=spouse.name,
		marital_status="Married",
		anniversary=anniversary or add_years(today(), -20),
		**values,
	)


def spouse(first_name, **values):
	return make_person(first_name, "_Test Anniversary", **values)


def listed():
	return {row.name: row for row in person_anniversaries_this_week.execute({})[1]}


class TestPersonAnniversariesThisWeek(FrappeTestCase):
	def test_a_couple_is_listed_once_on_its_day_with_the_years_married_then(self):
		known = marry("Known", spouse("Spouse"))
		yearless = marry("Yearless", spouse("Other"), anniversary_year_unknown=1)

		rows = listed()

		self.assertEqual(
			(rows[known.name].anniversary, rows[known.name].marriage_years, rows[known.name].spouse),
			(getdate(), 20, known.spouse),
		)
		self.assertNotIn(known.spouse, rows)
		self.assertEqual(
			(rows[yearless.name].anniversary, rows[yearless.name].marriage_years), (getdate(), None)
		)

	def test_it_lists_the_couples_the_card_counts(self):
		ensure("Cit Life Event Type", {"type": "Death"})
		living = marry("Living", spouse("Spouse"))
		widowed = marry("Widowed", spouse("Late Spouse", life_events=[DEATH]))
		departed = marry("Departed", spouse("Widow"), life_events=[DEATH])

		rows = listed()

		self.assertIn(living.name, rows)
		self.assertNotIn(widowed.name, rows)
		self.assertNotIn(departed.name, rows)
		self.assertEqual(len(rows), anniversaries_this_week.get_count())

	def test_a_week_across_the_new_year_lists_both_years_in_order(self):
		december = marry("December", spouse("Spouse"), anniversary="1990-12-30")
		january = marry("January", spouse("Other"), anniversary="2000-01-02")

		with patch("churchit.query.getdate", return_value=getdate("2031-12-31")):
			rows = person_anniversaries_this_week.execute({})[1]

		self.assertEqual(
			[
				(row.name, row.anniversary, row.marriage_years)
				for row in rows
				if row.name in (december.name, january.name)
			],
			[(december.name, getdate("2031-12-30"), 41), (january.name, getdate("2032-01-02"), 32)],
		)
