// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

frappe.ui.form.on("Cit Connection Card", {
	refresh(frm) {
		show_card_photo(frm);
		show_age_notice(frm);
		lock_withdrawn_card(frm);
	},
	card_photo: show_card_photo,
	under_adult_age: show_age_notice,
});

// The follow-up card gets its own notice from the server (describe_request).
function show_age_notice(frm) {
	frm.set_intro(
		frm.doc.under_adult_age
			? __(
					"This person is under the Adult Age in People Settings. Talk with a parent or guardian before anyone contacts them.",
				)
			: "",
		"orange",
	);
}

// An emptied card has no name to show, and the server refuses to save it (refuse_filling_in_again).
function lock_withdrawn_card(frm) {
	if (frm.doc.status !== "Withdrawn") return;
	frm.disable_form();
	frm.set_intro(
		__(
			"This card is empty, because the person withdrew their request or their personal data was removed.",
		),
		"blue",
	);
}

// The photo of the paper card above the form, so a person can check an AI draft against it or copy
// the card by hand (Copy by Hand on the Connection Card Photo).
function show_card_photo(frm) {
	const doctype = "Cit Connection Card Photo";
	frm.dashboard.parent.find(".card-photo-section").remove();
	if (!frm.doc.card_photo || !frappe.model.can_read(doctype)) return;

	const name = frm.doc.card_photo;
	frappe.db.get_value(doctype, name, "photo").then(({ message }) => {
		const url = message?.photo;
		if (!url || frm.doc.card_photo !== name) return;
		const src = encodeURI(url);
		frm.dashboard.parent.find(".card-photo-section").remove();
		frm.dashboard.add_section(
			`<a href="${src}" target="_blank" rel="noopener"><img src="${src}"
				alt="${frappe.utils.escape_html(__("Card photo"))}"
				style="max-width: 100%; max-height: 24rem; object-fit: contain;"></a>
			<p class="text-muted small">${frappe.utils.escape_html(
				__("Click the photo to open it at full size."),
			)}</p>`,
			__("Card Photo"),
			"custom card-photo-section",
		);
		frm.dashboard.show();
	});
}
