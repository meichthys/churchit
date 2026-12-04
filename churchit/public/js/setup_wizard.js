// Setup wizard slides for Church app. They ask which Bible translations the church reads, and
// whether to populate the site with sample data so the user can explore the app right away.

frappe.setup.on("before_load", function () {
	// Another app's wizard (ERPNext's, say) on a site already in use must not offer sample data,
	// nor change the Bible translation that the church reads.
	if (frappe.boot.setup_wizard_completed_apps?.includes("frappe")) {
		return;
	}
	frappe.setup.add_slide({
		name: "church_bible_translations",
		title: __("Bible Translations"),
		icon: "fa fa-book",
		fields: [
			{
				fieldname: "bible_translations",
				label: __("Translations"),
				fieldtype: "MultiSelectList",
				placeholder: __("Search by name or language"),
				description: __(
					"Pick the free translations that your church reads, from the Free Use Bible API. Each one downloads its text the first time someone reads it. Add more, or a translation that your church has a license for, later in Bible Translation.",
				),
			},
			{
				fieldname: "default_bible_translation",
				label: __("Default Translation"),
				fieldtype: "Select",
				description: __(
					"The Bible reader, bulletins and sermon slides use this translation unless you choose another one. Its text downloads now.",
				),
			},
		],
		onload: setup_bible_translation_picker,
	});
	frappe.setup.add_slide({
		name: "church_sample_data",
		title: __("Sample Data"),
		icon: "fa fa-database",
		fields: [
			{
				fieldname: "create_sample_data",
				label: __("Create Sample Data"),
				fieldtype: "Check",
				default: 0,
				description: __(
					"Fills the site with a made-up church, so you can try every part. Demo logins use their email address as the password. Do not use sample data on a site that people can reach from the internet. To start fresh, open Settings > Sample Data and click Delete All Data. It removes the sample records, the demo logins and every record you added.",
				),
			},
		],
	});
});

// The slide copies its fields as JSON, which drops functions, so they go on the fields it made.
function setup_bible_translation_picker(slide) {
	const picker = slide.get_field("bible_translations");
	const default_field = slide.get_field("default_bible_translation");
	const labels = {};
	let catalog;

	picker.df.get_data = () =>
		(catalog ||= frappe
			.xcall("churchit.cit_study.bible_catalog.get_catalog", {}, "GET")
			.then((entries) =>
				entries.map((entry) => {
					const option = get_translation_option(entry);
					labels[option.value] = option.label;
					return option;
				}),
			)
			.catch(() => {
				catalog = null; // ask again the next time the list opens
				return [];
			}));
	picker.df.onchange = () => {
		const picked = picker.get_value();
		const chosen = default_field.get_value();
		default_field.df.options = picked.map((id) => ({
			value: id,
			label: labels[id],
		}));
		default_field.set_options();
		default_field.set_input(picked.includes(chosen) ? chosen : picked[0]);
	};
	// Each pick becomes a record, so ticking the whole list at once is no help.
	picker.$wrapper.find(".select-all-options").remove();
}

// A catalog entry as a picker option. The list comes from outside, so its text is escaped.
function get_translation_option(entry) {
	const english = entry.languageEnglishName || entry.language;
	const language =
		entry.languageName && entry.languageName !== english
			? `${english} (${entry.languageName})`
			: english;
	const description =
		entry.numberOfBooks === 1
			? __("{0}, 1 book", [language])
			: __("{0}, {1} books", [language, entry.numberOfBooks]);
	return {
		value: entry.id,
		label: frappe.utils.escape_html(
			`${entry.name} (${entry.shortName || entry.id})`,
		),
		description: frappe.utils.escape_html(description),
	};
}
