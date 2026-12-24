# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

from frappe.model.document import Document


class CitPaySlipLine(Document):
	"""One line of a pay slip: what is paid, withheld, paid on top or only shown."""
