# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Gets the tax tables of a country: from the files that come with Churchit, from newer ones online, or from a church
that enters the rates itself.

A pack that works out tax has a `TaxRates`, which knows the files and the numbers of its country. A file holds the
`title`, `from_date`, `to_date`, `revision`, `source`, `rates` and worked `examples` of one year. Reading the same
file again changes nothing, and nothing replaces a table: `cit_tax_table.get_table` takes the highest revision for a
payday, then the newest record. So a church's own table counts until Churchit publishes a higher revision.
"""

import json
from datetime import date
from pathlib import Path

import frappe
import requests
from frappe import _
from frappe.desk.doctype.notification_log.notification_log import enqueue_create_notification
from frappe.utils import cint, flt, getdate, today
from frappe.utils.user import get_users_with_role

from churchit.cit_foundations.church_access import has_every_church
from churchit.cit_payroll.access import EDITOR
from churchit.cit_payroll.packs import CALCULATE, get_pack_class, get_pack_classes

TAX_TABLE = "Cit Tax Table"
SETTINGS = "Cit Payroll Settings"
SECONDS_TO_WAIT = 15


class TaxRates:
	"""The rate files of one country, and the numbers in them. A pack's own class extends this."""

	# Where the files `<year>.json` are: in the app, and the same ones online.
	folder: Path
	address: str
	# Where the country publishes its rates, for a church that types them.
	official_address: str

	def get_dates(self, year: int) -> tuple[str, str]:
		"""The first and the last day of the tax year that starts in *year*."""
		return f"{year}-01-01", f"{year}-12-31"

	def check(self, content: dict) -> None:
		"""Raise a ValueError when the file *content* cannot be right, or gives another tax than its examples."""
		raise NotImplementedError

	def get_numbers(self, rates: dict) -> list[dict]:
		"""The numbers that somebody can read and type, in the order of the official tables: `key`, `group`, `label`
		and `value`."""
		raise NotImplementedError

	def make_rates(self, numbers: dict[str, float]) -> dict:
		"""The rates from what somebody typed, {key: value}. Refuse numbers that cannot be right."""
		raise NotImplementedError

	def read_official_page(self, year: int) -> dict | None:
		"""The rates of *year* from the country's own web page, or None when it does not have them."""
		return None


def get_tax_rates() -> dict[str, TaxRates]:
	"""{country: its `TaxRates`} for each country whose pack works out tax."""
	classes = {code: pack.tax_rates for code, pack in get_pack_classes().items() if pack.tax_rates}
	countries = frappe.get_all("Country", filters={"code": ("in", list(classes))}, fields=["name", "code"])
	return {country.name: classes[country.code]() for country in countries}


def load_shipped_tables() -> None:
	"""Add the tables that came with this version of Churchit. After an install and after each migrate."""
	for country, tax_rates in get_tax_rates().items():
		for path in sorted(tax_rates.folder.glob("*.json")):
			add_shipped_table(country, tax_rates, json.loads(path.read_text(encoding="utf-8")))


def is_get_new_rates_on() -> bool:
	return bool(frappe.get_cached_doc(SETTINGS).get_new_rates)


def get_new_rates_daily() -> None:
	"""The daily job: look online for new rates, on a site with an employer that needs them."""
	if is_get_new_rates_on():
		get_new_rates()


def get_new_rates() -> list[str]:
	"""Read the files of this year and the next online, and return the titles of the new tables."""
	added = []
	for country, tax_rates in get_tax_rates().items():
		if not is_used(country):
			continue
		for year in (getdate().year, getdate().year + 1):
			try:
				content = read_online(tax_rates, year)
				if content and add_shipped_table(country, tax_rates, content):
					added.append(content["title"])
			except (
				requests.RequestException,
				ValueError,
				KeyError,
				TypeError,
				ArithmeticError,
				frappe.ValidationError,
			) as error:
				frappe.log_error(f"Payroll: no new tax rates for {country} {year}", str(error))
	return added


def is_used(country: str) -> bool:
	# church-scope: tax tables are the same for every church
	return bool(frappe.db.exists("Cit Payroll Employer", {"country": country, "calculation": CALCULATE}))


def read_online(tax_rates: TaxRates, year: int) -> dict | None:
	"""The file of *year*, or None while there is none."""
	response = requests.get(f"{tax_rates.address}/{year}.json", timeout=SECONDS_TO_WAIT)
	if response.status_code == requests.codes.not_found:
		return None
	response.raise_for_status()
	content = response.json()
	if (content["from_date"], content["to_date"]) != tax_rates.get_dates(year):
		raise ValueError(f"the file of {year} is about other days")
	return content


def add_shipped_table(country: str, tax_rates: TaxRates, content: dict) -> str | None:
	"""Make a tax table from the file *content*, unless this or a higher revision is there already."""
	if get_shipped_revision(country, content["from_date"]) >= content["revision"]:
		return None
	tax_rates.check(content)
	table = make_table(country, content, is_shipped=1)
	if is_used(country):
		tell_editors(table)
	return table.name


def get_shipped_revision(country: str, from_date: str | date) -> int:
	"""The highest revision that came with Churchit for the year from *from_date*, or 0."""
	# church-scope: tax tables are the same for every church
	revisions = frappe.get_all(
		TAX_TABLE,
		filters={"country": country, "from_date": from_date, "is_shipped": 1},
		pluck="revision",
	)
	return max(revisions, default=0)


def make_table(country: str, content: dict, is_shipped: int):
	fields = ("title", "from_date", "to_date", "revision", "source")
	return frappe.get_doc(
		{
			"doctype": TAX_TABLE,
			"country": country,
			"is_shipped": is_shipped,
			"rates": json.dumps(content["rates"]),
			**{field: content[field] for field in fields},
		}
	).insert(ignore_permissions=True)


def tell_editors(table) -> None:
	"""A notice to each person who runs payroll: from the next pay run on, the new rates count."""
	if users := get_users_with_role(EDITOR):
		subject = _("New tax rates: {0}. Payroll uses them from the next pay run on.").format(table.title)
		enqueue_create_notification(
			users,
			{
				"type": "Alert",
				"subject": subject,
				"document_type": TAX_TABLE,
				"document_name": table.name,
			},
		)


def get_table_before(table) -> str | None:
	"""The table that *table* took over from: the one before it for the same year, else the newest of an earlier year."""
	# church-scope: tax tables are the same for every church
	tables = frappe.get_all(
		TAX_TABLE,
		filters={"country": table.country, "from_date": ("<=", table.from_date), "name": ("!=", table.name)},
		fields=["name", "from_date", "creation"],
		order_by="from_date desc, revision desc, creation desc",
	)
	return next(
		(
			row.name
			for row in tables
			if row.from_date < getdate(table.from_date) or row.creation < table.creation
		),
		None,
	)


def get_numbers_beside(tax_rates: TaxRates, rates: dict | None, before: dict | None) -> list[dict]:
	"""The numbers of *rates* with the ones of the rates *before* them as `value_before`. None gives no values."""
	values_before = {row["key"]: row["value"] for row in tax_rates.get_numbers(before)} if before else {}
	rows = tax_rates.get_numbers(rates or before)
	return [
		{**row, "value": row["value"] if rates else None, "value_before": values_before.get(row["key"])}
		for row in rows
	]


def refuse_unless_in_charge() -> None:
	"""Refuse everyone but a person who runs payroll and works across every church, because every church uses the
	tables."""
	frappe.only_for(EDITOR, message=True)
	if not has_every_church(frappe.session.user):
		frappe.throw(
			_(
				"Every church on this site uses the same tax rates. Ask someone who runs payroll for all of them."
			),
			frappe.PermissionError,
		)


@frappe.whitelist(methods=["POST"])
def check_for_new_rates() -> list[str]:
	"""Look online for new rates now, and return the titles of the new tables. Changes data."""
	refuse_unless_in_charge()
	return get_new_rates()


@frappe.whitelist(methods=["GET"])
def get_table_to_fill(country: str, year: int) -> dict:
	"""The numbers of the Make a Tax Table window for *year*. Reads only.

	Each is filled in from the official page if it has that year, beside the one that counts now."""
	refuse_unless_in_charge()
	tax_rates = get_tax_rates_of(country)
	# church-scope: tax tables are the same for every church
	before = frappe.db.get_value(
		TAX_TABLE,
		{"country": country, "from_date": ("<=", tax_rates.get_dates(cint(year))[1])},
		["title", "rates"],
		order_by="from_date desc, revision desc, creation desc",
		as_dict=True,
	)
	official = tax_rates.read_official_page(cint(year))
	return {
		"numbers": get_numbers_beside(tax_rates, official, before and json.loads(before.rates)),
		"title_before": before and before.title,
		"is_filled": bool(official),
		"official_address": tax_rates.official_address,
	}


@frappe.whitelist(methods=["POST"])
def make_tax_table(country: str, year: int, numbers: str | dict) -> str:
	"""Save the rates that somebody checked for *year*, and return the table's name. Changes data."""
	refuse_unless_in_charge()
	year = cint(year)
	if abs(year - getdate(today()).year) > 1:
		frappe.throw(_("You can enter the rates of last year, this year or next year."))

	tax_rates = get_tax_rates_of(country)
	typed = {key: flt(value) for key, value in frappe.parse_json(numbers).items()}
	from_date, to_date = tax_rates.get_dates(year)
	content = {
		"title": _("{0} {1}, entered by hand").format(_(country), year),
		"from_date": from_date,
		"to_date": to_date,
		# Not higher than ours, so that our next correction takes over.
		"revision": get_shipped_revision(country, from_date),
		"source": tax_rates.official_address,
		"rates": tax_rates.make_rates(typed),
	}
	return make_table(country, content, is_shipped=0).name


def get_tax_rates_of(country: str) -> TaxRates:
	pack_class = get_pack_class(country)
	if not (pack_class and pack_class.tax_rates):
		frappe.throw(_("Churchit can't work out the tax for {0}.").format(_(country)))
	return pack_class.tax_rates()
