// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

// Frappe puts this file in the place of the comment when it loads the list.
// {% include "churchit/cit_payroll/doctype/cit_pay_run/run_tables.js" %}

// Add Worker on the Workers list, for an employer whose US tax Churchit works out. One window asks for the worker and
// for their tax answers. Another employer gets the full form.
frappe.provide("churchit.payroll");

const WORKER = "Cit Payroll Worker";
const TAX_ANSWERS = "Cit US Tax Answers";
const ADD_WORKER = "churchit.cit_payroll_us.add_worker";
const WORKER_FORM =
	"churchit.cit_payroll.doctype.cit_payroll_worker.cit_payroll_worker";

frappe.listview_settings[WORKER].primary_action = async () => {
	const employers = await frappe.db.get_list("Cit Payroll Employer", {
		fields: ["name", "legal_name", "country", "calculation"],
		limit: 0,
	});
	const calculated = employers.filter(is_calculated);
	if (!calculated.length) return frappe.new_doc(WORKER);
	await Promise.all([
		frappe.model.with_doctype(WORKER),
		frappe.model.with_doctype(TAX_ANSWERS),
	]);
	const items = await frappe.xcall(
		`${WORKER_FORM}.get_pay_items`,
		{ employer: calculated[0].name },
		"GET",
	);
	open_window(employers, calculated[0].name, Object.keys(items));
};

const is_calculated = (employer) =>
	employer.country === "United States" &&
	employer.calculation === "Calculate";

function open_window(employers, employer, items) {
	const dialog = new frappe.ui.Dialog({
		title: __("Add a Worker"),
		size: "large",
		static: true, // a click beside the window would lose what was typed
		fields: get_fields(employers, items),
		primary_action_label: __("Add Worker"),
		primary_action: () => save_worker(dialog),
		secondary_action_label: __("Cancel"),
		secondary_action: () => dialog.hide(),
	});
	const preview = frappe.utils.debounce(() => show_preview(dialog), 300);
	dialog.$wrapper.on("input change", ".modal-body", preview);
	dialog.$wrapper.on("click", ".grid-remove-rows", preview);
	dialog.set_value("employer", employer);
	dialog.fields_dict.employer.df.onchange = () => {
		const chosen = employers.find(
			({ name }) => name === dialog.get_value("employer"),
		);
		if (!chosen || is_calculated(chosen)) return;
		dialog.hide();
		frappe.new_doc(WORKER, { employer: chosen.name });
	};
	dialog.show();
}

// The questions of the two doctypes, in the order in which somebody has the papers at hand.
function get_fields(employers, items) {
	const worker = (name, more) => copy_field(WORKER, name, more);
	const answer = (name, more) => copy_field(TAX_ANSWERS, name, more);
	const column = { fieldtype: "Column Break" };
	return [
		{
			fieldtype: "HTML",
			fieldname: "verse",
			options: `<p class="text-muted"><i>"The labourer is worthy of his reward."</i> (1 Timothy 5:18, KJV)</p>`,
		},
		{ fieldtype: "Section Break", hide_border: 1 },
		worker("employer", {
			hidden: employers.length === 1,
			only_select: 1,
		}),
		get_person_field(),
		worker("legal_name"),
		worker("start_date"),
		column,
		answer("kind", {
			description: __(
				"Guest speakers and contractors don't go here. Pay them with an Expense.",
			),
		}),
		worker("tax_id_ending"),
		worker("pay_frequency"),
		{
			fieldtype: "Section Break",
			label: __("Minister for Tax Purposes"),
			depends_on: "eval:doc.kind === 'Pastor or Other Minister'",
			description: `${__("Ordained, licensed or commissioned, and doing a minister's work. If not, choose Other Staff.")}
				<a href="https://www.irs.gov/publications/p517" target="_blank" rel="noopener">${__("IRS Publication 517")}</a>`,
		},
		answer("decided_by"),
		column,
		answer("decided_on"),
		{
			fieldtype: "Section Break",
			label: __("Regular Pay"),
			description: __(
				"Housing stays out of taxable pay only if the church approved it before the payday.",
			),
		},
		get_pay_field(items),
		...copy_part("tax_section", "w4_section"),
		...copy_part("w4_section"),
		{ fieldtype: "Section Break" },
		answer("is_rare_case"),
		{ ...worker("section_break_2"), collapsible: 1 },
		...copy_part("section_break_2", null, WORKER).slice(1),
		{ fieldtype: "Section Break", label: __("Each Payday") },
		{ fieldtype: "HTML", fieldname: "result" },
	];
}

function copy_field(doctype, name, more = {}) {
	const field = frappe.meta.get_docfield(doctype, name);
	const kept = [
		"fieldname",
		"fieldtype",
		"label",
		"options",
		"description",
		"default",
		"reqd",
		"non_negative",
		"collapsible",
		"collapsible_depends_on",
		"depends_on",
		"mandatory_depends_on",
	];
	const copy = Object.fromEntries(kept.map((key) => [key, field[key]]));
	return { ...copy, ...more };
}

// The fields of *doctype* from the section *first* up to the section *end*, or to the last one.
function copy_part(first, end = null, doctype = TAX_ANSWERS) {
	const names = frappe.get_meta(doctype).fields.map((df) => df.fieldname);
	const last = end ? names.indexOf(end) : names.length;
	return names
		.slice(names.indexOf(first), last)
		.map((name) => copy_field(doctype, name));
}

function get_person_field() {
	return {
		fieldtype: "Link",
		fieldname: "person",
		label: __("Copy from a Person"),
		options: "Cit Person",
		description: __("Copies the name and address once."),
		hidden: !frappe.model.can_read("Cit Person"),
		async onchange() {
			const person = this.get_value();
			if (!person || person === this.copied) return;
			this.copied = person;
			const values = await frappe.xcall(
				`${WORKER_FORM}.get_name_and_address`,
				{ person },
				"GET",
			);
			this.layout.set_values(values);
		},
	};
}

function get_pay_field(items) {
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
		fieldname: "regular_pay",
		in_place_edit: true,
		data: [{ item: "Ministry Pay" }, { item: "Housing Allowance" }],
		fields: [
			column("Select", "item", __("Item"), 3, {
				options: ["", ...items],
			}),
			column("Currency", "amount", __("Each Payday"), 2),
			column("Data", "owed_to", __("Owed To"), 3),
			column("Date", "approved_on", __("Approved On"), 2),
		],
	};
}

// What the window holds. Rows without an amount are the ones that it opened with.
function get_window_values(dialog) {
	const values = dialog.get_values(true) || {};
	const rows = dialog.get_value("regular_pay") || [];
	return {
		...values,
		regular_pay: rows.filter((row) => row.item && row.amount),
	};
}

async function show_preview(dialog) {
	const values = get_window_values(dialog);
	const is_ready = values.kind && values.start_date && values.pay_frequency;
	if (!is_ready || !values.regular_pay.length) return show_result(dialog, {});
	// The amounts need none of these, and an address of a page ends up in logs.
	for (const name of ["legal_name", "tax_id_ending", "person", "decided_by"])
		delete values[name];
	for (const name of Object.keys(values))
		if (/^(address_line|city|postal)/.test(name)) delete values[name];
	dialog.preview_number = (dialog.preview_number || 0) + 1;
	const number = dialog.preview_number;
	const result = await frappe.xcall(
		`${ADD_WORKER}.preview_worker`,
		{ values },
		"GET",
	);
	// An answer that comes late is about older values.
	if (number === dialog.preview_number) show_result(dialog, result);
}

function show_result(dialog, result) {
	dialog.fields_dict.result.$wrapper.html(get_result(result));
}

function get_result(result) {
	const { amount_or_none } = churchit.payroll;
	const escape = frappe.utils.escape_html;
	const make_list = (lines) =>
		`<ul>${lines.map((line) => `<li>${escape(line)}</li>`).join("")}</ul>`;
	if (result.note) return `<p class="text-muted">${escape(result.note)}</p>`;
	if (!result.withheld_columns) {
		const text = __(
			"Fill in the pay and the taxes to see what the worker takes home.",
		);
		return `<p class="text-muted">${text}</p>`;
	}
	const columns = [
		__("Pay"),
		...result.withheld_columns,
		__("Other Withheld"),
		__("Take-Home Pay"),
	];
	const amounts = [
		result.gross_pay,
		...result.withheld_parts,
		result.take_home_pay,
	];
	const missing = result.problems.length
		? `<p>${__("Before the first pay run:")}</p>${make_list(result.problems)}`
		: "";
	const boxes = columns.map(
		(label, index) =>
			`<div><small class="text-muted">${escape(label)}</small><br><b>${amount_or_none(amounts[index])}</b></div>`,
	);
	return `<div style="display: flex; flex-wrap: wrap; gap: 15px 25px; margin-bottom: 15px">${boxes.join("")}</div>${missing}${make_list(result.reasons)}`;
}

function save_worker(dialog) {
	if (!dialog.get_values()) return;
	const values = get_window_values(dialog);
	return frappe
		.xcall(`${ADD_WORKER}.add_worker`, { values })
		.then(({ report_by }) => {
			dialog.hide();
			const added = __("{0} is added.", [
				frappe.utils.escape_html(values.legal_name),
			]);
			const report = report_by
				? __(
						"A new hire report is on the Payments and Forms list, due by {0}.",
						[churchit.payroll.format_day(report_by)],
					)
				: "";
			frappe.show_alert(
				{ message: `${added} ${report}`, indicator: "green" },
				report ? 10 : 5,
			);
			cur_list?.refresh();
		});
}
