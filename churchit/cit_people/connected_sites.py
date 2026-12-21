# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Apps on other websites, such as EvangelizeIT, that members connect to this church site.

The app registers its site, a member signs in through Frappe's OAuth Allow screen, and an approver
(`cit_ai_settings.can_loosen`) approves the site. Then the app sends the replies of people who asked
for contact as Connection Cards, in calls that the site key signs.
"""

import frappe

from churchit.cit_people.doctype.cit_connected_site.cit_connected_site import MEMBER
from churchit.cit_setup.doctype.cit_ai_settings.cit_ai_settings import can_loosen


def is_connected_sites_on() -> bool:
	"""People Settings > Take Connections from Apps on Other Sites."""
	return bool(frappe.db.get_single_value("Cit People Settings", "allow_connected_sites"))


def has_member_permission(doc, ptype=None, user=None) -> bool:
	"""has_permission hook for Connected Site Member: each row names a login of any church, so only an
	approver reaches the rows."""
	return can_loosen(user)


def member_query_conditions(user=None, doctype=None) -> str:
	"""permission_query_conditions for Connected Site Member: only an approver lists the rows."""
	return "" if can_loosen(user) else "1 = 0"


def forget_user(user, method=None) -> None:
	"""doc_events on_trash of User: the user's links to connected sites go with the user."""
	if frappe.flags.in_migrate and not frappe.db.table_exists(MEMBER):
		return  # another app's patch deleted a User before migrate made the table
	# church-scope: the links of one user, whatever church the user is in
	for name in frappe.get_all(MEMBER, filters={"user": user.name}, pluck="name"):
		# A Deleted Document would keep the member key.
		frappe.delete_doc(MEMBER, name, ignore_permissions=True, delete_permanently=True)
