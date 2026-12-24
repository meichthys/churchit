// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

// A draft is still to do, and a submitted item is done. The list opens with what is left to do.
frappe.listview_settings["Cit Payroll Due Item"] = {
	hide_name_column: true,
	hide_name_filter: true,
	filters: [["docstatus", "=", "0"]],
	has_indicator_for_draft: true,
	has_indicator_for_cancelled: true,
	add_fields: ["item_type"],
	formatters: {
		// A form has no amount.
		amount: (value, _df, doc) =>
			doc.item_type === "Form" ? "" : format_currency(value),
	},
	get_indicator(doc) {
		if (doc.docstatus === 0)
			return [__("To Do"), "orange", "docstatus,=,0"];
		if (doc.docstatus === 1)
			return [
				doc.item_type === "Form" ? __("Filed") : __("Paid"),
				"green",
				"docstatus,=,1",
			];
		return [__("Cancelled"), "gray", "docstatus,=,2"];
	},
};
