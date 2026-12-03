// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

// What each trigger's "Which" names, so its picker opens the right list. The server sets it again on save.
const VALUE_TYPES = {
	"Connection Card": "Cit Connection Card Interest",
	"First Check-In": "Cit Event Type",
	"Life Event Added": "Cit Life Event Type",
	"Membership Type Becomes": "Cit Membership Type",
	"Member Status Becomes": "Cit Member Status",
	"On Smart List": "Report",
	"Signed Up": "Cit Event Type",
	"Form Submitted": "Cit Question Set",
	"Step Reached": "Cit Follow-up Workflow",
	"Card Closed": "Cit Follow-up Workflow",
};

frappe.ui.form.on("Cit Follow-up Workflow", {
	setup(frm) {
		frm.set_query("value", "triggers", (doc, cdt, cdn) => {
			const row = locals[cdt][cdn];
			if (VALUE_TYPES[row.trigger] === "Cit Follow-up Workflow") {
				const filters = { name: ["!=", doc.name] };
				if (doc.church) filters.church = doc.church;
				return { filters };
			}
			if (row.trigger !== "On Smart List") return {};
			return {
				query: "churchit.cit_people.smart_lists.search_smart_lists",
			};
		});
	},
	refresh(frm) {
		if (!frm.doc.kanban_board) return;
		frm.add_custom_button(__("Open Board"), () =>
			frappe.set_route(
				"List",
				"Cit Follow-up Card",
				"Kanban",
				frm.doc.kanban_board,
			),
		);
	},
});

frappe.ui.form.on("Cit Follow-up Trigger", {
	trigger(frm, cdt, cdn) {
		frappe.model.set_value(cdt, cdn, {
			value_type: VALUE_TYPES[locals[cdt][cdn].trigger] || "",
			value: "",
			step: "",
		});
	},
});
