// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

// {% include "churchit/cit_payroll/tax_table_window.js" %}

frappe.ui.form.on("Cit Payroll Settings", {
	refresh(frm) {
		if (!frappe.user.has_role("Church Payroll Editor")) return;
		// The server refuses the save (church_access.refuse_changing_shared_settings); this says so up front.
		if (frm.doc.__onload?.has_every_church === false) {
			frm.disable_form();
			frm.set_intro(
				__(
					"Payroll Settings apply to every church. Only someone who works across every church can change them.",
				),
				"blue",
			);
			return;
		}
		if (!frappe.boot.churchit.payroll_countries.length) return;
		frm.add_custom_button(
			__("Check for New Rates"),
			churchit.payroll.check_for_new_rates,
		);
		frm.add_custom_button(__("Make a Tax Table"), () =>
			churchit.payroll.ask_for_a_tax_table(),
		);
	},
});
