# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

from frappe.model.document import Document


class CitRegularPay(Document):
	"""One line of a worker's regular pay. It counts from its date on, until a newer row takes its place."""
