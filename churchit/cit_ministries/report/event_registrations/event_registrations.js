// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

frappe.query_reports["Event Registrations"] = {
	filters: [
		...church.report_filters(),
		{
			fieldname: "event",
			label: __("Event"),
			fieldtype: "Link",
			options: "Cit Event",
			description: __(
				"Choose an event to see a column for each of its questions.",
			),
		},
		{
			fieldname: "status",
			label: __("Status"),
			fieldtype: "Select",
			options: ["", "Pending", "Confirmed", "Waitlisted", "Cancelled"],
		},
	],
};
