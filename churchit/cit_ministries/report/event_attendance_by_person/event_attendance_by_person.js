frappe.query_reports["Event Attendance by Person"] = {
	filters: [
		...church.report_filters(),
		{
			fieldname: "person",
			label: __("Person"),
			fieldtype: "Link",
			options: "Cit Person",
		},
		{
			fieldname: "event_type",
			label: __("Event Type"),
			fieldtype: "Link",
			options: "Cit Event Type",
		},
		{
			fieldname: "group",
			label: __("Group"),
			fieldtype: "Link",
			options: "Cit Group",
		},
		{
			fieldname: "start",
			label: __("Start Date"),
			fieldtype: "Date",
			default: frappe.datetime.add_months(
				frappe.datetime.get_today(),
				-3,
			),
		},
		{
			fieldname: "end",
			label: __("End Date"),
			fieldtype: "Date",
		},
	],
};
