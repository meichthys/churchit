The IRS sets new payroll tax rates each December and changes some forms each year. Someone must put the new numbers into Churchit before the first payday of January. Until then, payroll stops in each US church where Churchit works out the tax, unless the church enters the new rates itself.

## Each December

- [ ] Look up the new Social Security wage base in [Publication 15](https://www.irs.gov/publications/p15).
- [ ] Run `python -m churchit.cit_payroll_us.rates.make_rates <year> --wage-base <amount>` when the IRS publishes the new [Publication 15-T](https://www.irs.gov/publications/p15t). The 2027 edition came out on December 9, 2026.
- [ ] Copy a few worked examples for the new year from the [IRS Tax Withholding Estimator](https://github.com/IRS-Public/tax-withholding-estimator) into the file. A site refuses a file without them.
- [ ] Run the tests in `churchit/cit_payroll_us/test_withholding.py`.
- [ ] Read the new [Form W-4](https://www.irs.gov/forms-pubs/about-form-w-4) and check that Churchit asks the same questions.
- [ ] Merge the rate file into `develop`, and get it onto `version-16` before January 1. Churches read it from `version-16` each day.
- [ ] Save the new [Form W-2](https://www.irs.gov/pub/irs-pdf/fw2.pdf) as `churchit/cit_payroll_us/forms/blank/w2-<year>.pdf` and add its map of boxes, `forms/maps/<year>.json`. Fill one in and look at each copy. Without them, the Payroll Register has no Form W-2 button for that year.
- [ ] Add the federal holidays to `churchit/cit_payroll_us/due_dates.py` if Congress made a new one.
- [ ] Open each link in the state tax guide of the manual, and correct the rules that changed.

## If the update is late

A church can enter the new rates itself with Make a Tax Table. The published file takes over when it arrives.
