// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

const FIRST_DAY =
	"churchit.cit_payroll_us.doctype.cit_us_tax_answers.cit_us_tax_answers.get_first_day";

frappe.ui.form.on("Cit US Tax Answers", {
	onload(frm) {
		if (frm.is_new() && frm.doc.worker && !frm.doc.from_date) set_day(frm);
	},

	refresh(frm) {
		if (!frm.is_new() && frappe.model.can_create(frm.doctype))
			frm.add_custom_button(__("Change from a Later Day"), () =>
				copy_answers(frm),
			);
	},

	worker(frm) {
		if (frm.is_new() && frm.doc.worker) set_day(frm);
	},
});

function set_day(frm) {
	frappe
		.xcall(FIRST_DAY, { worker: frm.doc.worker }, "GET")
		.then((day) => frm.set_value("from_date", day));
}

// A final pay slip keeps the answers of its payday, so a change is a new record.
function copy_answers(frm) {
	const copy = frappe.model.copy_doc(frm.doc);
	copy.from_date = null;
	frappe.set_route("Form", copy.doctype, copy.name);
}
