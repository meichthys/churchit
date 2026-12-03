// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

frappe.ui.form.on("Cit Room Booking", {
	onload(frm) {
		if (!frm.is_new() || frm.doc.requester) return;

		frappe.db
			.get_value("Cit Person", { user: frappe.session.user }, "name")
			.then((r) => {
				if (r?.message?.name && !frm.doc.requester)
					frm.set_value("requester", r.message.name);
			});
	},
	refresh(frm) {
		show_decision_buttons(frm);
		show_loan_buttons(frm);
		set_setup_options(frm);
		show_questions_button(frm);
	},
	room(frm) {
		set_setup_options(frm);
		ask_room_questions(frm);
	},
	// A blocked time asks nothing; leaving Blocked asks the room's questions again.
	status(frm) {
		if (
			frm.doc.status === "Blocked" ||
			!frm.custom_buttons[__("Answer Questions")]
		) {
			ask_room_questions(frm);
		}
	},
});

function show_decision_buttons(frm) {
	// The server says who approves the room, so an approver with no To Do decides too.
	if (frm.is_new() || !frm.doc.__onload?.is_approver) return;

	const decide = (method, args) =>
		frm.call(method, args).then(() => frm.reload_doc());
	const action = (label, fn) =>
		frm.add_custom_button(label, fn, __("Actions"));
	if (frm.doc.status === "Requested") {
		action(__("Approve"), () => decide("approve"));
		action(__("Deny"), () => decide("deny"));
	}
	if (frm.doc.status === "Conflict") {
		// An Approved or Blocked booking has to be moved or cancelled first.
		if (!frm.doc.__onload?.has_unmovable_clash) {
			action(__("Keep This Booking"), () =>
				frappe.confirm(
					__(
						"Approve this booking and deny the requests it clashes with?",
					),
					() => decide("resolve_conflict", { action: "keep" }),
				),
			);
		}
		action(__("Share the Room"), () =>
			decide("resolve_conflict", { action: "share" }),
		);
		action(__("Deny"), () => decide("deny"));
	}
}

// A Church Manager lends the equipment of an Approved booking and takes it back.
function show_loan_buttons(frm) {
	const is_lender = frappe.user.has_role([
		"Church Manager",
		"System Manager",
	]);
	if (frm.is_new() || !is_lender || !frm.perm[0]?.write) return;

	const lend = (method) => frm.call(method).then(() => frm.reload_doc());
	if (
		frm.doc.status === "Approved" &&
		frm.doc.assets?.length &&
		!frm.doc.checked_out_on
	) {
		frm.add_custom_button(
			__("Check Out"),
			() => lend("check_out"),
			__("Actions"),
		);
	}
	if (frm.doc.checked_out_on && !frm.doc.returned_on) {
		frm.add_custom_button(
			__("Check In"),
			() => lend("check_in"),
			__("Actions"),
		);
	}
}

function set_setup_options(frm) {
	const setups = frm.doc.room
		? frappe.db
				.get_doc("Cit Room", frm.doc.room)
				.then((room) => room.setups.map((row) => row.setup_name))
		: Promise.resolve([]);
	setups.then((names) => {
		frm.set_df_property("setup", "options", names);
		// The Autocomplete reads its options only when it draws its input.
		frm.get_field("setup").set_data(names);
	});
}

function show_questions_button(frm) {
	if (!frm.doc.room || frm.doc.status === "Blocked") return;
	get_room_questions(frm).then((fields) => {
		if (!fields.length) return;
		frm.add_custom_button(__("Answer Questions"), () =>
			open_room_questions(frm, fields),
		);
	});
}

// Answers to the old room's questions go with it, and so does its button.
function ask_room_questions(frm) {
	frm.remove_custom_button(__("Answer Questions"));
	frm.clear_table("answers");
	frm.refresh_field("answers");
	const room = frm.doc.room;
	if (!room || frm.doc.status === "Blocked") return;
	get_room_questions(frm).then((fields) => {
		if (
			!fields.length ||
			frm.doc.room !== room ||
			frm.doc.status === "Blocked"
		)
			return;
		frm.add_custom_button(__("Answer Questions"), () =>
			open_room_questions(frm, fields),
		);
		open_room_questions(frm, fields);
	});
}

function get_room_questions(frm) {
	return frappe.xcall(
		"churchit.cit_operations.doctype.cit_room_booking.cit_room_booking.get_room_questions",
		{ room: frm.doc.room },
		"GET",
	);
}

// One Answers row for each answer; the server checks them against the room's set again.
function open_room_questions(frm, fields) {
	const dialog = new frappe.ui.Dialog({
		title: __("Room Questions"),
		primary_action_label: __("Done"),
		primary_action() {
			const values = group.get_values();
			if (!values) return;
			frm.clear_table("answers");
			for (const [question, answer] of Object.entries(values)) {
				frm.add_child("answers", { question, answer: String(answer) });
			}
			frm.refresh_field("answers");
			dialog.hide();
		},
	});
	const group = churchit.questions.render(dialog.body, fields);
	const given = {};
	for (const field of fields) {
		const row = (frm.doc.answers || []).find(
			(row) => row.question === field.fieldname,
		);
		if (!row) continue;
		given[field.fieldname] =
			field.fieldtype === "Check"
				? cint(row.answer === "Yes")
				: row.answer;
	}
	group.set_values(given);
	dialog.show();
}
