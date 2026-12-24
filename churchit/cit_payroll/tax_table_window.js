// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

// New tax rates: the ones that Churchit published, or the ones that somebody types.
frappe.provide("churchit.payroll");

churchit.payroll.check_for_new_rates = () =>
	frappe
		.xcall("churchit.cit_payroll.tax_tables.check_for_new_rates")
		.then((titles) =>
			frappe.msgprint({
				title: __("Check for New Rates"),
				message: titles.length
					? __("New: {0}", [
							titles.map(frappe.utils.escape_html).join(", "),
						])
					: __("You have the newest rates that Churchit published."),
			}),
		);

// Ask for the country and the year, then open the window.
churchit.payroll.ask_for_a_tax_table = () => {
	const countries = frappe.boot.churchit.payroll_countries;
	const year = new Date().getFullYear();
	frappe.prompt(
		[
			{
				fieldname: "country",
				fieldtype: "Select",
				label: __("Country"),
				options: countries,
				default: countries[0],
				reqd: 1,
				hidden: countries.length === 1,
			},
			{
				fieldname: "year",
				fieldtype: "Select",
				label: __("Tax Year"),
				options: [year - 1, year, year + 1],
				default: new Date().getMonth() > 9 ? year + 1 : year,
				reqd: 1,
				description: __(
					"Only needed when the rates of Churchit are late or wrong.",
				),
			},
		],
		({ country, year }) =>
			churchit.payroll.make_tax_table(country, year, (name) =>
				frappe.set_route("Form", "Cit Tax Table", name),
			),
		__("Make a Tax Table"),
		__("Continue"),
	);
};

// The window with each number of *year* beside the one that counts now. It calls *on_made* with the new table.
churchit.payroll.make_tax_table = async (country, year, on_made) => {
	const table = await frappe.xcall(
		"churchit.cit_payroll.tax_tables.get_table_to_fill",
		{ country, year },
		"GET",
	);
	const dialog = new frappe.ui.Dialog({
		title: __("Tax Table {0}", [year]),
		size: "large",
		fields: [
			{ fieldtype: "HTML", options: get_introduction(table, year) },
			...get_number_fields(table),
		],
		primary_action_label: __("Use These Rates"),
		primary_action(values) {
			confirm_if_unchanged(table, values, () =>
				frappe
					.xcall("churchit.cit_payroll.tax_tables.make_tax_table", {
						country,
						year,
						numbers: values,
					})
					.then((name) => {
						dialog.hide();
						on_made(name);
					}),
			);
		},
	});
	for (const { key } of table.numbers)
		dialog.fields_dict[key].df.onchange = () => mark_change(dialog, key);
	dialog.numbers = Object.fromEntries(
		table.numbers.map((row) => [row.key, row]),
	);
	dialog.show();
	for (const { key } of table.numbers) mark_change(dialog, key);
};

function get_introduction(table, year) {
	const link = `<a href="${encodeURI(table.official_address)}" target="_blank" rel="noopener">${__("Open the official tables")}</a>`;
	const words = table.is_filled
		? __(
				"Churchit filled these in from the official page for {0}. Compare a few of them, then use them.",
				[year],
			)
		: __(
				"The official page did not give the tables for {0}. Type each amount from them.",
				[year],
			);
	return `<p>${words} ${link}</p>`;
}

function get_number_fields(table) {
	const fields = [];
	let group, place;
	table.numbers.forEach((row) => {
		if (row.group !== group) {
			fields.push({ fieldtype: "Section Break", label: row.group });
			group = row.group;
			place = 0;
		} else if (++place % 2 === 0)
			fields.push({ fieldtype: "Column Break" });
		fields.push({
			fieldname: row.key,
			fieldtype: "Float",
			precision: 0,
			label: row.label,
			default: row.value,
			reqd: 1,
		});
	});
	return fields;
}

// The amount that counts now, in orange when the new one is far from it.
function mark_change(dialog, key) {
	const before = dialog.numbers[key].value_before;
	if (before == null) return;
	const value = dialog.get_value(key);
	const is_large = value && Math.abs(value / before - 1) > 0.1;
	const now = __("Now {0}", [format_number(before, null, 0)]);
	dialog.fields_dict[key].set_description(
		is_large
			? `<span class="text-warning">${__("{0}. A large change: check it.", [now])}</span>`
			: now,
	);
}

function confirm_if_unchanged(table, values, go_on) {
	const is_unchanged = table.numbers.every(
		(row) => row.value_before === values[row.key],
	);
	if (!is_unchanged) return go_on();
	frappe.confirm(
		__("These are the same rates as in {0}. Use them all the same?", [
			frappe.utils.escape_html(table.title_before),
		]),
		go_on,
	);
}
