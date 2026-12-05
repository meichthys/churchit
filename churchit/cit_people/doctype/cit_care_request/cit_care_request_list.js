// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

frappe.listview_settings["Cit Care Request"] = {
	hide_name_column: true,
	hide_name_filter: true,
	filters: [["status", "not in", ["Resolved", "Closed"]]],
};
