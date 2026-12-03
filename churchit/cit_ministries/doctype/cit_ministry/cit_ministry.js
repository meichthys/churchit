// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

frappe.ui.form.on("Cit Ministry", {
	refresh(frm) {
		if (frm.doc.publish) {
			frm.set_intro(
				"🌐 " + __("This ministry is published to the public website"),
				"blue",
			);
		}
	},

	create_recurring_event(frm) {
		if (frm.is_new()) {
			frappe.msgprint(
				__(
					"Please save this Ministry before creating a recurring event.",
				),
			);
			return;
		}
		frappe.new_doc("Cit Event", {
			associated_ministry: frm.doc.name,
			auto_repeat: 1,
		});
	},
});
