# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The pay items of the United States: what each one is for the federal taxes, and who gets the money.

No screen has a switch that turns a tax on or off. The name of the item says what the money is, so a pay slip of an
employer whose tax Churchit works out holds only items of this list, whoever typed them.
"""

from dataclasses import dataclass

from churchit.cit_payroll.lines import CHURCH_SHARE, PAY, SHOWN_ONLY, WITHHELD

IRS = "IRS"

MINISTRY_PAY = "Ministry Pay"
HOUSING = "Housing Allowance"
STATE_TAX = "State Tax"
LOCAL_TAX = "Local Tax"
INCOME_TAX = "Federal Income Tax"
TAX_CORRECTION = "Federal Tax Correction"
ORDINARY_WAGES = "Ordinary Wages"
OVERTIME = "Overtime"
SOCIAL_SECURITY = "Social Security"
MEDICARE = "Medicare"

ADDS, LOWERS, LEAVES = 1, -1, 0


@dataclass(frozen=True)
class Item:
	name: str
	# Two kinds: the worker's part and the church's part have the same name.
	kinds: tuple[str, ...]
	# Whether it adds to the pay that federal income tax is taken from, lowers it or leaves it as it is.
	income_tax: int = LEAVES
	# The same for the pay that Social Security and Medicare are taken from, for staff who are not ministers.
	social_security: int = LEAVES
	# Only a minister gets it.
	is_for_ministers: bool = False
	# Nobody types it for a worker whose tax Churchit works out.
	is_worked_out: bool = False
	is_owed_to_irs: bool = False


ITEMS = {
	item.name: item
	for item in (
		Item(MINISTRY_PAY, (PAY,), ADDS, is_for_ministers=True),
		# It leaves the pay as it is once the church approved it in time.
		Item(HOUSING, (PAY,), ADDS, is_for_ministers=True),
		Item("Parsonage Value", (SHOWN_ONLY,), is_for_ministers=True),
		Item("Social Security Allowance", (PAY,), ADDS, is_for_ministers=True),
		Item(ORDINARY_WAGES, (PAY,), ADDS, ADDS),
		Item(OVERTIME, (PAY,), ADDS, ADDS),
		Item("403(b) Before Tax", (WITHHELD,), LOWERS),
		Item("403(b) Roth", (WITHHELD,)),
		Item("Church's Retirement Contribution", (CHURCH_SHARE,)),
		Item("Health Premium Before Tax", (WITHHELD,), LOWERS, LOWERS),
		Item("Other Deduction After Tax", (WITHHELD,)),
		Item(STATE_TAX, (WITHHELD,)),
		Item(LOCAL_TAX, (WITHHELD,)),
		Item("State Paid Leave", (WITHHELD,)),
		Item("Church's Share of Paid Leave", (CHURCH_SHARE,)),
		Item(TAX_CORRECTION, (WITHHELD,), is_owed_to_irs=True),
		Item(INCOME_TAX, (WITHHELD,), is_worked_out=True, is_owed_to_irs=True),
		Item(SOCIAL_SECURITY, (WITHHELD, CHURCH_SHARE), is_worked_out=True, is_owed_to_irs=True),
		Item(MEDICARE, (WITHHELD, CHURCH_SHARE), is_worked_out=True, is_owed_to_irs=True),
	)
}
