# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The duplicate queue: the weekly scan that fills it with Possible Duplicates, and its upkeep."""

import unicodedata
from collections import defaultdict

import frappe

from churchit.church_scope import is_multi_church
from churchit.cit_people.matching import (
	MAX_CANDIDATES,
	POSSIBLE_DUPLICATE,
	Profile,
	get_best_matches,
	get_match_threshold,
	get_pairs,
	get_people,
	record_possible_duplicates,
)


def scan() -> None:
	"""Weekly: pair the living people of each church whom the matcher finds alike.

	People in one family are never paired, and a pair already recorded, whatever its status, is not opened again.
	"""
	churches = frappe.get_all("Cit Church", pluck="name") if is_multi_church() else [None]
	for church in churches:
		scan_church(church)


def scan_church(church: str | None) -> list[str]:
	"""Open a Possible Duplicate for each new pair among the living people of *church*, and return their names."""
	people = get_people(church)
	index = CandidateIndex(people)
	threshold = get_match_threshold()
	families = {person.name: person.family for person in people}
	created = []
	for position, person in enumerate(people):
		matches = [
			match
			for match in get_best_matches(index.profiles[position], index.get_candidates(position), threshold)
			if not (person.family and families.get(match.person) == person.family)
		]
		created += record_possible_duplicates(person.name, matches)
	return created


class CandidateIndex:
	"""*people* found by the lookups of `Profile.get_narrowing_condition`, built once for a whole scan.

	It gives each person the candidates that `find_matches` would read from the database for them.
	"""

	def __init__(self, people: list[frappe._dict]):
		self.people = people
		self.profiles = [Profile.from_record(person) for person in people]
		self.positions = defaultdict(set)
		for position, (person, profile) in enumerate(zip(people, self.profiles, strict=True)):
			for key in get_stored_keys(person, profile):
				self.positions[key].add(position)

	def get_candidates(self, position: int) -> dict[str, Profile]:
		"""``{person: Profile}`` of the others the lookups find for the person at *position*, at most MAX_CANDIDATES."""
		found = set()
		for key in get_wanted_keys(self.profiles[position]):
			found.update(self.positions.get(key, ()))
		found.discard(position)
		return {self.people[other].name: self.profiles[other] for other in sorted(found)[:MAX_CANDIDATES]}


def get_stored_keys(person: frappe._dict, profile: Profile) -> set[tuple]:
	"""The keys that the narrowing condition finds *person* by, from the values stored on them."""
	keys = {
		("last name", collation_key(name)) for name in (person.last_name, person.previous_last_name) if name
	}
	keys.update(get_contact_keys(profile))
	if profile.birth_date:
		keys.update(
			("birthday", profile.birth_date, collation_key(name))
			for name in (person.first_name, person.nickname)
			if name
		)
	return keys


def get_wanted_keys(profile: Profile) -> set[tuple]:
	"""The keys that the narrowing condition of *profile* looks up."""
	keys = {("last name", collation_key(name)) for name in profile.last_names_as_typed}
	keys.update(get_contact_keys(profile))
	keys.update(("birthday", profile.birth_date, collation_key(name)) for name in profile.birthday_names)
	return keys


def get_contact_keys(profile: Profile) -> set[tuple]:
	"""Own emails and phone tails: a person is found by the same values they look up."""
	keys = {("email", collation_key(email)) for email in profile.emails}
	keys.update(("phone", tail) for tail in profile.phone_tails)
	return keys


def collation_key(value: str) -> str:
	"""*value* as the database compares text: without case, accents or trailing spaces."""
	text = unicodedata.normalize("NFKD", value)
	return "".join(char for char in text if not unicodedata.combining(char)).casefold().rstrip(" ")


def drop_pairs(person, method=None) -> None:
	"""On Person on_trash: a deleted person's pairs go with them, so the pairs do not block the delete.

	Nothing is left in Deleted Documents, where a pair would keep both people's names.
	"""
	for pair in get_pairs(person.name):
		frappe.delete_doc(
			POSSIBLE_DUPLICATE, pair.name, ignore_permissions=True, force=True, delete_permanently=True
		)
