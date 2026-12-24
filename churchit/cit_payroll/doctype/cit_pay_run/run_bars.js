// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

// The bars at the top of the Pay Run form. A *view* is what `run_view.get_run_view` gives the form.
frappe.provide("churchit.payroll");

churchit.payroll.show_bars = (frm, view) => {
	frm.layout.show_message(); // takes away Frappe's own "Submit this document to confirm"
	if (frm.is_dirty()) return;
	for (const [color, html] of get_bars(frm, view))
		frm.layout
			.show_message(`<div>${html}</div>`, color, true)
			.attr("role", "status");
};

function get_bars(frm, view) {
	if (frm.doc.docstatus === 0) return get_draft_bars(frm, view);
	return frm.doc.docstatus === 1
		? [["green", get_submitted_text(view)]]
		: [["white", get_canceled_text(frm)]];
}

function get_submitted_text(view) {
	const cost = [churchit.payroll.money(Math.abs(view.cost))];
	let moved = __(
		"This run counts in the totals. No money has left the funds.",
	);
	if (view.cost > 0) moved = __("{0} has left the funds.", cost);
	if (view.cost < 0) moved = __("{0} is back in the funds.", cost);
	// A minus amount is what somebody owes the church.
	const is_owed = view.due_items.some(
		(item) => item.docstatus === 0 && !(item.amount < 0),
	);
	const owed = is_owed
		? __("What you still owe is on the {0} list.", [
				churchit.payroll.due_list_link(),
			])
		: "";
	return `${moved} ${owed}`;
}

function get_canceled_text(frm) {
	return frm.doc.total_cost > 0
		? __(
				"This run no longer counts. {0} is back in the funds, and nothing from it is owed. Amend makes a new draft with the same amounts.",
				[churchit.payroll.money(frm.doc.total_cost)],
			)
		: __(
				"This run no longer counts. Amend makes a new draft with the same amounts.",
			);
}

function get_draft_bars(frm, view) {
	if (!frm.has_perm("write"))
		return [
			["white", __("Not final yet. These amounts can still change.")],
		];
	const stops = view.problems.filter((problem) => problem.is_stop);
	const notes = view.problems.filter((problem) => !problem.is_stop);
	return [get_main_bar(view, stops), ...notes.map(get_note_bar)];
}

function get_main_bar(view, stops) {
	if (stops.length) {
		const title = __("Before you continue:");
		const lines = stops.map((stop) => `<div>${name_problem(stop)}</div>`);
		return ["orange", `<b>${title}</b>${lines.join("")}`];
	}
	if (!view.can_submit)
		return [
			"orange",
			__(
				"Nobody is paid on this run. Add a worker or type the amounts first.",
			),
		];
	return ["blue", `<b>${__("Ready to submit.")}</b> ${get_effect(view)}`];
}

// What submitting the run does.
function get_effect(view) {
	if (!view.cost)
		return __(
			"When you submit, the pay slips are final. They count in the totals, and no money leaves the funds.",
		);
	const cost = [churchit.payroll.money(Math.abs(view.cost))];
	return view.cost < 0
		? __(
				"When you submit, the pay slips are final and {0} goes back into the funds.",
				cost,
			)
		: __(
				"When you submit, the pay slips are final and {0} leaves the funds.",
				cost,
			);
}

function get_note_bar(note) {
	const button = note.can_mark_as_checked
		? churchit.payroll.action_button(
				"mark_as_checked",
				note.worker,
				__("Mark as Checked"),
				__("Mark as Checked for {0}", [note.worker_name]),
			)
		: "";
	return [
		"white",
		`<div class="payroll-note"><span>${name_problem(note)}</span>${button}</div>`,
	];
}

function name_problem(problem) {
	const name = churchit.payroll.link_button(
		"open_slip",
		problem.worker,
		problem.worker_name,
	);
	return `${name}: ${frappe.utils.escape_html(problem.message)}`;
}
