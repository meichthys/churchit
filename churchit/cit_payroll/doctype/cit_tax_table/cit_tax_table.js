// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

frappe.ui.form.on("Cit Tax Table", {
	refresh(frm) {
		const { numbers = [], title_before } = frm.doc.__onload || {};
		frm.fields_dict.numbers.$wrapper.html(
			get_numbers_table(numbers, title_before),
		);
	},
});

// Every number of the table, with the ones that differ from the table before it in bold.
function get_numbers_table(numbers, title_before) {
	if (!numbers.length) return "";
	const as_text = (value) =>
		value == null ? "" : format_number(value, null, 0);
	const changed = numbers.filter((row) => row.value !== row.value_before);
	const words =
		title_before &&
		__("{0} of {1} numbers differ from {2}.", [
			changed.length,
			numbers.length,
			frappe.utils.escape_html(title_before),
		]);
	let group;
	const rows = numbers.map((row) => {
		const heading =
			row.group === group
				? ""
				: `<tr><th colspan="3">${frappe.utils.escape_html(row.group)}</th></tr>`;
		group = row.group;
		const value = as_text(row.value);
		return `${heading}<tr><td>${frappe.utils.escape_html(row.label)}</td>
			<td class="text-right">${changed.includes(row) ? `<b>${value}</b>` : value}</td>
			<td class="text-right text-muted">${as_text(row.value_before)}</td></tr>`;
	});
	return `${words ? `<p>${words}</p>` : ""}
		<table class="table table-condensed" style="max-width: 560px">
			<thead><tr><th></th><th class="text-right">${__("This Table")}</th>
				<th class="text-right">${title_before ? __("Before") : ""}</th></tr></thead>
			<tbody>${rows.join("")}</tbody>
		</table>`;
}
