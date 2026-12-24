// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

// The tables of the Pay Run form, as HTML. A *view* is what `run_view.get_run_view` gives the form.
frappe.provide("churchit.payroll");

churchit.payroll.money = (amount) =>
	frappe.format(amount, { fieldtype: "Currency" }, { inline: true });

churchit.payroll.amount_or_none = (amount) =>
	amount ? churchit.payroll.money(amount) : __("None");

// "January 10", with *more* also the weekday or the year. Gregorian in every language, as in Frappe's fields.
// Chrome has no month names in Bosnian and Uzbek ("M01 10"), so the date is in numbers there.
churchit.payroll.format_day = (date, more = {}) => {
	const text = new Intl.DateTimeFormat(frappe.boot.lang, {
		calendar: "gregory",
		month: "long",
		day: "numeric",
		...more,
	}).format(frappe.datetime.str_to_obj(date));
	return /M\d/.test(text) ? frappe.datetime.str_to_user(date) : text;
};

churchit.payroll.format_long_day = (date) =>
	churchit.payroll.format_day(date, { weekday: "long" });

churchit.payroll.format_long_date = (date) =>
	churchit.payroll.format_day(date, { weekday: "long", year: "numeric" });

// "January 10 to 24", or "January 30 to February 5". Only English can leave out the second month.
churchit.payroll.format_period = (start, end) => {
	const is_short =
		frappe.boot.lang === "en" && start.slice(0, 7) === end.slice(0, 7);
	const last = is_short
		? frappe.datetime.str_to_obj(end).getDate()
		: churchit.payroll.format_day(end);
	return __("{0} to {1}", [churchit.payroll.format_day(start), last]);
};

churchit.payroll.has_lines = (row) =>
	["every_payday", "this_payday"].includes(row.lines_from);

// A button that looks like a link. The form runs *action* for *name* when somebody clicks it.
churchit.payroll.link_button = (action, name, text, label = text) => `<button
	type="button" class="payroll-link" data-payroll="${action}"
	data-name="${frappe.utils.escape_html(name)}"
	aria-label="${frappe.utils.escape_html(label)}">${frappe.utils.escape_html(text)}</button>`;

churchit.payroll.action_button = (action, name, text, label = text) =>
	frappe.ui.button.html({
		label: text,
		attrs: {
			"data-payroll": action,
			"data-name": name,
			"aria-label": label,
		},
	});

churchit.payroll.due_list_link = () => {
	const label = __("Payments and Forms");
	return `<a class="payroll-link" href="/desk/cit-payroll-due-item">${label}</a>`;
};

// A table from cells that are HTML. The first cell names its row. *amounts* are the columns with money.
churchit.payroll.make_table = ({ head, rows, total, amounts, css = "" }) => {
	const make_cell = (html, column, tag, scope = "") => {
		const side = amounts.includes(column) ? "text-right" : "";
		return `<${tag} ${scope} class="${side}">${html}</${tag}>`;
	};
	const make_head = (html, column) =>
		make_cell(html, column, "th", 'scope="col"');
	const make_body = (html, column) =>
		column
			? make_cell(html, column, "td")
			: make_cell(html, column, "th", 'scope="row"');
	const make_rows = (each, make) =>
		each.map((cells) => `<tr>${cells.map(make).join("")}</tr>`).join("");
	return `<div class="payroll-table-box"><table class="payroll-table ${css}">
		<thead>${make_rows([head], make_head)}</thead>
		<tbody>${make_rows(rows, make_body)}</tbody>
		<tfoot>${make_rows(total ? [total] : [], make_body)}</tfoot>
	</table></div>`;
};

churchit.payroll.get_workers_table = (view) =>
	view.withheld_columns.length
		? get_calculated_workers(view)
		: get_typed_workers(view);

function get_worker_cell(row) {
	const period = churchit.payroll.format_period(
		row.period_from,
		row.period_to,
	);
	const kind = row.kind_of_worker
		? `${frappe.utils.escape_html(row.kind_of_worker)}, `
		: "";
	return (
		churchit.payroll.link_button("open_slip", row.worker, row.worker_name) +
		`<small>${kind}${period}</small>`
	);
}

function get_check_note(row) {
	const text = row.check_number
		? __("check {0}", [frappe.utils.escape_html(row.check_number)])
		: "";
	return `<small>${text}</small>`;
}

// For an employer whose tax Churchit works out: what is withheld, in the columns that the country's rules name.
function get_calculated_workers(view) {
	const { amount_or_none, has_lines } = churchit.payroll;
	const make_row = (row) => {
		if (!has_lines(row)) {
			const text =
				row.lines_from === "skipped"
					? __("No regular pay")
					: __("Not typed yet");
			return [
				get_worker_cell(row),
				text,
				...row.withheld_parts.map(() => ""),
				"",
			];
		}
		return [
			get_worker_cell(row),
			amount_or_none(row.gross_pay),
			...row.withheld_parts.map(amount_or_none),
			amount_or_none(row.take_home_pay) + get_check_note(row),
		];
	};
	const columns = [
		__("Pay"),
		...view.withheld_columns,
		__("Other Withheld"),
		__("Take-Home Pay"),
	];
	const totals = [
		view.totals.gross_pay,
		...view.withheld_totals,
		view.totals.take_home_pay,
	];
	return churchit.payroll.make_table({
		head: [__("Worker"), ...columns],
		rows: view.workers.map(make_row),
		total: [__("Total"), ...totals.map(amount_or_none)],
		amounts: columns.map((_label, index) => index + 1),
		css: "payroll-workers",
	});
}

function get_typed_workers(view) {
	const { amount_or_none, has_lines } = churchit.payroll;
	const sources = {
		every_payday: __("Every payday"),
		this_payday: __("This payday only"),
		not_typed: __("Not typed yet"),
		skipped: __("No regular pay"),
	};
	const make_row = (row) => {
		const amount = (value) => (has_lines(row) ? amount_or_none(value) : "");
		return [
			get_worker_cell(row),
			amount(row.gross_pay),
			amount(row.withheld),
			amount(row.take_home_pay) + get_check_note(row),
			amount(row.church_share),
			sources[row.lines_from],
		];
	};
	const { gross_pay, withheld, take_home_pay, church_share } = view.totals;
	return churchit.payroll.make_table({
		head: [
			__("Worker"),
			__("Pay"),
			__("Withheld"),
			__("Take-Home Pay"),
			__("Church's Share"),
			__("Lines"),
		],
		rows: view.workers.map(make_row),
		total: [
			__("Total"),
			...[gross_pay, withheld, take_home_pay, church_share].map(
				amount_or_none,
			),
			"",
		],
		amounts: [1, 2, 3, 4],
		css: "payroll-workers",
	});
}

churchit.payroll.get_funds_table = (view) =>
	churchit.payroll.make_table({
		head: [__("Expense Type"), __("Fund"), __("Amount")],
		rows: view.expenses.map((row) => [
			frappe.utils.escape_html(row.expense_type),
			frappe.utils.escape_html(row.fund),
			churchit.payroll.money(row.amount),
		]),
		total: [__("Total"), "", churchit.payroll.money(view.cost)],
		amounts: [2],
	});

churchit.payroll.get_owed_table = (view) => {
	const { make_table, money, format_long_day } = churchit.payroll;
	const escape = frappe.utils.escape_html;
	if (!view.withheld_columns.length)
		return make_table({
			head: [__("Owed To"), __("Amount")],
			rows: view.owed.map((row) => [
				escape(row.owed_to),
				money(row.amount),
			]),
			amounts: [1],
		});
	return make_table({
		head: [__("Owed To"), __("This Run"), __("Total Due"), __("Due Date")],
		rows: view.owed.map((row) => [
			escape(row.owed_to),
			money(row.amount),
			money(row.total_due),
			row.due_date ? format_long_day(row.due_date) : __("No date yet"),
		]),
		amounts: [1, 2],
	});
};

// What is left to do for a submitted run. *may* says which buttons its reader gets.
churchit.payroll.get_todo_table = (frm, view, may) => {
	const actions = __("Actions");
	return churchit.payroll.make_table({
		head: [
			__("To Do"),
			__("Amount"),
			__("Due Date"),
			`<span class="sr-only">${actions}</span>`,
		],
		rows: [
			...get_worker_rows(frm, view, may),
			...view.due_items.map((item) => get_due_item_row(item, may)),
		],
		amounts: [1],
		css: "payroll-todo",
	});
};

// What to pay the workers and what to get back from them. A Correction can hold both. The first row has the buttons.
function get_worker_rows(frm, view, may) {
	const { action_button, money } = churchit.payroll;
	const note = __("Skip this if your payroll company pays them.");
	const day =
		frm.doc.run_type === "Correction" ? "" : get_due_text(frm.doc.payday);
	const buttons = [
		may.print && action_button("print_slips", "", __("Print Pay Slips")),
		may.record &&
			action_button("type_check_numbers", "", __("Check Numbers")),
	]
		.filter(Boolean)
		.join(" ");
	const amounts = view.workers.map((row) => row.take_home_pay);
	return [
		[__("Pay your workers"), amounts.filter((amount) => amount > 0)],
		[
			__(
				"Get this back from your workers, or take it off their next pay",
			),
			amounts.filter((amount) => amount < 0),
		],
	]
		.filter(([, parts]) => parts.length)
		.map(([title, parts], index) => [
			`${title}<small>${note}</small>`,
			money(Math.abs(parts.reduce((sum, amount) => sum + amount, 0))),
			day,
			index ? "" : buttons,
		]);
}

function get_due_item_row(item, may) {
	const title = frappe.utils.escape_html(
		churchit.payroll.get_item_title(item),
	);
	const is_form = item.item_type === "Form";
	// A form about more than one run is filed later, from the Payments and Forms list.
	const can_record = item.docstatus === 0 && may.record && !item.form_key;
	return [
		`${title}<small>${get_item_note(item)}</small>`,
		is_form
			? ""
			: churchit.payroll.money(
					Math.abs(churchit.payroll.get_total(item)),
				),
		get_due_cell(item, can_record),
		can_record
			? churchit.payroll.action_button(
					"record_payment",
					item.name,
					churchit.payroll.get_record_label(item),
					is_form
						? __("Record as Filed: {0}", [item.title])
						: __("Record Payment to {0}", [item.title]),
				)
			: "",
	];
}

function get_item_note(item) {
	const note = item.note
		? frappe.utils.escape_html(item.note)
		: __("From this pay run.");
	if (!item.together?.length) return note;
	const paydays = churchit.payroll.format_paydays(item.together);
	return `${note} ${__("Includes {0}.", [paydays])}`;
}

// When an item is due, or when it was done.
function get_due_cell(item, can_record) {
	if (item.docstatus === 1) {
		const label = item.item_type === "Form" ? __("Filed") : __("Paid");
		const pill = frappe.ui.badge.html({ label, theme: "green" });
		const done_on = churchit.payroll.format_long_date(item.done_on);
		return `${pill}<small>${done_on}</small>`;
	}
	if (item.due_date) return get_due_text(item.due_date);
	return can_record
		? churchit.payroll.link_button(
				"set_due_date",
				item.name,
				__("Add the date"),
				__("Add the date for {0}", [item.title]),
			)
		: "";
}

// A phone shows no column heads, so there the date says what it is.
function get_due_text(date) {
	const day = churchit.payroll.format_long_day(date);
	const labeled_day = __("Due {0}", [day]);
	return `<span class="payroll-phone">${labeled_day}</span><span class="payroll-wide">${day}</span>`;
}
