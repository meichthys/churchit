// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

// Frappe's own Draft pill is red, the color of a failure. An unsubmitted run waits for the treasurer.
frappe.listview_settings["Cit Pay Run"] = {
	hide_name_column: true,
	hide_name_filter: true,
	has_indicator_for_draft: true,
	has_indicator_for_cancelled: true,
	get_indicator(doc) {
		if (doc.docstatus === 0)
			return [__("Pending"), "orange", "docstatus,=,0"];
		if (doc.docstatus === 1)
			return [__("Submitted"), "blue", "docstatus,=,1"];
		return [__("Cancelled"), "gray", "docstatus,=,2"];
	},
	formatters: {
		// A draft stores no cost, because its amounts still follow the workers' regular pay.
		total_cost: (value, df, doc) =>
			doc.docstatus === 0
				? ""
				: frappe.format(value, df, { inline: true }),
	},
};
