// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

// Record Payment, which the Pay Run form and the Payment or Form form share. An *item* has the `name`,
// `item_type` and `title` of a Payment or Form, and in `together` what the same payment covers of other runs.
frappe.provide("churchit.payroll");

churchit.payroll.get_total = (item) =>
	(item.together || []).reduce(
		(total, other) => total + other.amount,
		item.amount,
	);

churchit.payroll.get_names_together = (item) =>
	(item.together || []).map((other) => other.name);

churchit.payroll.get_item_title = (item) => {
	if (item.item_type === "Form") return __("File {0}", [item.title]);
	return churchit.payroll.get_total(item) < 0
		? __("Take this off your next payment to {0}", [item.title])
		: __("Pay {0}", [item.title]);
};

churchit.payroll.get_record_label = (item) =>
	item.item_type === "Form" ? __("Record as Filed") : __("Record Payment");

// A small window with *fields*. It stays open, with what was typed, until the promise of *save* succeeds.
churchit.payroll.ask = (title, fields, label, save) => {
	const dialog = new frappe.ui.Dialog({
		title: frappe.utils.escape_html(title),
		fields,
		primary_action_label: label,
		primary_action: (values) => save(values).then(() => dialog.hide()),
		secondary_action_label: __("Cancel"),
		secondary_action: () => dialog.hide(),
	});
	dialog.show();
};

churchit.payroll.record_as_done = (item, on_done) =>
	churchit.payroll.ask(
		churchit.payroll.get_item_title(item),
		[
			{
				fieldtype: "Date",
				fieldname: "done_on",
				label:
					item.item_type === "Form" ? __("Filed On") : __("Paid On"),
				// the church's own day, which the server compares it with
				default: frappe.datetime.system_datetime().split(" ")[0],
				reqd: 1,
				description: get_total_note(item),
			},
			{
				fieldtype: "Data",
				fieldname: "confirmation_number",
				label: __("Confirmation Number"),
				description: __(
					"From the website where you paid, or the check number.",
				),
			},
		],
		churchit.payroll.get_record_label(item),
		(values) =>
			frappe
				.xcall(
					"churchit.cit_payroll.doctype.cit_payroll_due_item.cit_payroll_due_item.record_as_done",
					{
						due_item: item.name,
						together: churchit.payroll.get_names_together(item),
						...values,
					},
				)
				.then(on_done),
	);

// For a payment that covers more than one run.
function get_total_note(item) {
	const { get_total, money, format_paydays } = churchit.payroll;
	if (!item.together?.length) return "";
	return __("One payment of {0}. It includes {1}.", [
		money(Math.abs(get_total(item))),
		format_paydays(item.together),
	]);
}

churchit.payroll.format_paydays = (items) =>
	frappe.utils.comma_and(
		items.map((item) => churchit.payroll.format_day(item.payday)),
	);
