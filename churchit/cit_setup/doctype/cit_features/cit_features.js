// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

const PAYROLL_ACCESS = "churchit.cit_payroll.access";

frappe.ui.form.on("Cit Features", {
	refresh(frm) {
		// One row per shipped page, kept in step with the app on every migrate.
		frm.set_df_property("website_pages", "cannot_add_rows", true);
		frm.set_df_property("website_pages", "cannot_delete_rows", true);
		frm.saved_switches = get_switches(frm);
		frm.saved_multi_church = cint(frm.doc.enable_multi_church);
		set_up_payroll_box(frm);

		// The server refuses the save (church_access.refuse_changing_shared_settings); this says so up front.
		if (frm.doc.__onload?.has_every_church === false) {
			frm.disable_form();
			frm.set_intro(
				__(
					"Church Features apply to every church. Only someone who works across every church can change them.",
				),
				"blue",
			);
		}
	},
	enable_multi_church(frm) {
		// The switch cannot be turned off again once a branch exists, so ask before the tick stays.
		if (!frm.doc.enable_multi_church || frm.saved_multi_church) return;
		frappe.confirm(
			__(
				"Turn on Multi-Church? When you save, every existing record gets the main church and every existing user is limited to it. You cannot turn it off again while branch churches exist.",
			),
			null,
			() => frm.set_value("enable_multi_church", 0),
		);
	},
	after_save(frm) {
		// The dock and sidebars come from the cached bootinfo, so the desk keeps
		// showing the old set until it is reloaded. Website page rows do not change them.
		if (get_switches(frm) !== frm.saved_switches) offer_to_reload();
	},
});

function offer_to_reload() {
	frappe.confirm(
		__(
			"Settings that change the desk were saved. Reload now to apply them?",
		),
		() => window.location.reload(),
	);
}

function get_switches(frm) {
	// The module, multi-church and privacy checks. The public website switch does not change the desk.
	return frm.meta.fields
		.filter(
			(df) =>
				df.fieldtype === "Check" &&
				df.fieldname !== "disable_public_website",
		)
		.map((df) => cint(frm.doc[df.fieldname]))
		.join();
}

function set_up_payroll_box(frm) {
	const is_system_manager = frappe.user.has_role("System Manager");
	const has_every_church = frm.doc.__onload?.has_every_church !== false;
	frm.saved_payroll = cint(frm.doc.enable_payroll);

	// The server refuses the save (CitFeatures.refuse_payroll_switch_by_others); this says so up front.
	if (!is_system_manager) {
		const { description } = frappe.meta.get_docfield(
			frm.doctype,
			"enable_payroll",
		);
		const reason = __("Only a System Manager can turn payroll on or off.");
		frm.set_df_property("enable_payroll", "read_only", 1);
		frm.set_df_property(
			"enable_payroll",
			"description",
			`${__(description)} ${reason}`,
		);
	}

	// A click that waits for an answer leaves the box as it is, so the form does not become unsaved.
	frm.get_field("enable_payroll")
		.$wrapper.off("click.payroll")
		.on("click.payroll", "input", (event) => switch_payroll(frm, event));

	const link = `<button type="button" class="btn btn-link btn-sm small p-0"
		style="color: inherit; text-decoration: underline; margin: -12px 0 10px 22px">
		${__("Who Can See Pay")}</button>`;
	frm.get_field("payroll_access")
		.$wrapper.html(is_system_manager && has_every_church ? link : "")
		.find("button")
		.on("click", () => show_payroll_access(frm));
}

function switch_payroll(frm, event) {
	const is_on = cint(frm.doc.enable_payroll);
	if (is_on !== frm.saved_payroll) return; // ticks it again before the untick was saved

	event.preventDefault();
	if (is_on) {
		frappe.confirm(
			__(
				"Turn off payroll? When you save, these positions lose their access to pay and Church Payroll leaves the dock. Nothing is deleted.",
			),
			() => frm.set_value("enable_payroll", 0),
		);
	} else if (frm.is_dirty()) {
		frappe.msgprint(
			__("Save your other changes first, then tick Payroll."),
		);
	} else {
		show_payroll_access(frm);
	}
}

/** The window that names who can see pay. Its button turns payroll on, or saves the ticks while it is on. */
async function show_payroll_access(frm) {
	const is_on = cint(frm.doc.enable_payroll);
	const access = await frappe.xcall(
		`${PAYROLL_ACCESS}.get_access`,
		{},
		"GET",
	);
	const { positions } = access;
	const dialog = new frappe.ui.Dialog({
		title: is_on ? __("Who Can See Pay") : __("Turn On Payroll"),
		size: "large",
		primary_action_label: is_on ? __("Save") : __("Turn On Payroll"),
		async primary_action() {
			await frappe.xcall(`${PAYROLL_ACCESS}.save_access`, {
				positions: positions
					.filter((row) => row.is_ticked)
					.map((row) => row.position),
			});
			dialog.hide();
			frappe.show_alert({ message: __("Saved"), indicator: "green" });
			if (is_on) return;
			await frm.reload_doc();
			offer_to_reload();
		},
		secondary_action_label: is_on ? __("Cancel") : __("Not Now"),
		secondary_action: () => dialog.hide(),
	});

	dialog.$body.html(get_access_html(access));
	dialog.$body.on("change", "input", (event) => {
		positions[event.target.dataset.index].is_ticked = event.target.checked;
		show_effect_of_ticks(dialog, access);
	});
	show_effect_of_ticks(dialog, access);
	dialog.show();
}

function show_effect_of_ticks(dialog, { positions, by_hand }) {
	positions.forEach((row, index) => {
		const $row = dialog.$body.find(`[data-row="${index}"]`);
		$row.find(".if-ticked").toggle(row.is_ticked);
		$row.find(".if-unticked").toggle(!row.is_ticked);
	});

	const with_access = [
		...by_hand,
		...positions
			.filter((row) => row.is_ticked)
			.flatMap(({ is_editor, holders }) =>
				holders
					.filter((holder) => holder.user && !holder.starts_on)
					.map(({ user }) => ({ user, is_editor })),
			),
	];
	const count = new Set(with_access.map((row) => row.user)).size;
	let summary = __("{0} people get access.", [count]);
	if (count === 0) summary = __("Nobody gets access yet.");
	if (count === 1) summary = __("1 person gets access.");
	dialog.$body.find(".access-summary").text(summary);
	dialog.$body
		.find(".no-editor")
		.toggle(!with_access.some((row) => row.is_editor));
}

function get_access_html({ positions, by_hand }) {
	const get_rows = (is_editor) =>
		positions.flatMap((row, index) =>
			row.is_editor === is_editor ? [get_position_row(row, index)] : [],
		);
	const consequences = [
		__(
			"From now on, only a System Manager can give these positions to someone with a login, or a login to someone who holds one.",
		),
		__(
			"The Church Manager and Church Finance roles alone don't give access to pay. A System Manager can still read pay in the database.",
		),
		__(
			"Everyone who can read Expenses still sees the payroll total. If your church pays one person, that total is that person's pay.",
		),
	];
	return `
		<p class="mb-1">${__(
			"These positions can open pay records. Nobody else can, unless a System Manager gives them a payroll role.",
		)}</p>
		<p class="small text-muted">${__(
			"Untick a position to leave it out, for every church on this site.",
		)}</p>
		<table class="table table-bordered">
			<thead><tr class="text-muted" style="background-color: var(--subtle-fg)">
				<th scope="col" class="font-weight-normal" style="width: 38%">${__("Position")}</th>
				<th scope="col" class="font-weight-normal">${__("Who Holds It Now")}</th>
			</tr></thead>
			${get_group(
				__("Sees and can change every worker's pay, and runs payroll"),
				get_rows(true),
			)}
			${get_group(__("Sees every worker's pay, can't change it"), get_rows(false))}
			${get_group(
				__("Has a payroll role by hand"),
				by_hand.map(get_by_hand_row),
				__(
					"A System Manager takes this role away on the User page. Churchit takes it away from someone whose position has ended or hasn't started yet, so give them a position instead.",
				),
			)}
		</table>
		<p class="access-summary mb-1" role="status" style="font-weight: 600"></p>
		<p class="no-editor" style="color: var(--ink-amber-8)">${__(
			"Nobody can run payroll until you give someone the Church Payroll Editor role profile.",
		)}</p>
		<ul class="small pl-4">${consequences
			.map((text) => `<li class="mb-1">${text}</li>`)
			.join("")}</ul>
		<p class="small text-muted mb-0">${__(
			"Churchit does not give tax or legal advice. Please confirm the legal requirements for your church.",
		)}</p>`;
}

function get_group(title, rows, note = "") {
	if (!rows.length) return "";
	return `<tbody>
		<tr style="background-color: var(--subtle-fg)">
			<th scope="colgroup" colspan="2" class="font-weight-normal">${title}
				${get_note(note)}</th>
		</tr>
		${rows.join("")}
	</tbody>`;
}

function get_position_row(row, index) {
	const checked = row.is_ticked ? "checked" : "";
	return `<tr data-row="${index}">
		<th scope="row">
			<label class="d-flex align-items-center m-0">
				<input type="checkbox" data-index="${index}" ${checked}>
				${frappe.utils.escape_html(row.position)}
			</label>
			<div class="if-unticked" style="padding-left: 19px">
				${get_note(__("No access to pay"))}
			</div>
		</th>
		<td>${get_holders_html(row.holders)}</td>
	</tr>`;
}

function get_by_hand_row({ full_name, is_editor }) {
	return `<tr><td colspan="2">${frappe.utils.escape_html(full_name)}
		${get_note(is_editor ? __("Can change pay") : __("Can see pay, but not change it"))}</td></tr>`;
}

function get_holders_html(holders) {
	if (!holders.length) return __("Nobody yet");

	const names = [];
	const notes = [];
	holders.forEach((holder) => {
		const { person_name, church, user, is_member_only, starts_on } = holder;
		const name = frappe.utils.escape_html(
			church ? __("{0} ({1})", [person_name, church]) : person_name,
		);
		if (!user) {
			notes.push(get_note(__("{0} has no login, so no access", [name])));
			return;
		}
		if (starts_on) {
			const text = __("{0} gets access on {1}", [name, starts_on]);
			notes.push(get_note(text, "if-ticked"));
			return;
		}
		names.push(name);
		if (!is_member_only) return;
		const text =
			holders.length > 1
				? __(
						"{0} uses only the member portal today, and will also see Church Payroll.",
						[name],
					)
				: __(
						"Uses only the member portal today. Will also see Church Payroll",
					);
		notes.push(get_note(text, "if-ticked"));
	});
	return names.join(", ") + notes.join("");
}

function get_note(text, condition = "") {
	return text
		? `<div class="small text-muted ${condition}">${text}</div>`
		: "";
}
