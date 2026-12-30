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
		if (column.fieldname === "period" && data?.year_form) {
			return (
				default_formatter(value, row, column, data) +
				get_year_form_link(data)
			);
		}
		if (column.fieldname !== "worker_name" || !data?.worker) {
			return default_formatter(value, row, column, data);
		}
		const name = frappe.utils.escape_html(value);
		return frappe.utils.get_form_link(
			"Cit Payroll Worker",
			data.worker,
			true,
			name,
		);
	},
	onload(report) {
		report.page.wrapper
			.off("click.year_form")
			.on("click.year_form", "a.year-form", (event) => {
				event.preventDefault();
				const { href, dataset } = event.currentTarget;
				const row = report.data.find(
					({ worker, year_form }) =>
						worker === dataset.worker &&
						String(year_form?.year) === dataset.year,
				);
				download_year_form(href, row.year_form);
			});
	},
};

// The form of the year, where the employer's country has one that Churchit fills in.
function get_year_form_link({ worker, year_form }) {
	const args = new URLSearchParams({ worker, year: year_form.year });
	const label = frappe.utils.escape_html(year_form.label);
	return ` <a class="year-form ml-2" data-worker="${frappe.utils.escape_html(worker)}" data-year="${year_form.year}" style="text-decoration: underline" href="/api/method/${year_form.method}?${args}">${label}</a>`;
}

// Fetched, because a plain link would show a refusal as raw JSON.
async function download_year_form(url, { label, year, by_hand }) {
	const response = await fetch(url, { credentials: "same-origin" });
	if (!response.ok) {
		const { _server_messages } = await response.json().catch(() => ({}));
		const [message] = JSON.parse(_server_messages || "[]");
		frappe.msgprint(
			message
				? JSON.parse(message)
				: __("The form could not be downloaded. Try again."),
		);
		return;
	}
	const link = document.createElement("a");
	link.href = URL.createObjectURL(await response.blob());
	link.download = `${label} ${year}.pdf`;
	link.click();
	URL.revokeObjectURL(link.href);
	frappe.msgprint({
		title: __("{0}: What You Still Type", [label]),
		message: by_hand.map(frappe.utils.escape_html),
		as_list: true,
	});
}
