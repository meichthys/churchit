// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

// The list opens with the people who work here now.
frappe.listview_settings["Cit Payroll Worker"] = {
	hide_name_column: true,
	hide_name_filter: true,
	filters: [["end_date", "is", "not set"]],
};
