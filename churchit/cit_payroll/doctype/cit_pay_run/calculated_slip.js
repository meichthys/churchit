// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

// The window of a pay slip that Churchit works out. Somebody types only what is different this time, and the server
// works the amounts out again while they type (slip_window.preview_pay_slip).
frappe.provide("churchit.payroll");

churchit.payroll.edit_calculated_slip = (frm, slip) => {
	const dialog = new frappe.ui.Dialog({
		title: frappe.utils.escape_html(slip.worker_name),
		size: "large",
		static: true, // a click beside the window would lose what was typed
		fields: get_calculated_fields(slip),
		primary_action_label: __("Save Pay Slip"),
		primary_action: () => save_calculated_slip(frm, slip, dialog),
		secondary_action_label: __("Cancel"),
		secondary_action: () => dialog.hide(),
	});
	dialog.$wrapper.addClass("payroll-slip");
	dialog.fields_dict.about.$wrapper.html(churchit.payroll.get_about(slip));
	const preview = frappe.utils.debounce(
		() => preview_slip(frm, slip, dialog),
		300,
	);
	dialog.$wrapper.on("input change", ".modal-body", preview);
	show_result(dialog, slip);
	dialog.show();
};

// What a calculated slip holds and why, for a window with or without boxes.
churchit.payroll.get_calculated_result = (slip) => {
	if (!slip.lines.length)
		return `<p class="text-muted">${__("There is no pay this time, so there is no pay slip.")}</p>`;
	const reasons = slip.reasons
		.map((reason) => `<li>${frappe.utils.escape_html(reason)}</li>`)
		.join("");
	return `${churchit.payroll.get_lines_table(slip)}
		<p class="payroll-home"><b>${__("Take-Home Pay")}</b><b>${churchit.payroll.money(slip.take_home_pay)}</b></p>
		<h4>${__("Why These Amounts")}</h4><ul>${reasons}</ul>`;
};

function get_calculated_fields(slip) {
	const { get_date_field } = churchit.payroll;
	const has_one_time = slip.one_time.length > 0;
	return [
		{ fieldtype: "HTML", fieldname: "about" },
		{ fieldtype: "Section Break", hide_border: 1 },
		get_date_field("period_from", __("Pay Period From"), slip),
		...slip.hours.map((row, index) => get_hours_field(slip, row, index)),
		{
			fieldtype: "Check",
			fieldname: "no_regular_pay",
			label: __("No Regular Pay This Time"),
			description: __("No hours worked, or unpaid leave."),
			default: slip.no_regular_pay,
		},
		{ fieldtype: "Column Break" },
		get_date_field("period_to", __("Pay Period To"), slip),
		...slip.asked.flatMap(get_asked_fields),
		{
			fieldtype: "Section Break",
			label: __("One-Time Pay and Corrections"),
			collapsible: 1,
			collapsible_depends_on: `eval:${has_one_time}`,
			description: __(
				"A gift, a bonus, missed pay or a correction. Type a minus to take back too much pay.",
			),
		},
		get_one_time_field(slip),
		{ fieldtype: "Section Break", label: __("Pay Slip") },
		{ fieldtype: "HTML", fieldname: "result" },
	];
}

// The box for the hours of one item. It starts blank, so that nobody is paid for the hours of the last time.
function get_hours_field(slip, row, index) {
	const rate = churchit.payroll.money(row.rate);
	return {
		fieldtype: "Float",
		fieldname: `hours_${index}`,
		label:
			slip.hours.length > 1
				? __("Hours of {0}", [__(row.item)])
				: __("Hours"),
		default: row.hours,
		precision: 2,
		non_negative: 1,
		depends_on: "eval:!doc.no_regular_pay",
		description: __("{0} an hour. Type the hours of this pay period.", [
			rate,
		]),
	};
}

// The box of an amount that Churchit can't work out, and the tick for none.
function get_asked_fields(asked, index) {
	const label = __(asked.item);
	const link = asked.address
		? `<a href="${encodeURI(asked.address)}" target="_blank" rel="noopener">${__("Look up {0}", [frappe.utils.escape_html(asked.owed_to)])}</a>`
		: "";
	const none = __("No {0}", [label]);
	return [
		{
			fieldtype: "Currency",
			fieldname: `asked_${index}`,
			label,
			default: asked.amount,
			hidden: !asked.is_needed,
			depends_on: `eval:!doc.none_${index}`,
			description: `${frappe.utils.escape_html(asked.note)} ${link}`,
		},
		{
			fieldtype: "Check",
			fieldname: `none_${index}`,
			label: none,
			default: asked.is_none,
			hidden: !asked.is_needed,
			description: __("Only if there is none for this worker."),
		},
	];
}

function get_one_time_field(slip) {
	const asked = slip.asked.map((row) => row.item);
	const names = Object.keys(slip.items).filter(
		(name) => !asked.includes(name),
	);
	const column = (fieldtype, fieldname, label, columns, more) => ({
		fieldtype,
		fieldname,
		label,
		columns,
		in_list_view: 1,
		...more,
	});
	return {
		fieldtype: "Table",
		fieldname: "one_time",
		in_place_edit: true,
		data: slip.one_time,
		fields: [
			column("Select", "item", __("Item"), 3, {
				options: ["", ...names],
			}),
			column("Currency", "amount", __("Amount"), 2),
			column("Data", "note", __("Note"), 3, {
				placeholder: __("Such as Christmas gift"),
			}),
			column("Data", "owed_to", __("Owed To"), 2),
			column("Date", "approved_on", __("Approved On"), 2),
		],
	};
}

// What the window sends: an amount that is hidden is not asked for.
function get_typed_values(slip, dialog) {
	const asked = {};
	slip.asked.forEach((row, index) => {
		if (dialog.fields_dict[`asked_${index}`].df.hidden) return;
		asked[row.item] = {
			amount: dialog.get_value(`asked_${index}`),
			is_none: dialog.get_value(`none_${index}`),
		};
	});
	const hours = Object.fromEntries(
		slip.hours.map((row, index) => [
			row.item,
			dialog.get_value(`hours_${index}`),
		]),
	);
	return {
		period_from: dialog.get_value("period_from"),
		period_to: dialog.get_value("period_to"),
		no_regular_pay: dialog.get_value("no_regular_pay"),
		one_time: (dialog.get_value("one_time") || []).filter(
			(row) => row.item || row.amount,
		),
		asked,
		hours,
		version: slip.version,
	};
}

async function preview_slip(frm, slip, dialog) {
	const values = get_typed_values(slip, dialog);
	values.one_time = values.one_time.filter((row) => row.item && row.amount);
	if (!values.period_from || !values.period_to) return;
	dialog.preview_number = (dialog.preview_number || 0) + 1;
	const number = dialog.preview_number;
	const result = await frappe.xcall(
		"churchit.cit_payroll.slip_window.preview_pay_slip",
		{ pay_run: frm.doc.name, worker: slip.worker, values },
		"GET",
	);
	// An answer that comes late is about older values.
	if (number === dialog.preview_number) show_result(dialog, result);
}

function show_result(dialog, result) {
	result.asked.forEach((asked, index) => {
		const is_hidden = !asked.is_needed;
		const field = dialog.fields_dict[`asked_${index}`];
		if (Boolean(field.df.hidden) === is_hidden) return;
		// An amount for the usual pay fits no other pay.
		dialog.set_value(`asked_${index}`, null);
		for (const name of [`asked_${index}`, `none_${index}`])
			dialog.set_df_property(name, "hidden", is_hidden);
	});
	dialog.fields_dict.result.$wrapper.html(
		churchit.payroll.get_calculated_result(result),
	);
}

function save_calculated_slip(frm, slip, dialog) {
	const values = get_typed_values(slip, dialog);
	const missing = values.one_time.flatMap((row) => [
		!row.item && __("Item for {0}", [__("row {0}", [row.idx])]),
		!row.amount &&
			__("Amount for {0}", [frappe.utils.escape_html(row.item)]),
	]);
	if (missing.some(Boolean))
		return churchit.payroll.refuse(
			__("Still needed: {0}.", [missing.filter(Boolean).join(", ")]),
		);
	return frappe
		.xcall("churchit.cit_payroll.slip_window.save_pay_slip", {
			pay_run: frm.doc.name,
			worker: slip.worker,
			values,
		})
		.then(() => {
			dialog.hide();
			frm.reload_doc();
		});
}
