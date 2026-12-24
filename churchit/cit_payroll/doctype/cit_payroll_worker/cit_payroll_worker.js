// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

// {% include "churchit/cit_payroll/expense_types.js" %}

frappe.ui.form.on("Cit Payroll Worker", {
	onload(frm) {
		if (frm.is_new() && !frm.doc.employer) fill_only_employer(frm);
		limit_expense_types(frm);
	},

	church(frm) {
		limit_expense_types(frm);
	},

	refresh(frm) {
		if (frm.is_new() && frappe.model.can_read("Cit Person")) {
			frm.add_custom_button(__("Copy from a Person"), () =>
				copy_from_person(frm),
			);
		}
		gray_other_rows(frm);
	},
});

function fill_only_employer(frm) {
	frappe.db
		.get_list("Cit Payroll Employer", { limit: 2 })
		.then((employers) => {
			if (employers.length === 1 && !frm.doc.employer)
				frm.set_value("employer", employers[0].name);
		});
}

function limit_expense_types(frm) {
	churchit.payroll.limit_expense_types(frm, (query) =>
		frm.set_query("expense_type", "regular_pay", query),
	);
}

// It fills the form once and links nothing, so a tax record keeps its name when the person's record changes.
function copy_from_person(frm) {
	frappe.prompt(
		{
			fieldtype: "Link",
			fieldname: "person",
			label: __("Person"),
			options: "Cit Person",
			description: __("Copies the name and address once."),
			reqd: 1,
		},
		({ person }) =>
			frappe
				.xcall(
					"churchit.cit_payroll.doctype.cit_payroll_worker.cit_payroll_worker.get_name_and_address",
					{ person },
					"GET",
				)
				.then((values) => frm.set_value(values)),
		__("Copy from a Person"),
		__("Copy"),
	);
}

// The rows that a newer row replaced, or that start later.
function gray_other_rows(frm) {
	const counting = frm.doc.__onload?.rows_counting_today;
	if (!counting) return;
	for (const { doc, row } of frm.fields_dict.regular_pay.grid.grid_rows)
		if (!counting.includes(doc.name))
			row.children().css("background-color", "var(--subtle-fg)");
}
