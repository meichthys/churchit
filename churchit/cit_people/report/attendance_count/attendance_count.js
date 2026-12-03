// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

frappe.query_reports["Attendance Count"] = {
	filters: [
		...church.report_filters(),
		{
			fieldname: "from_date",
			label: __("Since"),
			fieldtype: "Date",
			reqd: 1,
			default: frappe.datetime.add_months(
				frappe.datetime.get_today(),
				-3,
			),
		},
		{
			fieldname: "to_date",
			label: __("Until"),
			fieldtype: "Date",
		},
		{
			fieldname: "min_times",
			label: __("At Least (Times)"),
			fieldtype: "Int",
			default: 1,
		},
		{
			fieldname: "event_type",
			label: __("Event Type"),
			fieldtype: "Link",
			options: "Cit Event Type",
		},
	],
	onload: function (report) {
		const filter = report.get_filter("min_times");
		filter.$input.attr("title", filter.df.label);
	},
};
