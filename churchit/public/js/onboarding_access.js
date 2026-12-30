// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

// Frappe shows each checklist of first steps to every System Manager, also to one who can't open its records.
// The button of a step then ended in "Page cit-payroll-employer not found". Say what is missing instead.
(function () {
	const factory = frappe.widget && frappe.widget.widget_factory;
	const Onboarding = factory && factory.onboarding;
	if (!Onboarding || !Onboarding.prototype.run_action) return;

	const run_action = Onboarding.prototype.run_action;
	Onboarding.prototype.run_action = function (step) {
		const doctype = step.reference_document;
		if (!doctype || frappe.boot.user.can_read.includes(doctype))
			return run_action.call(this, step);
		return explain(doctype);
	};

	async function explain(doctype) {
		const { has_permission } = await frappe.xcall(
			"frappe.client.has_permission",
			{ doctype, docname: "", perm_type: "read" },
			"GET",
		);
		// This person got access after the page was opened, and only a reload shows that.
		if (has_permission) return window.location.reload();

		if (!doctype.startsWith("Cit Pay")) {
			frappe.msgprint(__("Not allowed"));
			return;
		}
		const is_in_charge = frappe.user_roles.includes("System Manager");
		frappe.msgprint({
			title: __("Who Can See Pay"),
			message: __(
				"You can't open pay records yet. A System Manager chooses who can, under Payroll in Churchit Features.",
			),
			primary_action: is_in_charge && {
				label: __("Cit Features"),
				action() {
					frappe.hide_msgprint();
					frappe.set_route("cit-features");
				},
			},
		});
	}
})();
