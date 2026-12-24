# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The two Notifications about the Payments and Forms list: one before a due date, one after it.

They name no amount, payee or worker, because the mail stays in lists that more people read. The one after the due date
also goes to those who answer for the money, because leaders can owe withheld tax themselves. They cannot open the
item, so it sends them to the people who can.
"""

import frappe

from churchit.cit_payroll.due_items import DUE_ITEM

DUE_SOON = "Payroll Payment or Form Due"
OVERDUE = "Payroll Payment or Form Overdue"
DAYS_BEFORE, DAYS_AFTER = 5, 1

DUE_DATE = "{{ frappe.utils.formatdate(doc.due_date, 'EEEE, MMMM d, yyyy') }}"
DUE_SOON_MESSAGE = f"""<p>A payroll payment or form is due on {DUE_DATE}.</p>

<p>Pay or file it, then record it on the Payments and Forms list.</p>

<p><a href="{{{{ frappe.utils.get_url_to_form(doc.doctype, doc.name) }}}}">Open it</a></p>
"""
OVERDUE_MESSAGE = f"""<p>A payroll payment or form of {{{{ frappe.db.get_value("Cit Payroll Employer", doc.employer, "legal_name") | e }}}} was due on {DUE_DATE}. It is not recorded as paid or filed.</p>

<p>If it is done, whoever runs payroll records it on the Payments and Forms list. If not, pay or file it today: a late tax payment can bring a penalty, and church leaders can be asked to pay withheld tax themselves.</p>
"""


def create_reminders() -> None:
	"""Insert both Notifications, once. They are not standard, because production cannot enable a shipped one, and a
	church may change them."""
	editors = ("Church Payroll Editor",)
	add_reminder(DUE_SOON, "Days Before", DAYS_BEFORE, editors, DUE_SOON_MESSAGE)
	add_reminder(
		OVERDUE, "Days After", DAYS_AFTER, (*editors, "Church Finance", "Church Manager"), OVERDUE_MESSAGE
	)


def add_reminder(name: str, event: str, days: int, roles: tuple[str, ...], message: str) -> None:
	if frappe.db.exists("Notification", name):
		return
	frappe.get_doc(
		{
			"doctype": "Notification",
			"name": name,
			"subject": name,
			"document_type": DUE_ITEM,
			"event": event,
			"date_changed": "due_date",
			"days_in_advance": days,
			"condition_type": "Python",
			"condition": "doc.docstatus == 0 and doc.is_first_of_its_payment",
			"channel": "Email",
			"enabled": 1,
			"is_standard": 0,
			"send_system_notification": 1,
			"message_type": "HTML",
			"message": message,
			"recipients": [{"receiver_by_role": role} for role in roles],
		}
	).insert(ignore_permissions=True)
