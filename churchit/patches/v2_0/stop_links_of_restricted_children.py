# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

import frappe

from churchit.cit_ministries.member_ministry_team import stop_sent_links


def execute():
	"""Stop the links that children had before their Pickup Restriction, as a new restriction now does."""
	for child in frappe.get_all("Cit Pickup Restriction", pluck="child", distinct=True):
		stop_sent_links(child)
