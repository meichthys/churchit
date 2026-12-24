// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

// Which expense types the employer and the worker form offer.
frappe.provide("churchit.payroll");

// As set_type_query in cit_expense.js: only the types whose fund this church can use. A user who can't read funds
// gets every type, and the save refuses a wrong one. *set_query* gives the query to the form's fields.
churchit.payroll.limit_expense_types = (frm, set_query) => {
	const church_name =
		church.is_multi_church() &&
		(frm.doc.church || frappe.boot.churchit.church);
	if (!church_name || !frappe.model.can_read("Cit Fund")) return;
	frappe.db
		.get_list("Cit Fund", {
			filters: { church: ["in", [church_name, ""]] },
			limit: 0,
		})
		.then((funds) => {
			const names = funds.map((fund) => fund.name);
			set_query(() => ({ filters: { fund: ["in", names] } }));
		});
};
