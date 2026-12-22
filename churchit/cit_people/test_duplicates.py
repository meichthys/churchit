# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

from contextlib import contextmanager

import frappe
from frappe.tests.classes.context_managers import patch_hooks

from churchit.cit_people import duplicates
from churchit.cit_people.matching import (
	NOT_A_DUPLICATE,
	OPEN,
	find_matches,
	get_best_matches,
	get_match_threshold,
	get_pairs,
	get_people,
)
from churchit.cit_people.test_matching import make_matchable
from churchit.contacts import EMAIL_DOCTYPE, EMAIL_FIELD, PHONE_DOCTYPE, PHONE_FIELD, phone_digits
from churchit.tests.helpers import RollbackEachTest, ensure, make_person


@contextmanager
def dropping_pairs_on_delete():
	"""The Person on_trash hook as hooks.py registers it, whatever else that file holds."""
	doc_events = {
		**frappe.get_hooks("doc_events"),
		"Cit Person": {"on_trash": ["churchit.cit_people.duplicates.drop_pairs"]},
	}
	frappe.local.doc_events_hooks = None
	try:
		with patch_hooks({"doc_events": doc_events}):
			yield
	finally:
		frappe.local.doc_events_hooks = None


class TestDuplicateScan(RollbackEachTest):
	def test_the_scan_pairs_people_who_match_once(self):
		ruth = make_matchable("Ruth", birth_date="1960-01-02")
		other_ruth = make_matchable("Ruth", birth_date="1960-01-02")

		duplicates.scan()

		(pair,) = get_pairs(ruth, other_ruth)
		duplicate = frappe.get_doc("Cit Possible Duplicate", pair.name)
		self.assertEqual(duplicate.status, OPEN)
		self.assertIn("same birth date", duplicate.reasons)

	def test_people_in_one_family_are_not_paired(self):
		family = frappe.get_doc({"doctype": "Cit Family", "family_name": "_Test Scan Family"}).insert()
		naomi = make_matchable("Naomi", birth_date="1961-02-03", family=family.name)
		twin = make_matchable("Naomi", birth_date="1961-02-03", family=family.name)
		elsewhere = make_matchable("Naomi", birth_date="1961-02-03")

		duplicates.scan()

		self.assertEqual(get_pairs(naomi, twin), [])
		self.assertEqual(len(get_pairs(naomi, elsewhere)), 1)

	def test_a_pair_marked_not_a_duplicate_is_not_opened_again(self):
		boaz = make_matchable("Boaz", birth_date="1962-03-04")
		other_boaz = make_matchable("Boaz", birth_date="1962-03-04")
		duplicates.scan()
		(pair,) = get_pairs(boaz, other_boaz)
		frappe.db.set_value("Cit Possible Duplicate", pair.name, "status", NOT_A_DUPLICATE)

		duplicates.scan()

		self.assertEqual([row.name for row in get_pairs(boaz, other_boaz)], [pair.name])
		self.assertEqual(frappe.db.get_value("Cit Possible Duplicate", pair.name, "status"), NOT_A_DUPLICATE)

	def test_deleting_a_person_drops_their_pairs(self):
		jesse = make_matchable("Jesse", birth_date="1963-04-05")
		other_jesse = make_matchable("Jesse", birth_date="1963-04-05")
		duplicates.scan()

		(pair,) = get_pairs(jesse)

		with dropping_pairs_on_delete():
			frappe.delete_doc("Cit Person", other_jesse)

		self.assertEqual(get_pairs(jesse), [])
		# A pair in Deleted Documents would keep both names after the people are deleted or anonymized.
		self.assertFalse(
			frappe.db.exists(
				"Deleted Document", {"deleted_doctype": "Cit Possible Duplicate", "deleted_name": pair.name}
			)
		)


def add_own_contact(person, doctype, value):
	"""Give *person* an email or phone row of their own that another person also holds, as older data can."""
	parentfield, value_field = (
		(EMAIL_FIELD, "email_address") if doctype == EMAIL_DOCTYPE else (PHONE_FIELD, "phone_number")
	)
	row = frappe.get_doc(
		{
			"doctype": doctype,
			"parenttype": "Cit Person",
			"parentfield": parentfield,
			"parent": person,
			"idx": 9,
			value_field: value,
		}
	)
	if doctype == PHONE_DOCTYPE:
		row.digits = phone_digits(value)
	row.set_new_name()
	row.db_insert()


def make_varied_people():
	"""People who differ in case, accents, punctuation, suffixes, maiden names, nicknames and contact sharing."""
	ensure("Cit Life Event Type", {"type": "Death"})
	make_matchable("Robert", "_Testscan", emails=["robert.scan@example.com"], birth_date="1970-01-01")
	add_own_contact(make_matchable("Bob", "_TESTSCAN"), EMAIL_DOCTYPE, "Robert.Scan@Example.COM")
	make_matchable("José", "García-_Testscan", phones=["+1 (217) 555-0142"])
	add_own_contact(make_matchable("Jose", "GARCIA"), PHONE_DOCTYPE, "217.555.0142")
	make_matchable("Mary-Kate", "O'Brien", phones=["+1 (217) 555-0143"])
	add_own_contact(make_matchable("Mary Kate", "OBrien"), PHONE_DOCTYPE, "555-0143")
	make_matchable("Ann", "_Testnewname", previous_last_name="_Testscan")
	make_matchable("John", "_Testscan Jr.", birth_date="1990-03-03")
	make_matchable("John", "_Testscan", birth_date="1991-03-03")
	make_matchable("William", "_Testother", birth_date="1955-05-05")
	make_matchable("Bill", "_Testelse", birth_date="1955-05-05")
	make_matchable("Elizabeth", "_Testfirst", nickname="Liz", birth_date="1980-02-02")
	make_matchable("Liz", "_Testsecond", birth_date="1980-02-02")
	walter = make_person(
		"Walter",
		"_Testscan",
		emails=[{"email_address": "walter.scan@example.com"}],
		life_events=[{"event_type": "Death", "date": "2024-01-01"}],
	)
	add_own_contact(make_matchable("Walt", "_Testwalter"), EMAIL_DOCTYPE, "walter.scan@example.com")
	sarah = make_matchable("Sarah", "_Testshare", emails=["shared.scan@example.com"])
	make_person(
		"Sam",
		"_Testshared",
		emails=[
			{
				"email_address": "shared.scan@example.com",
				"shared_from": sarah,
				"shared_from_type": "Cit Person",
			}
		],
	)
	family = frappe.get_doc({"doctype": "Cit Family", "family_name": "_Test Parity Family"}).insert()
	make_matchable("Naomi", "_Testscan", birth_date="1961-02-03", family=family.name)
	make_matchable("Naomi", "_Testscan", birth_date="1961-02-03", family=family.name)
	return walter.name


class TestScanParity(RollbackEachTest):
	def test_the_scan_finds_the_candidates_and_matches_that_find_matches_reads_from_the_database(self):
		deceased = make_varied_people()
		frappe.db.set_single_value("Cit People Settings", "match_threshold", 40)
		people = get_people(None)
		index = duplicates.CandidateIndex(people)
		threshold = get_match_threshold()

		matched = 0
		for position, person in enumerate(people):
			with self.subTest(person=f"{person.first_name} {person.last_name}"):
				profile = index.profiles[position]
				condition = profile.get_narrowing_condition()
				in_database = (
					{row.name for row in get_people(None, condition, exclude=person.name)}
					if condition
					else set()
				)
				candidates = index.get_candidates(position)
				self.assertEqual(set(candidates), in_database)

				matches = get_best_matches(profile, candidates, threshold)
				self.assertEqual(matches, find_matches(person, exclude=person.name))
				matched += len(matches)

		self.assertNotIn(deceased, [person.name for person in people])
		self.assertGreaterEqual(matched, 10)
