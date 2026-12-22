// Setup wizard slides for Church app. They name the church and pick the parts of Churchit it uses,
// ask which Bible translations the church reads, and whether to populate the site with sample data
// so the user can explore the app right away.

frappe.setup.on("before_load", function () {
	// Another app's wizard (ERPNext's, say) on a site already in use must not offer sample data,
	// nor change the Bible translation that the church reads.
	if (frappe.boot.setup_wizard_completed_apps?.includes("frappe")) {
		return;
	}
	frappe.setup.add_slide({
		name: "church_details",
		title: __("Your Church"),
		icon: "fa fa-home",
		help: __(
			"The website, letters and emails show these details. Change them later on the Church form.",
		),
		fields: [
			{
				fieldname: "church_name",
				label: __("Church Name"),
				fieldtype: "Data",
				placeholder: __("Grace Baptist Church"),
				reqd: 1,
			},
			{
				fieldname: "church_email",
				label: __("Church Email"),
				fieldtype: "Data",
				options: "Email",
			},
			{
				fieldname: "church_phone",
				label: __("Church Phone"),
				fieldtype: "Data",
				options: "Phone",
			},
			{
				fieldname: "show_public_website",
				label: __("Show a Public Website"),
				fieldtype: "Check",
				default: 0,
				description: __(
					"Gives your church a website with its events, sermons and a giving page. Leave it off when your church already has a website.",
				),
			},
			{
				fieldtype: "Section Break",
				label: __("Parts of Churchit You Will Use"),
				description: __(
					"Untick a part that your church will not use, and it leaves the menus. Turn it back on in Churchit Features.",
				),
			},
			{
				fieldname: "enable_people",
				label: __("People"),
				fieldtype: "Check",
				default: 1,
			},
			{
				fieldname: "enable_ministries",
				label: __("Ministries"),
				fieldtype: "Check",
				default: 1,
			},
			{
				fieldname: "enable_prayers",
				label: __("Prayers"),
				fieldtype: "Check",
				default: 1,
			},
			{
				fieldname: "enable_study",
				label: __("Study"),
				fieldtype: "Check",
				default: 1,
			},
			{ fieldtype: "Column Break" },
			{
				fieldname: "enable_communications",
				label: __("Communications"),
				fieldtype: "Check",
				default: 1,
			},
			{
				fieldname: "enable_missions",
				label: __("Missions"),
				fieldtype: "Check",
				default: 1,
			},
			{
				fieldname: "enable_operations",
				label: __("Operations"),
				fieldtype: "Check",
				default: 1,
			},
			{
				fieldname: "enable_finances",
				label: __("Finances"),
				fieldtype: "Check",
				default: 1,
			},
		],
	});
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
					"Pick the free translations that your church reads, from the Free Use Bible API. We recommend the KJV. Each one downloads its text the first time someone reads it. Add more, or a translation that your church has a license for, later in Bible Translation.",
				),
			},
			{
				fieldname: "default_bible_translation",
				label: __("Default Translation"),
				fieldtype: "Select",
				description: __(
					"The Bible reader, bulletins and sermon slides use this translation unless you choose another one.",
				),
			},
		],
		onload: setup_bible_translation_picker,
	});
	frappe.setup.add_slide({
		name: "church_missionaries",
		title: __("Missionaries You Support"),
		icon: "fa fa-globe",
		help: __(
			"Add each missionary or missionary family your church supports, or leave this empty. They stay off the website until you tick Publish on each one.",
		),
		fields: [
			{
				fieldname: "missionaries",
				label: __("Missionaries"),
				fieldtype: "Table",
				cannot_add_rows: false,
				data: [],
				description: __(
					"Only applies while Missions is ticked on the Your Church step.",
				),
				fields: [
					{
						fieldname: "missionary_name",
						label: __("Name"),
						fieldtype: "Data",
						placeholder: __("The Garcia Family"),
						in_list_view: 1,
						columns: 3,
					},
					{
						fieldname: "agency",
						label: __("Agency"),
						fieldtype: "Data",
						in_list_view: 1,
						columns: 2,
					},
					{
						fieldname: "country",
						label: __("Country"),
						fieldtype: "Link",
						options: "Country",
						in_list_view: 1,
						columns: 2,
					},
					{
						fieldname: "email",
						label: __("Email"),
						fieldtype: "Data",
						options: "Email",
						in_list_view: 1,
						columns: 2,
					},
					{
						fieldname: "sensitive",
						label: __("Sensitive"),
						fieldtype: "Check",
						in_list_view: 1,
						columns: 1,
						description: __(
							"Serves where it is unsafe to be named. Never shown on the website.",
						),
					},
				],
			},
		],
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

	// A church that sets up in English starts with the recommended translation ticked.
	if (/^English/.test(frappe.wizard.values.language || "English")) {
		picker.set_options().then(() => {
			const recommended = picker._options.find(
				(option) => option.recommended,
			);
			if (recommended && !picker.get_value().length)
				picker.set_value([recommended.value]);
		});
	}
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
		description: frappe.utils.escape_html(
			entry.recommended
				? `${__("Recommended")}: ${description}`
				: description,
		),
		recommended: entry.recommended,
	};
}
