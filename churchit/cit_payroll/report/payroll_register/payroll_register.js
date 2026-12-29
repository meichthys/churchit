// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

frappe.query_reports["Payroll Register"] = {
	filters: [
		...church.report_filters(),
		{
			fieldname: "employer",
			label: __("Employer"),
			fieldtype: "Link",
			options: "Cit Payroll Employer",
		},
		{
			fieldname: "worker",
			label: __("Worker"),
			fieldtype: "Link",
			options: "Cit Payroll Worker",
		},
		{
			fieldname: "from_date",
			label: __("From Date"),
			fieldtype: "Date",
			default: frappe.datetime.year_start(),
		},
		{
			fieldname: "to_date",
			label: __("To Date"),
			fieldtype: "Date",
			default: frappe.datetime.year_end(),
		},
		{
			fieldname: "show",
			label: __("One Row for Each"),
			fieldtype: "Select",
			options: [
				{ value: "Payday", label: __("Payday") },
				{ value: "Month", label: __("Month") },
				{ value: "Quarter", label: __("Quarter") },
				{ value: "Year", label: __("Year") },
			],
			default: "Payday",
		},
	],
	formatter(value, row, column, data, default_formatter) {
		if (column.fieldname !== "worker_name" || !data?.worker) {
			return default_formatter(value, row, column, data);
		}
		const name = frappe.utils.escape_html(value);
		let html = frappe.utils.get_form_link(
			"Cit Payroll Worker",
			data.worker,
			true,
			name,
		);
		const year = (frappe.query_report.filters || []).find(
			(f) => f.df.fieldname === "from_date",
		)?.default;
		const y = year
			? new Date(year).getFullYear()
			: new Date().getFullYear();
		html +=
			' <a class="btn btn-xs" href="/api/method/churchit.cit_payroll_us.forms.api.download_w2?worker=' +
			encodeURIComponent(data.worker) +
			"&year=" +
			y +
			'">Form W-2</a>';
		return html;
	},
};
