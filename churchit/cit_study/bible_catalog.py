# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The Free Use Bible API's list of translations, and adding the ones a church picks from it.

The setup wizard offers the list, and adds a Bible Translation for each one ticked, so a new site
holds only the translations its church chose. The default one downloads its text at once; each
other one downloads the first time someone reads it (see scripture.is_readable).
"""

import frappe
import requests
from frappe import _
from frappe.model.naming import append_number_if_name_exists
from frappe.utils.caching import redis_cache

from churchit.church_scope import root_church
from churchit.scripture import FREE_USE_BIBLE_API, TRANSLATION, get_free_use_api_url

# The fields of each entry that the picker shows and a new Bible Translation takes. An entry with no
# language name has only its ISO 639-3 code, in `language`.
CATALOG_FIELDS = (
	"id",
	"name",
	"shortName",
	"language",
	"languageEnglishName",
	"languageName",
	"numberOfBooks",
)
# The translations at the top of the list, in this order, and the abbreviation that churches know each one by.
LISTED_FIRST = {"eng_kjv": "KJV", "BSB": "BSB"}
# The one that the setup wizard marks as recommended, and ticks at the start when setup is in English.
RECOMMENDED = "eng_kjv"
CATALOG_ERRORS = (requests.RequestException, KeyError, TypeError, ValueError)


@frappe.whitelist(methods=["GET"])
def get_catalog() -> list[dict]:
	"""The translations that the Free Use Bible API offers, the LISTED_FIRST ones on top. Reads only."""
	frappe.has_permission(TRANSLATION, "create", throw=True)
	try:
		return download_catalog()
	except CATALOG_ERRORS:
		frappe.log_error(_("Could not load the Free Use Bible API's list of translations"))
		frappe.throw(
			_(
				"Could not load the list of free Bible translations. Add translations later in Bible Translation."
			)
		)


@redis_cache(ttl=24 * 60 * 60)
def download_catalog() -> list[dict]:
	"""Each entry of the Free Use Bible API's list of translations: the LISTED_FIRST ones, then the others
	by language and then by name."""
	response = requests.get(f"{get_free_use_api_url()}/available_translations.json", timeout=15)
	response.raise_for_status()
	entries = [
		{field: entry.get(field) for field in CATALOG_FIELDS} for entry in response.json()["translations"]
	]
	for entry in entries:
		entry["recommended"] = entry["id"] == RECOMMENDED
		entry["shortName"] = LISTED_FIRST.get(entry["id"], entry["shortName"])
	return sorted(entries, key=get_sort_key)


def get_sort_key(entry: dict) -> tuple:
	"""Sorts the LISTED_FIRST translations first, in their own order, then by language and name."""
	order = list(LISTED_FIRST)
	rank = order.index(entry["id"]) if entry["id"] in LISTED_FIRST else len(order)
	return rank, get_language(entry), entry["name"] or ""


def get_language(entry: dict) -> str:
	"""The English name of *entry*'s language, else its ISO 639-3 code."""
	return entry["languageEnglishName"] or entry["language"] or ""


def setup_wizard_complete(args: dict) -> None:
	"""Add the translations ticked in the setup wizard, and make the chosen one the church's default.

	When the list cannot load, setup finishes without them, and the church adds them later.
	"""
	if not args.get("bible_translations"):
		return
	try:
		catalog = download_catalog()
	except CATALOG_ERRORS:
		frappe.log_error(_("Could not add the Bible translations ticked in the setup wizard"))
		return
	add_translations(catalog, args["bible_translations"], args.get("default_bible_translation"))


def add_translations(catalog: list[dict], source_ids: list[str], default: str | None = None) -> None:
	"""Add a Bible Translation for each Free Use Bible API id, and make *default* the main church's.

	*catalog* is the list from download_catalog. Without a *default* among *source_ids*, the first
	one is the default.
	"""
	entries = {entry["id"]: entry for entry in catalog}
	if unknown := [source_id for source_id in source_ids if source_id not in entries]:
		frappe.throw(_("The Free Use Bible API has no translation {0}.").format(", ".join(unknown)))

	default = default if default in source_ids else source_ids[0]
	names = {
		source_id: add_translation(entries[source_id], download=source_id == default)
		for source_id in source_ids
	}

	church = root_church()
	frappe.has_permission("Cit Church", "write", church, throw=True)
	frappe.db.set_value("Cit Church", church, "default_bible_translation", names[default])


def add_translation(entry: dict, download: bool = False) -> str:
	"""The name of a new Bible Translation for *entry*, or of the one that already reads it.

	It downloads its text now with *download*, else the first time someone reads it.
	"""
	existing = frappe.db.get_value(TRANSLATION, {"source": FREE_USE_BIBLE_API, "source_id": entry["id"]})
	if existing:
		return existing

	abbreviation = append_number_if_name_exists(TRANSLATION, entry["shortName"] or entry["id"], separator=" ")
	doc = frappe.get_doc(
		{
			"doctype": TRANSLATION,
			"abbreviation": abbreviation,
			"translation": entry["name"],
			"language": get_language(entry),
			"source": FREE_USE_BIBLE_API,
			"source_id": entry["id"],
		}
	)
	doc.flags.skip_download = not download
	return doc.insert().name
