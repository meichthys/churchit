// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

frappe.ui.form.on("Cit Connected Site", {
	refresh(frm) {
		// The server refuses every change by someone else (can_loosen).
		if (!frm.doc.__onload?.can_loosen) {
			frm.disable_form();
			return;
		}
		for (const action of get_actions(frm)) {
			if (action.from.includes(frm.doc.status)) {
				frm.add_custom_button(action.label, () =>
					run_action(frm, action),
				);
			}
		}
	},
});

// The buttons: the controller method, the statuses it starts from, and the question asked at the click.
function get_actions(frm) {
	const app = () => frappe.utils.escape_html(frm.doc.site_host);
	return [
		{
			method: "approve",
			label: __("Approve"),
			from: ["Waiting", "Refused"],
			question: () =>
				__(
					"Approve {0}? It can then send replies to the churches in the list, up to {1} each day. It can also see if a connected member is 18 or older, the member's church, and the churches whose replies the member may see.",
					[app(), frm.doc.cards_per_day],
				),
		},
		{
			method: "refuse",
			label: __("Refuse"),
			from: ["Waiting"],
			question: () =>
				__("Refuse {0}? It cannot connect until you approve it.", [
					app(),
				]),
		},
		{
			method: "stop",
			label: __("Stop"),
			from: ["Approved"],
			question: () =>
				__(
					"Stop {0}? It cannot send new replies or see member details. Churchit still takes back a reply that a friend withdraws.",
					[app()],
				),
		},
		{ method: "start_again", label: __("Start Again"), from: ["Stopped"] },
	];
}

function run_action(frm, action) {
	// A change to Churches or Cards a Day is saved first, so the method acts on what the form shows.
	const run = () =>
		(frm.is_dirty() ? frm.save() : Promise.resolve())
			.then(() => frm.call(action.method))
			.then(() => frm.reload_doc());
	if (action.question) frappe.confirm(action.question(), run);
	else run();
}
