// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

// The window of one worker's pay slip: with boxes to type in on a draft, and without them for a final run or
// for someone who may only read. A *slip* is what `slip_window.get_pay_slip` gives.
frappe.provide("churchit.payroll");

const SLIP_WINDOW = "churchit.cit_payroll.slip_window";

churchit.payroll.open_slip = (frm, worker) =>
	frappe
		.xcall(
			`${SLIP_WINDOW}.get_pay_slip`,
			{ pay_run: frm.doc.name, worker },
			"GET",
		)
		.then((slip) => {
			if (!slip.can_edit) return show_slip(frm, slip);
			return slip.is_calculated
				? churchit.payroll.edit_calculated_slip(frm, slip)
				: edit_slip(frm, slip);
		});

churchit.payroll.print_slips = (frm, names) => {
	const query = new URLSearchParams({
		doctype: "Cit Pay Slip",
		name: JSON.stringify(names),
		format: "Pay Slip",
		pdf_generator: frm.doc.__onload.payroll.pdf_generator || "",
	});
	window.open(
		`/api/method/frappe.utils.print_format.download_multi_pdf?${query}`,
	);
};

function edit_slip(frm, slip) {
	const dialog = new frappe.ui.Dialog({
		title: frappe.utils.escape_html(slip.worker_name),
		size: "large",
		static: true, // a click beside the window would lose what was typed
		fields: get_slip_fields(slip, () => show_figures(dialog)),
		primary_action_label: __("Save Pay Slip"),
		primary_action: (values) => save_slip(frm, slip, dialog, values),
		secondary_action_label: __("Cancel"),
		secondary_action: () => dialog.hide(),
		on_page_show() {
			if (!slip.lines.length)
				dialog.fields_dict.lines.grid.set_focus_on_row(0);
		},
	});
	dialog.$wrapper.addClass("payroll-slip");
	dialog.fields_dict.about.$wrapper.html(churchit.payroll.get_about(slip));
	const note = __(
		"In Owed To, type who you still have to pay. Blank means your payroll company already paid it.",
	);
	dialog.fields_dict.owed_to_note.$wrapper.html(
		`<p class="text-muted small">${note}</p>`,
	);
	follow_typing(dialog);
	dialog.show();
}

function show_slip(frm, slip) {
	const dialog = new frappe.ui.Dialog({
		title: frappe.utils.escape_html(slip.worker_name),
		size: "large",
		fields: ["about", "lines", "figures"].map((fieldname) => ({
			fieldtype: "HTML",
			fieldname,
		})),
		secondary_action_label: __("Close"),
		secondary_action: () => dialog.hide(),
	});
	dialog.fields_dict.about.$wrapper.html(churchit.payroll.get_about(slip));
	dialog.fields_dict.lines.$wrapper.html(
		slip.is_calculated
			? churchit.payroll.get_calculated_result(slip)
			: churchit.payroll.get_lines_table(slip),
	);
	dialog.fields_dict.figures.$wrapper.html(
		slip.is_calculated ? "" : get_figures(slip),
	);
	const can_print =
		frm.doc.docstatus === 1 &&
		slip.lines.length &&
		frappe.model.can_print("Cit Pay Slip");
	if (can_print)
		dialog.add_custom_action(__("Print Pay Slip"), () =>
			churchit.payroll.print_slips(frm, [slip.slip]),
		);
	dialog.show();
}

churchit.payroll.get_about = (slip) => {
	const values = [
		churchit.payroll.format_period(slip.period_from, slip.period_to),
		churchit.payroll.format_long_date(slip.payday),
	];
	const about = {
		Weekly: __("Paid weekly, for {0}. Payday: {1}.", values),
		"Every Other Week": __(
			"Paid every other week, for {0}. Payday: {1}.",
			values,
		),
		"Twice a Month": __(
			"Paid twice a month, for {0}. Payday: {1}.",
			values,
		),
		Monthly: __("Paid monthly, for {0}. Payday: {1}.", values),
	}[slip.pay_frequency];
	const route = frappe.utils.get_form_link("Cit Payroll Worker", slip.worker);
	const link = __("Open Worker");
	const kind = slip.kind_of_worker
		? `${frappe.utils.escape_html(slip.kind_of_worker)}. `
		: "";
	return `<p class="text-muted">${kind}${about} <a class="payroll-link" href="${route}" target="_blank">${link}</a></p>`;
};

function get_slip_fields(slip, onchange) {
	const has_regular_pay = "eval:!doc.no_regular_pay";
	const fields = [
		{ fieldtype: "HTML", fieldname: "about" },
		{ fieldtype: "Section Break", hide_border: 1 },
		churchit.payroll.get_date_field(
			"period_from",
			__("Pay Period From"),
			slip,
		),
		{ fieldtype: "Column Break" },
		churchit.payroll.get_date_field("period_to", __("Pay Period To"), slip),
		{
			fieldtype: "Section Break",
			hide_border: 1,
			depends_on: has_regular_pay,
		},
		get_grid_field(slip, onchange),
		{ fieldtype: "HTML", fieldname: "owed_to_note" },
	];
	if (slip.can_keep_lines)
		fields.push({
			fieldtype: "Check",
			fieldname: "use_every_payday",
			label: __("Use These Lines on Every Payday"),
			description: __(
				"For pay that stays the same. They are kept on the worker. Untick it for an amount that comes only once.",
			),
			default: slip.use_every_payday ? 1 : 0,
		});
	fields.push(
		{ fieldtype: "Section Break", hide_border: 1 },
		{
			fieldtype: "Check",
			fieldname: "no_regular_pay",
			label: __("No Regular Pay This Time"),
			description: __("No hours worked, or unpaid leave."),
			default: slip.no_regular_pay,
		},
		{
			fieldtype: "HTML",
			fieldname: "figures",
			depends_on: has_regular_pay,
		},
	);
	return fields;
}

churchit.payroll.get_date_field = (fieldname, label, slip) => {
	return {
		fieldtype: "Date",
		fieldname,
		label,
		default: slip[fieldname],
		reqd: 1,
	};
};

function get_grid_field(slip, onchange) {
	const column = (fieldtype, fieldname, label, columns, more) => ({
		fieldtype,
		fieldname,
		label,
		columns,
		in_list_view: 1,
		...more,
	});
	const names = Object.keys(slip.items);
	return {
		fieldtype: "Table",
		fieldname: "lines",
		in_place_edit: true,
		description: __(
			"Type each line of pay, tax and deduction on your report, but not its totals.",
		),
		data: slip.lines.length ? slip.lines : [{}],
		fields: [
			names.length
				? column("Autocomplete", "item", __("Item"), 4, {
						options: names,
					})
				: column("Data", "item", __("Item"), 4, {
						placeholder: __("As on your report"),
					}),
			column("Currency", "amount", __("Amount"), 2, { onchange }),
			column("Select", "kind", __("Kind"), 3, {
				options: [
					"",
					"Pay",
					"Withheld",
					"Church's Share",
					"Shown Only",
				],
			}),
			column("Data", "owed_to", __("Owed To"), 3),
		],
	};
}

// The grid takes a value when its box is left. This takes it with each key, so that the figures follow the typing.
function follow_typing(dialog) {
	const $grid = dialog.fields_dict.lines.$wrapper;
	$grid.on("input", ".grid-body [data-fieldname]", ({ target }) => {
		const { doc } = $(target).closest(".grid-row").data("grid_row");
		const { fieldname } = target.dataset;
		if (fieldname)
			doc[fieldname] =
				fieldname === "amount" ? flt(target.value) : target.value;
		show_figures(dialog);
	});
	$grid.on("change", () => show_figures(dialog));
	$grid[0].addEventListener(
		"keydown",
		(event) => let_tab_leave(event, dialog),
		true, // before the grid's own handler on the box
	);
	show_figures(dialog);
}

// Tab leaves the grid from an empty last row, where Frappe would add one more row each time.
function let_tab_leave(event, dialog) {
	if (event.key !== "Tab" || event.shiftKey) return;
	if (event.target.dataset.fieldname !== "owed_to") return;
	const { doc } = $(event.target).closest(".grid-row").data("grid_row");
	const is_last = doc.idx === dialog.get_value("lines").length;
	if (is_last && !is_typed(doc)) event.stopPropagation();
}

function is_typed(line) {
	return Boolean(
		line.item?.trim() || line.amount || line.kind || line.owed_to?.trim(),
	);
}

function show_figures(dialog) {
	const lines = dialog.get_value("lines");
	const add_up = (kind) =>
		lines
			.filter((line) => line.kind === kind)
			.reduce((sum, line) => sum + flt(line.amount), 0);
	const gross_pay = add_up("Pay");
	const withheld = add_up("Withheld");
	dialog.fields_dict.figures.$wrapper.html(
		get_figures({
			gross_pay,
			withheld,
			take_home_pay: gross_pay - withheld,
			church_share: add_up("Church's Share"),
		}),
	);
}

function get_figures(sums) {
	const make_figure = ([label, amount, note = ""]) => {
		const text = churchit.payroll.amount_or_none(amount);
		return `<div><div>${label}</div><b>${text}</b><small>${note}</small></div>`;
	};
	const figures = [
		[__("Pay"), sums.gross_pay],
		[__("Withheld"), sums.withheld],
		[
			__("Take-Home Pay"),
			sums.take_home_pay,
			__("The same as the net pay on your report"),
		],
		[__("Church's Share"), sums.church_share, __("Paid on top")],
	];
	return `<div class="payroll-figures">${figures.map(make_figure).join("")}</div>`;
}

churchit.payroll.get_lines_table = (slip) => {
	if (!slip.lines.length) {
		const text = slip.no_regular_pay
			? __("No regular pay")
			: __("Not typed yet");
		return `<p>${text}</p>`;
	}
	return churchit.payroll.make_table({
		head: [__("Item"), __("Amount"), __("Kind"), __("Owed To")],
		rows: slip.lines.map((line) => [
			get_item_cell(line),
			churchit.payroll.money(line.amount),
			__(line.kind),
			frappe.utils.escape_html(line.owed_to),
		]),
		amounts: [1],
	});
};

function get_item_cell(line) {
	const approved = line.approved_on
		? __("Approved {0}", [frappe.datetime.str_to_user(line.approved_on)])
		: "";
	const hours = line.hours
		? __("{0} hours at {1}", [
				frappe.format(
					line.hours,
					{ fieldtype: "Float" },
					{ inline: true },
				),
				churchit.payroll.money(line.rate),
			])
		: "";
	const note = [
		hours,
		line.note && frappe.utils.escape_html(line.note),
		approved,
	]
		.filter(Boolean)
		.join(", ");
	const item = frappe.utils.escape_html(line.item);
	return note ? `${item}<small>${note}</small>` : item;
}

function save_slip(frm, slip, dialog, values) {
	const lines = values.no_regular_pay ? [] : values.lines.filter(is_typed);
	const missing = get_missing(lines);
	if (missing.length)
		return churchit.payroll.refuse(
			__("Still needed: {0}.", [missing.join(", ")]),
		);
	if (!lines.length && !values.no_regular_pay)
		return churchit.payroll.refuse(
			__("Type at least one line, or tick No Regular Pay This Time."),
		);
	return frappe
		.xcall(`${SLIP_WINDOW}.save_pay_slip`, {
			pay_run: frm.doc.name,
			worker: slip.worker,
			values: { ...values, lines, version: slip.version },
		})
		.then(() => {
			dialog.hide();
			frm.reload_doc();
		});
}

churchit.payroll.refuse = (message) => {
	frappe.msgprint({ message, indicator: "orange" });
};

// What the typed *lines* lack, such as "Kind for State Tax".
function get_missing(lines) {
	return lines.flatMap((line) => {
		const item = line.item?.trim();
		const name = item
			? frappe.utils.escape_html(item)
			: __("row {0}", [line.idx]);
		return [
			!item && __("Item for {0}", [name]),
			!line.amount && __("Amount for {0}", [name]),
			!line.kind && __("Kind for {0}", [name]),
		].filter(Boolean);
	});
}
