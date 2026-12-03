import frappe
from frappe import _
from frappe.query_builder.functions import Coalesce, Sum
from frappe.utils import get_year_start, today
from pypika import Order

from churchit.church_scope import scoped


@frappe.whitelist(methods=["GET", "POST"])
def get(
	chart_name: str | None = None,
	chart: str | dict | None = None,
	no_cache: bool | int | None = None,
	filters: str | list | dict | None = None,
	**kwargs,
) -> dict:
	"""Chart source: this year's submitted giving of the ten largest funds, in the reader's churches. Reads only."""
	frappe.has_permission("Cit Collection", "report", throw=True)
	Donation = frappe.qb.DocType("Cit Donation")
	Collection = frappe.qb.DocType("Cit Collection")
	Fund = frappe.qb.DocType("Cit Fund")

	query = (
		frappe.qb.from_(Donation)
		.join(Collection)
		.on(Collection.name == Donation.parent)
		.left_join(Fund)
		.on(Fund.name == Donation.fund)
		.select(
			Coalesce(Fund.fund, Donation.fund).as_("label"),
			Sum(Donation.amount).as_("total"),
		)
		.where(
			(Collection.docstatus == 1)
			& Donation.fund.isnotnull()
			& (Collection.date >= get_year_start(today()))
		)
		.groupby(Donation.fund)
		.orderby(Sum(Donation.amount), order=Order.desc)
		.limit(10)
	)
	rows = scoped(query, Collection, {}).run(as_dict=True)
	return {
		"labels": [r["label"] for r in rows],
		"datasets": [{"name": _("Giving by Fund"), "values": [float(r["total"] or 0) for r in rows]}],
	}
