// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

// {% include "churchit/cit_payroll/expense_types.js" %}

frappe.ui.form.on("Cit Payroll Employer", {
	onload(frm) {
		limit_expense_types(frm);
		if (frm.is_new()) fill_legal_name(frm);
	},

	church(frm) {
		limit_expense_types(frm);
	},
});

function limit_expense_types(frm) {
	churchit.payroll.limit_expense_types(frm, (query) => {
		for (const field of ["pay_expense_type", "share_expense_type"])
			frm.set_query(field, query);
	});
}

// The church's own name, when the user has only one church to choose from.
function fill_legal_name(frm) {
	if (!frappe.model.can_read("Cit Church")) return;
	frappe.db
		.get_list("Cit Church", {
			fields: ["legal_name", "church_name"],
			limit: 2,
		})
		.then((churches) => {
			if (churches.length !== 1 || frm.doc.legal_name) return;
			const [{ legal_name, church_name }] = churches;
			frm.set_value("legal_name", legal_name || church_name);
		});
}
