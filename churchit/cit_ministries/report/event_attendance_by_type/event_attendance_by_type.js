frappe.query_reports["Event Attendance by Type"] = {
	filters: [
		...church.report_filters(),
		{
			fieldname: "group",
			label: __("Group"),
			fieldtype: "Link",
			options: "Cit Group",
		},
	],
	onload: function (report) {
		report.page_title = __("Check-Ins by Event");
		report.page.set_title(report.page_title);
	},
};
