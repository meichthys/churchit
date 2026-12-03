// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

frappe.ui.form.on("Cit Expense Type", {
	onload(frm) {
		if (!frm.is_new() || frm.doc.fund) return;
		frappe.db
			.get_list("Cit Fund", {
				filters: { is_default: 1 },
				fields: ["name"],
				order_by: "church desc",
				limit: 1,
			})
			.then((funds) => {
				if (funds.length && !frm.doc.fund)
					frm.set_value("fund", funds[0].name);
			});
	},
});
