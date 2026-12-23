// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

// Only the pay run changes a slip, so the form shows it and leads to the run.
frappe.ui.form.on("Cit Pay Slip", {
	refresh(frm) {
		frm.disable_form();
		frm.layout.show_message();
		frm.add_custom_button(__("Open Pay Run"), () =>
			frappe.set_route("Form", "Cit Pay Run", frm.doc.pay_run),
		);
	},
});
