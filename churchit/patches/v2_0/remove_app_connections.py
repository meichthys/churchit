# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

import frappe

DOCTYPES = ("Cit Connected Site", "Cit Connected Site Church", "Cit Connected Site Member")
CARD = "Cit Connection Card"
FOLLOW_UP = "Cit Follow-up Card"
# What another app filled in on a Connection Card. Migrate removes the fields and leaves their columns.
CARD_COLUMNS = (
	"source_app",
	"reference",
	"connected_site",
	"answer_language",
	"consent_method",
	"consented_at",
	"consent_wording",
)


def execute():
	"""Remove what the connections with other IBTools apps left on a site that ran develop.

	The tokens go first. Frappe does not limit what a token can do by its scope, and Churchit's own limit
	went with the connections, so a token that stays would open the whole API as its member.
	"""
	delete_oauth_clients()
	delete_withdrawn_cards()
	frappe.db.delete("Singles", {"doctype": "Cit People Settings", "field": "allow_connected_sites"})
	frappe.db.delete("__Auth", {"doctype": ("in", DOCTYPES)})
	# Last, because MariaDB commits at each drop. Migrate then deletes the doctypes and leaves their tables.
	drop_card_columns()
	for doctype in DOCTYPES:
		frappe.db.sql_ddl(f"drop table if exists `tab{doctype}`")


def drop_card_columns() -> None:
	if frappe.db.table_exists(CARD):
		drops = ", ".join(f"drop column if exists `{column}`" for column in CARD_COLUMNS)
		frappe.db.sql_ddl(f"alter table `tab{CARD}` {drops}")
		frappe.clear_cache(doctype=CARD)


def delete_oauth_clients() -> None:
	"""Delete each OAuth Client that has a scope of the connections, and each token and code that came from it."""
	clients = get_names_with_connection_scope("OAuth Client")
	for doctype in ("OAuth Bearer Token", "OAuth Authorization Code"):
		frappe.db.delete(doctype, {"name": ("in", get_names_with_connection_scope(doctype))})
		frappe.db.delete(doctype, {"client": ("in", clients)})
	frappe.db.delete("OAuth Client Role", {"parenttype": "OAuth Client", "parent": ("in", clients)})
	frappe.db.delete("OAuth Client", {"name": ("in", clients)})


def get_names_with_connection_scope(doctype: str) -> list[str]:
	"""The records of *doctype* with a scope that starts with "ibt.", in small or capital letters."""
	return [
		row.name
		for row in frappe.get_all(doctype, fields=["name", "scopes"])
		if any(scope.upper().startswith("IBT.") for scope in (row.scopes or "").split())
	]


def delete_withdrawn_cards() -> None:
	"""Delete the Connection Cards that Churchit emptied when a person took their request back."""
	if not frappe.db.table_exists(CARD):
		return

	# church-scope: every emptied card on the site, whichever church it came to
	for name in frappe.get_all(CARD, filters={"status": "Withdrawn"}, pluck="name"):
		# The closed follow-up stays, as staff may have worked on it, and would refuse the delete.
		frappe.db.set_value(
			FOLLOW_UP,
			{"source_type": CARD, "source_name": name},
			{"source_type": None, "source_name": None},
			update_modified=False,
		)
		frappe.delete_doc(CARD, name, ignore_permissions=True, delete_permanently=True)
