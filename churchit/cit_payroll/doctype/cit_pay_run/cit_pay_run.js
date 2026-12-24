// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

// Frappe puts these files in the place of the comments when it loads the form.
// {% include "churchit/cit_payroll/doctype/cit_pay_run/run_tables.js" %}
// {% include "churchit/cit_payroll/doctype/cit_pay_run/run_bars.js" %}
// {% include "churchit/cit_payroll/doctype/cit_pay_run/record_payment.js" %}
// {% include "churchit/cit_payroll/doctype/cit_pay_run/slip_window.js" %}
// {% include "churchit/cit_payroll/doctype/cit_pay_run/calculated_slip.js" %}
// {% include "churchit/cit_payroll/tax_table_window.js" %}

frappe.ui.form.on("Cit Pay Run", {
	setup(frm) {
		// The run cancels these itself, so Cancel asks one question and lists nothing.
		frm.ignore_doctypes_on_cancel_all = [
			"Cit Pay Slip",
			"Cit Expense",
			"Cit Payroll Due Item",
		];
		// A worker's regular pay may have changed on another page, so read the run again on the way back.
		frm.refresh_if_stale_for = 5;
		frm.$wrapper.on("click", "[data-payroll]", ({ currentTarget }) =>
			run_action(frm, currentTarget.dataset),
		);
	},

	onload(frm) {
		if (frm.is_new()) fill_new_run(frm);
	},

	refresh(frm) {
		const view = frm.doc.__onload?.payroll;
		if (frm.is_new()) return show_help(frm, {});
		if (!view) return frm.reload_doc(); // Frappe leaves the view out after a cancel

		show_help(frm, view);

		// The server refuses to submit when the amounts are no longer the ones that this page shows.
		frm.doc.fingerprint = view.fingerprint;
		churchit.payroll.show_bars(frm, view);
		limit_buttons(frm, view);
		show_todo(frm, view);
		show_workers(frm, view);
		show_money(frm, view);
	},

	employer(frm) {
		if (frm.is_new() && frm.doc.employer) fill_new_run(frm);
	},

	payday(frm) {
		if (!frm.is_new()) frm.layout.show_message(); // the bars were about the saved payday
	},
});

// The only employer, and the payday after the last run. A payday that somebody typed stays.
async function fill_new_run(frm) {
	const { employer, payday, amended_from } = frm.doc;
	if (amended_from || (payday && payday !== frm.filled_payday)) return;
	const values = await frappe.xcall(
		"churchit.cit_payroll.slip_window.get_new_run_values",
		{ employer },
		"GET",
	);
	if (!employer) {
		if (values.employer) frm.set_value("employer", values.employer);
		return; // setting the employer fills the payday
	}
	frm.filled_payday = values.payday;
	frm.set_value("payday", values.payday);
}

function show_help(frm, view) {
	const is_typed_here =
		view.calculation === "Record Only" &&
		frm.doc.docstatus === 0 &&
		frm.has_perm("write");
	const employer_help = is_typed_here
		? __(
				"Set to Record Only. You type the amounts, and Churchit adds them up.",
			)
		: "";
	frm.set_df_property("employer", "description", employer_help);

	const previous = view.previous_payday;
	const is_other_year = previous?.slice(0, 4) !== frm.doc.payday?.slice(0, 4);
	const payday_help = previous
		? __("The run before this one was on {0}.", [
				churchit.payroll.format_day(
					previous,
					is_other_year ? { year: "numeric" } : {},
				),
			])
		: "";
	frm.set_df_property("payday", "description", payday_help);
}

function limit_buttons(frm, view) {
	const { docstatus } = frm.doc;
	if (docstatus === 0 && !view.can_submit && !frm.is_dirty())
		frm.page.clear_primary_action();
	if (docstatus === 1 && !view.can_cancel) frm.page.clear_secondary_action();
}

function show_todo(frm, view) {
	if (frm.doc.docstatus !== 1) return;
	const can_record = frm.has_perm("write");
	const text = view.due_items.some((item) => item.docstatus === 0)
		? __(
				"Churchit sends no money. Pay from your bank or on the official website, then click Record Payment.",
			)
		: __("Churchit sends no money. Pay from your bank.");
	const note = can_record ? `<p class="text-muted">${text}</p>` : "";
	const table = churchit.payroll.get_todo_table(frm, view, {
		print: frappe.model.can_print("Cit Pay Slip"),
		record: can_record,
	});
	frm.get_field("todo_list").$wrapper.html(note + table);
}

function show_workers(frm, view) {
	const text = get_workers_note(frm, view);
	const note = text ? `<p class="text-muted">${text}</p>` : "";
	const table = view.workers.length
		? churchit.payroll.get_workers_table(view)
		: "";
	const others = frm.has_perm("write") ? get_not_listed(view) : "";
	frm.get_field("workers").$wrapper.html(`${note}${table}${others}`);
}

function get_workers_note(frm, view) {
	const { docstatus } = frm.doc;
	const can_write = frm.has_perm("write");
	if (docstatus === 0 && view.calculation === "Calculate")
		return can_write && view.workers.length
			? __(
					"Click a name to type one-time pay, or to see how the amounts were worked out.",
				)
			: "";
	if (docstatus === 0)
		return can_write && view.workers.length
			? __(
					"Click a name to type the amounts from your payroll company or accountant.",
				)
			: "";
	if (docstatus === 2) return "";
	if (!can_write) return __("These amounts are final.");
	if (frm.doc.run_type === "Opening")
		return __(
			"These amounts are final. If something is wrong, cancel this run and amend it.",
		);
	return view.can_cancel
		? __(
				"These amounts are final. Before anyone is paid, you can cancel the run. After that, put the difference in the next run.",
			)
		: __(
				"These amounts are final. If something is wrong, correct it in the next run.",
			);
}

function get_not_listed(view) {
	if (!view.not_listed.length) return "";
	const title = __("Not on this run:");
	const names = view.not_listed.map((other) => {
		const name = churchit.payroll.link_button(
			"add_worker",
			other.worker,
			other.worker_name,
			__("Add {0} to this pay run", [other.worker_name]),
		);
		const frequency = __(other.pay_frequency);
		return `<span>${name} <small>(${frequency})</small></span>`;
	});
	return `<p class="payroll-others text-muted">${title} ${names.join(", ")}</p>`;
}

function show_money(frm, view) {
	const owed = frm.doc.docstatus === 0 ? get_owed(view) : "";
	frm.get_field("money").$wrapper.html(
		`<div class="payroll-money">${get_funds(frm, view)}${owed}</div>${get_foot(view)}`,
	);
}

// The tax table that the amounts come from, and what Churchit is not.
function get_foot(view) {
	if (view.calculation !== "Calculate") return "";
	const table = view.tax_table
		? __("Tax rates: {0}.", [
				`<a class="payroll-link" href="${frappe.utils.get_form_link("Cit Tax Table", view.tax_table.name)}">${frappe.utils.escape_html(view.tax_table.title)}</a>`,
			])
		: "";
	const note = __(
		"Churchit does not give tax or legal advice. Please confirm the legal requirements for your church.",
	);
	return `<p class="payroll-foot text-muted small">${table} ${note}</p>`;
}

function get_funds(frm, view) {
	if (!view.expenses.length) return "";
	const note = frm.doc.docstatus
		? ""
		: __("One Expense for each row, with no names in it.");
	return get_part(
		get_funds_title(frm.doc, view.cost),
		note,
		churchit.payroll.get_funds_table(view),
	);
}

// A Correction run counts on an earlier payday, but its money moves on the day it is submitted.
function get_funds_title({ docstatus, run_type }, cost) {
	if (cost < 0) return __("Back into the Funds");
	const is_correction = run_type === "Correction";
	if (docstatus)
		return is_correction
			? __("Left the Funds")
			: __("Left the Funds on Payday");
	return is_correction
		? __("Leaves the Funds Today")
		: __("Leaves the Funds on Payday");
}

function get_part(title, note, html) {
	const text = note ? `<p class="text-muted">${note}</p>` : "";
	return `<div><h4>${title}</h4>${text}${html}</div>`;
}

function get_owed(view) {
	const text = view.already_paid
		? __(
				"{0} is not listed, because its lines have no Owed To. That is right only if your payroll company already took it.",
				[churchit.payroll.money(view.already_paid)],
			)
		: "";
	if (!view.owed.length)
		return text && get_part(__("Money Owed"), "", `<p>${text}</p>`);

	const note = __("It goes on the {0} list when you submit.", [
		churchit.payroll.due_list_link(),
	]);
	const days = [...new Set(view.owed.flatMap((row) => row.paydays))].sort();
	const paydays = churchit.payroll.format_paydays(
		days.map((payday) => ({ payday })),
	);
	const total_note = days.length
		? __("Total Due includes {0}.", [paydays])
		: "";
	const table = churchit.payroll.get_owed_table(view);
	return get_part(
		__("Money Owed"),
		`${note} ${total_note}`,
		`${table}<p>${text}</p>`,
	);
}

const ACTIONS = {
	open_slip: (frm, worker) => churchit.payroll.open_slip(frm, worker),
	mark_as_checked: (frm, worker) =>
		change_draft(frm, "mark_as_checked", worker),
	add_worker: (frm, worker) => ask_to_add(frm, worker),
	open_page: (_frm, route) => frappe.set_route(route),
	make_tax_table: (frm) =>
		churchit.payroll.make_tax_table(
			frm.doc.__onload.payroll.country,
			Number(frm.doc.payday.slice(0, 4)),
			() => frm.reload_doc(),
		),
	print_slips: (frm) =>
		churchit.payroll.print_slips(
			frm,
			get_paid_workers(frm).map((row) => row.slip),
		),
	type_check_numbers: (frm) => type_check_numbers(frm),
	set_due_date: (frm, name) => set_due_date(frm, get_due_item(frm, name)),
	record_payment: (frm, name) =>
		churchit.payroll.record_as_done(get_due_item(frm, name), () =>
			frm.reload_doc(),
		),
};

function run_action(frm, { payroll, name }) {
	if (frm.is_dirty()) {
		frappe.msgprint(__("Save the pay run first."));
		return;
	}
	ACTIONS[payroll](frm, name);
}

function change_draft(frm, method, worker) {
	return frappe
		.xcall(`churchit.cit_payroll.slip_window.${method}`, {
			pay_run: frm.doc.name,
			worker,
		})
		.then(() => frm.reload_doc());
}

function ask_to_add(frm, worker) {
	const { worker_name } = frm.doc.__onload.payroll.not_listed.find(
		(row) => row.worker === worker,
	);
	frappe.confirm(
		__("Add {0} to this pay run?", [frappe.utils.escape_html(worker_name)]),
		() => change_draft(frm, "add_worker", worker),
	);
}

function get_paid_workers(frm) {
	return frm.doc.__onload.payroll.workers.filter(churchit.payroll.has_lines);
}

function get_due_item(frm, name) {
	return frm.doc.__onload.payroll.due_items.find(
		(item) => item.name === name,
	);
}

function type_check_numbers(frm) {
	const slips = get_paid_workers(frm);
	churchit.payroll.ask(
		__("Check Numbers"),
		slips.map((row) => ({
			fieldtype: "Data",
			fieldname: row.slip,
			label: frappe.utils.escape_html(row.worker_name),
			default: row.check_number,
		})),
		__("Save"),
		(values) =>
			frappe
				.xcall("churchit.cit_payroll.slip_window.set_check_numbers", {
					pay_run: frm.doc.name,
					// An emptied box is not in *values*, and its number has to go.
					numbers: Object.fromEntries(
						slips.map(({ slip }) => [slip, values[slip] || ""]),
					),
				})
				.then(() => frm.reload_doc()),
	);
}

function set_due_date(frm, item) {
	churchit.payroll.ask(
		churchit.payroll.get_item_title(item),
		[
			{
				fieldtype: "Date",
				fieldname: "due_date",
				label: __("Due Date"),
				description: __(
					"You find it in the letter or on the website of whoever gets the money.",
				),
				reqd: 1,
			},
		],
		__("Save"),
		({ due_date }) =>
			frappe
				.xcall(
					"churchit.cit_payroll.doctype.cit_payroll_due_item.cit_payroll_due_item.set_due_date",
					{
						due_item: item.name,
						together: churchit.payroll.get_names_together(item),
						due_date,
					},
				)
				.then(() => frm.reload_doc()),
	);
}
