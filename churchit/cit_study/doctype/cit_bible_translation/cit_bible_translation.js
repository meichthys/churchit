// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

// The Free Use Bible API's list of translations, asked for once per page load.
let catalog;

frappe.ui.form.on("Cit Bible Translation", {
	source(frm) {
		set_source_id_options(frm);
	},
	// A picked translation fills the fields that are still empty.
	source_id(frm) {
		catalog?.then((entries) => {
			const entry = entries.find((item) => item.id === frm.doc.source_id);
			if (!entry) return;
			const values = {
				abbreviation: entry.shortName || entry.id,
				translation: entry.name,
				language: entry.languageEnglishName || entry.language,
			};
			for (const [fieldname, value] of Object.entries(values)) {
				if (!frm.doc[fieldname]) frm.set_value(fieldname, value);
			}
		});
	},
	refresh(frm) {
		set_source_id_options(frm);
		if (frm.is_new()) return;
		if (frm.doc.status === "Ready") {
			frm.add_custom_button(__("Read"), () =>
				frappe.set_route("bible", frm.doc.name),
			);
		}
		const is_api = frm.doc.source === "Free Use Bible API";
		if (is_api && frm.doc.status !== "Downloading") {
			const label =
				frm.doc.status === "No Text"
					? __("Download")
					: __("Download Again");
			frm.add_custom_button(label, () =>
				frm.call("download_again").then(() => frm.reload_doc()),
			);
		}
		const notes = {
			Downloading: [
				__(
					"The text is downloading. Reload in a minute to see it ready.",
				),
				"blue",
			],
			Failed: [
				__(
					"The download failed. Check the ID, then click Download Again.",
				),
				"red",
			],
			"No Text": is_api
				? [
						__(
							"The text downloads the first time someone reads this translation. Click Download to get it now.",
						),
						"orange",
					]
				: [
						__(
							"Attach this translation's text to read it in the app.",
						),
						"orange",
					],
		};
		if (notes[frm.doc.status]) frm.set_intro(...notes[frm.doc.status]);
	},
});

// Reading the list needs the right to add a translation. If it fails to load, the ID is typed.
function set_source_id_options(frm) {
	if (
		frm.doc.source !== "Free Use Bible API" ||
		!frappe.model.can_create("Cit Bible Translation")
	) {
		return;
	}
	catalog ||= frappe
		.xcall("churchit.cit_study.bible_catalog.get_catalog", {}, "GET")
		.catch(() => {
			catalog = null; // ask again on the next refresh
			return [];
		});
	catalog.then((entries) =>
		frm.get_field("source_id").set_data(entries.map(get_source_id_option)),
	);
}

// A catalog entry as a Source ID option. The list comes from outside, so its text is escaped.
function get_source_id_option(entry) {
	const language = entry.languageEnglishName || entry.language;
	return {
		value: entry.id,
		label: frappe.utils.escape_html(entry.id),
		description: frappe.utils.escape_html(`${entry.name}, ${language}`),
	};
}
