// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

// A slip is final with its pay run, so it has the run's pill.
frappe.listview_settings["Cit Pay Slip"] = {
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
};
