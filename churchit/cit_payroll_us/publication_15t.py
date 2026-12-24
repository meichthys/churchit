# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Reads the yearly tax tables from the web page of IRS Publication 15-T, https://www.irs.gov/publications/p15t.

The maintainer's script (`rates/make_rates.py`) and a church that makes its own table both use it. Plain Python, so
that the script runs without a site. It raises a ValueError when the page looks different from what it knows.
"""

import re
from html.parser import HTMLParser

from churchit.cit_payroll_us.withholding import (
	HEAD_OF_HOUSEHOLD,
	MARRIED,
	ONE_JOB,
	PERCENTS,
	SINGLE,
	TWO_JOBS,
	check_rates,
)

ADDRESS = "https://www.irs.gov/publications/p15t"
STATUS_NAMES = {
	"Married Filing Jointly": MARRIED,
	"Single or Married Filing Separately": SINGLE,
	"Head of Household": HEAD_OF_HOUSEHOLD,
}


class PageReader(HTMLParser):
	"""Collects the text of a page and the cells of its table rows."""

	def __init__(self):
		super().__init__()
		self.words, self.rows, self.cell = [], [], None

	def handle_starttag(self, tag, attrs):
		if tag == "tr":
			self.rows.append([])
		elif tag in ("td", "th") and self.rows:
			self.cell = []

	def handle_endtag(self, tag):
		if tag in ("td", "th") and self.cell is not None:
			self.rows[-1].append(clean(self.cell))
			self.cell = None

	def handle_data(self, data):
		self.words.append(data)
		if self.cell is not None:
			self.cell.append(data)


def clean(words: list[str]) -> str:
	return " ".join("".join(words).split())


def read_page(html: str) -> tuple[int, dict]:
	"""(year, rates) of the publication's page *html*."""
	reader = PageReader()
	reader.feed(html)
	text = clean(reader.words)
	year = re.search(r"Publication 15-T \((\d{4})\)", text)
	adjustment = re.search(r"enter \$([\d,]+) if the taxpayer is married filing jointly or \$([\d,]+)", text)
	allowance = re.search(r"Multiply line 1j by \$([\d,]+)", text)
	if not (year and adjustment and allowance):
		raise ValueError("The page is not Publication 15-T as we know it.")
	rates = {
		"brackets": read_brackets(reader.rows),
		"adjustment": {MARRIED: to_number(adjustment[1]), "other": to_number(adjustment[2])},
		"allowance": to_number(allowance[1]),
	}
	check_rates(rates)
	return int(year[1]), rates


def read_brackets(rows: list[list[str]]) -> dict:
	"""The first tables of the page: on the left the one for one job, on the right the one for two jobs."""
	brackets = {ONE_JOB: {}, TWO_JOBS: {}}
	status = None
	for cells in rows:
		if cells and cells[0] in STATUS_NAMES:
			status = STATUS_NAMES[cells[0]]
		elif status and len(cells) == 10 and "%" in cells[3]:
			for jobs, half in ((ONE_JOB, cells[:5]), (TWO_JOBS, cells[5:])):
				start, _below, tax, percent, _over = half
				table = brackets[jobs].setdefault(status, [])
				# Later on the page the same names head the tables for one payday.
				if len(table) < len(PERCENTS):
					table.append([to_number(start), to_number(tax), to_number(percent)])
	if any(len(tables) < len(STATUS_NAMES) for tables in brackets.values()):
		raise ValueError("The page does not have the six yearly tables.")
	return brackets


def to_number(text: str) -> int | float:
	number = float(re.sub(r"[$,%\s]", "", text))
	return int(number) if number.is_integer() else number
