# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Make the rate file of one tax year. The maintainer runs this each December, when the IRS has published the tables:

	python -m churchit.cit_payroll_us.rates.make_rates 2028 --wage-base 200000

The Social Security wage base is in IRS Publication 15, https://www.irs.gov/publications/p15.

The other numbers come from the web page of Publication 15-T, or a saved copy of it (`--page p15t.html`). It writes
`2028.json` beside this file. The same page gives the same file each time. For a correction in mid-year, add
`--revision 2`: a church takes a file only when its revision is higher than the one it has.

The worked examples in the file are printed in the test data of the IRS Tax Withholding Estimator. Copy a few for the
new year from https://github.com/IRS-Public/tax-withholding-estimator into the file by hand, because a site refuses a
file without them.
"""

import argparse
import json
from pathlib import Path
from urllib.request import Request, urlopen

from churchit.cit_payroll_us.publication_15t import ADDRESS, read_page


def make_file(html: str, year: int, revision: int, wage_base: int, examples: list[dict]) -> str:
	"""The text of the rate file for *year* from the publication's page *html* and the *wage_base*."""
	page_year, rates = read_page(html)
	if page_year != year:
		raise SystemExit(f"The page is for {page_year}, not for {year}.")
	content = {
		"title": f"United States {year}",
		"from_date": f"{year}-01-01",
		"to_date": f"{year}-12-31",
		"revision": revision,
		"source": f"IRS Publication 15-T ({year}), {ADDRESS}, and Publication 15",
		"rates": {**rates, "wage_base": wage_base},
		"examples": examples,
	}
	return json.dumps(content, indent=1) + "\n"


def main() -> None:
	parser = argparse.ArgumentParser(description="Make the rate file of one tax year.")
	parser.add_argument("year", type=int)
	parser.add_argument(
		"--wage-base", type=int, required=True, help="the most yearly pay that Social Security counts"
	)
	parser.add_argument("--revision", type=int, default=1)
	parser.add_argument("--page", type=Path, help="a saved copy of the page, instead of the one on irs.gov")
	options = parser.parse_args()

	if options.page:
		html = options.page.read_text(encoding="utf-8")
	else:
		request = Request(ADDRESS, headers={"User-Agent": "Mozilla/5.0"})
		with urlopen(request, timeout=60) as answer:
			html = answer.read().decode("utf-8")

	path = Path(__file__).with_name(f"{options.year}.json")
	examples = json.loads(path.read_text())["examples"] if path.exists() else []
	path.write_text(make_file(html, options.year, options.revision, options.wage_base, examples))
	print(f"{path} has {len(examples)} worked examples.")


if __name__ == "__main__":
	main()
