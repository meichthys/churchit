// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

// Frappe puts these files in the place of the comments when it loads the form.
// {% include "churchit/cit_payroll/doctype/cit_pay_run/run_tables.js" %}
// {% include "churchit/cit_payroll/doctype/cit_pay_run/record_payment.js" %}

frappe.ui.form.on("Cit Payroll Due Item", {
	refresh(frm) {
		frm.layout.show_message(); // takes away Frappe's own "Submit this document to confirm"
		const { docstatus } = frm.doc;
		const item = { ...frm.doc, together: frm.doc.__onload?.together };
		if (docstatus === 0 && frm.has_perm("submit") && !frm.is_dirty())
			frm.page.set_primary_action(
				churchit.payroll.get_record_label(frm.doc),
				() =>
					churchit.payroll.record_as_done(item, () =>
						frm.reload_doc(),
					),
			);
		if (docstatus === 1 && frm.has_perm("cancel"))
			frm.page.set_secondary_action(__("Cancel"), () =>
				ask_to_cancel(frm),
			);
	},
});

function ask_to_cancel(frm) {
	const title = frappe.utils.escape_html(frm.doc.title);
	const is_form = frm.doc.item_type === "Form";
	frappe.warn(
		is_form ? __("Cancel This Filing?") : __("Cancel This Payment?"),
		is_form
			? __(
					"{0} goes back on the Payments and Forms list, still to file.",
					[title],
				)
			: __(
					"The payment to {0} goes back on the Payments and Forms list, still to pay.",
					[title],
				),
		() =>
			frappe
				.xcall("frappe.client.cancel", {
					doctype: frm.doctype,
					name: frm.doc.name,
				})
				.then(() => frm.reload_doc()),
		__("Yes"),
		false,
		__("No"),
	);
}
