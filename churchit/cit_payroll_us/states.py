# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The states, and where each one tells an employer how much of its income tax to withhold.

Churchit works out no state tax. A treasurer looks the amount up on the state's own page and types it. The manual has
more on each state.
"""

# These take no income tax from wages.
STATES_WITHOUT_INCOME_TAX = (
	"Alaska",
	"Florida",
	"Nevada",
	"New Hampshire",
	"South Dakota",
	"Tennessee",
	"Texas",
	"Washington",
	"Wyoming",
)
STATE_TAX_PAGES = {
	"Alabama": "https://www.revenue.alabama.gov/individual-corporate/withholding-tax/",
	"Arizona": "https://azdor.gov/business/withholding-tax",
	"Arkansas": "https://www.dfa.arkansas.gov/office/taxes/income-tax-administration/withholding-tax-branch/",
	"California": "https://edd.ca.gov/en/payroll_taxes/rates_and_withholding/",
	"Colorado": "https://tax.colorado.gov/DR1098",
	"Connecticut": "https://portal.ct.gov/drs/withholding-taxes/tax-information",
	"Delaware": "https://revenue.delaware.gov/employers-guide-withholding-regulations-employers-duties/",
	"District of Columbia": "https://otr.cfo.dc.gov/page/withholding-tax-forms",
	"Georgia": "https://dor.georgia.gov/taxes/withholding-tax-employers",
	"Hawaii": "https://tax.hawaii.gov/forms/a1_b1_5whhold/",
	"Idaho": "https://tax.idaho.gov/taxes/income-tax/withholding/",
	"Illinois": "https://tax.illinois.gov/forms/withholding.html",
	"Indiana": "https://www.in.gov/dor/business-tax/withholding-income-tax/",
	"Iowa": "https://revenue.iowa.gov/taxes/tax-guidance/withholding-tax",
	"Kansas": "https://www.ksrevenue.gov/bustaxtypeswh.html",
	"Kentucky": "https://revenue.ky.gov/",
	"Louisiana": "https://revenue.louisiana.gov/businesses/widely-used-tax-types/withholding/",
	"Maine": "https://www.maine.gov/revenue/",
	"Maryland": "https://www.marylandcomptroller.gov/",
	"Massachusetts": "https://www.mass.gov/info-details/withholding-tax-guide",
	"Michigan": "https://www.michigan.gov/taxes/business-taxes/withholding/calendar-year-tax-information",
	"Minnesota": "https://www.mndor.state.mn.us/tp/eservices/_/?link=WthCalc",
	"Mississippi": "https://www.dor.ms.gov/business/withholding-tax",
	"Missouri": "https://mytax.mo.gov/rptp/portal/home/withholding-calculator",
	"Montana": "https://revenue.mt.gov/taxes/withholding-tax/form-mw-4",
	"Nebraska": "https://revenue.nebraska.gov/about/forms/income-tax-withholding-forms",
	"New Jersey": "https://www.nj.gov/treasury/taxation/businesses/payroll/index.shtml",
	"New Mexico": "https://www.tax.newmexico.gov/businesses/withholding-tax-and-workers-compensation/",
	"New York": "https://www.tax.ny.gov/bus/wt/wtidx.htm",
	"North Carolina": "https://www.ncdor.gov/taxes-forms/withholding-tax",
	"North Dakota": "https://www.tax.nd.gov/income-tax-withholding",
	"Ohio": "https://tax.ohio.gov/individual/withholding/withholding-tax-calculator",
	"Oklahoma": "https://oklahoma.gov/tax/businesses/withholding.html",
	"Oregon": "https://www.oregon.gov/dor/programs/businesses/pages/withholding-and-payroll-tax.aspx",
	"Pennsylvania": "https://www.pa.gov/agencies/revenue/resources/tax-types-and-information/employer-withholding",
	"Rhode Island": "https://tax.ri.gov/",
	"South Carolina": "https://dor.sc.gov/withholding",
	"Utah": "https://tax.utah.gov/",
	"Vermont": "https://tax.vermont.gov/",
	"Virginia": "https://www.tax.virginia.gov/withholding-tax",
	"West Virginia": "https://tax.wv.gov/Business/Withholding/Pages/WithholdingTaxForms.aspx",
	"Wisconsin": "https://www.revenue.wi.gov/Pages/Apps/Withholding-Calculator.aspx",
}
