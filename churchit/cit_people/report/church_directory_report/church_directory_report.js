frappe.query_reports["Church Directory Report"] = {
	hide_name_column: true,

	after_datatable_render: function () {
		const self = frappe.query_reports["Church Directory Report"];
		setTimeout(function () {
			$(".report-wrapper").hide();
			if (self._report) {
				self._refresh_preview(self._report);
			}
		}, 0);
	},

	_directory_args: function (report) {
		const args = { church: report.get_filter_value("church") || null };
		for (const filter of report.filters) {
			if (filter.df.fieldtype !== "Check") continue;
			args[filter.df.fieldname] = filter.get_value() ? 1 : 0;
		}
		return args;
	},

	// Lays the check filters out in labelled columns, one per `group`.
	// Their descriptions show on hover (_describe_options), so the help text under each one is hidden.
	_group_options: function (report) {
		const $options = $(`<div class="directory-options">
			<style>
				.directory-options { display: flex; flex-wrap: wrap; gap: var(--margin-md) 40px; width: 100%; padding: var(--padding-sm) 0; }
				.directory-options .directory-option-heading { font-size: var(--text-sm); font-weight: 600; color: var(--text-muted); margin-bottom: var(--margin-xs); }
				#page-query-report .directory-options .frappe-control { width: auto; max-width: none; padding: 0; margin: 0; }
				.directory-options .checkbox { margin: 0; }
				.directory-options .checkbox label { padding: 1px 0; }
				.directory-options .help-box { display: none; }
			</style>
		</div>`).appendTo(report.page.page_form);
		const groups = {};
		for (const filter of report.filters) {
			const group = filter.df.group;
			if (!group) continue;
			if (!groups[group]) {
				groups[group] = $('<div class="directory-option-group"></div>')
					.append(
						$('<div class="directory-option-heading"></div>').text(
							group,
						),
					)
					.appendTo($options);
			}
			groups[group].append(filter.wrapper);
		}
	},

	// Frappe gives every filter a hover tooltip that repeats its label. Show the description instead.
	_describe_options: function (report) {
		for (const filter of report.filters) {
			if (!filter.df.description) continue;
			$(filter.wrapper)
				.tooltip("dispose")
				.attr("title", filter.df.description)
				.tooltip({ delay: { show: 600, hide: 100 }, trigger: "hover" });
		}
	},

	_refresh_preview: function (report) {
		const args = this._directory_args(report);
		frappe.call({
			method: "churchit.cit_people.report.church_directory_report.church_directory_report.get_directory_html",
			args: args,
			callback: function (r) {
				if (!r.message) return;
				if (!report._$preview) {
					report._$preview = $(
						'<iframe style="display:block;height:80vh;margin:var(--margin-md) var(--padding-md);width:calc(100% - 2 * var(--padding-md));border:1px solid var(--border-color);border-radius:var(--border-radius-md);"></iframe>',
					).insertAfter($(".report-wrapper"));
					report._$booklet_note = $(
						'<p class="text-muted small" style="padding: 0 var(--padding-md);"></p>',
					)
						.text(
							__(
								"To print the booklet, print double-sided and flip on the short edge. Keep the sheets in order, then fold the stack in half with the cover on the outside.",
							),
						)
						.insertBefore(report._$preview);
				}
				report._$booklet_note.toggle(Boolean(args.booklet_printing));
				report._$preview.one("load", function () {
					// The cover is 100vh of the frame: pin it to 80vh of the window before the frame grows.
					const cover = this.contentDocument.querySelector(".cover");
					if (cover)
						cover.style.minHeight = 0.8 * window.innerHeight + "px";
					// The root's own height, as scrollHeight never goes below the frame; plus the frame's border.
					const border = this.offsetHeight - this.clientHeight;
					this.style.height =
						this.contentDocument.documentElement.offsetHeight +
						border +
						"px";
				});
				report._$preview[0].srcdoc = r.message;
			},
		});
	},

	filters: [
		...church.report_filters().map((filter) => ({
			...filter,
			description: __(
				"Lists the people of this church, with its name on the cover. Leave it blank to include every church you can see.",
			),
		})),
		{
			fieldname: "members_only",
			label: __("Members Only"),
			fieldtype: "Check",
			default: 0,
			group: __("People"),
			description: __(
				"Leaves out everyone who is not a member, such as visitors and contacts.",
			),
		},
		{
			fieldname: "hide_non_active",
			label: __("Hide Non Active People"),
			fieldtype: "Check",
			default: 0,
			group: __("People"),
			description: __(
				"Leaves out everyone whose Status is not Active, along with their birthdays and anniversaries.",
			),
		},
		{
			fieldname: "group_by_family",
			label: __("Group by Family"),
			fieldtype: "Check",
			default: 1,
			group: __("People"),
			description: __(
				"Lists each family together, with the primary contact first. Untick it to list everyone by name instead.",
			),
		},
		{
			fieldname: "show_photos",
			label: __("Photos"),
			fieldtype: "Check",
			default: 0,
			group: __("Show"),
			description: __(
				"Shows each family's photo and each person's photo, where they have one.",
			),
		},
		{
			fieldname: "show_roles",
			label: __("Positions"),
			fieldtype: "Check",
			default: 0,
			group: __("Show"),
			description: __(
				"Shows the church positions each person holds today.",
			),
		},
		{
			fieldname: "show_group_names",
			label: __("Group Names"),
			fieldtype: "Check",
			default: 0,
			group: __("Show"),
			description: __(
				"Shows the groups each person belongs to, on a row under their name. Only active groups with Show in Directory ticked are named.",
			),
		},
		{
			fieldname: "show_membership",
			label: __("Membership"),
			fieldtype: "Check",
			default: 1,
			group: __("Show"),
			description: __(
				"Shows how each person is connected to the church, such as Member or Visitor.",
			),
		},
		{
			fieldname: "show_relationships",
			label: __("Family Relationships"),
			fieldtype: "Check",
			default: 1,
			group: __("Show"),
			description: __(
				"Shows each person's place in their family, such as Wife or Son.",
			),
		},
		{
			fieldname: "show_phone",
			label: __("Phone Numbers"),
			fieldtype: "Check",
			default: 1,
			group: __("Contact Details"),
			description: __(
				"Shows each family's primary phone number. A person whose own phone number differs gets it under their name.",
			),
		},
		{
			fieldname: "show_email",
			label: __("Emails"),
			fieldtype: "Check",
			default: 1,
			group: __("Contact Details"),
			description: __(
				"Shows each family's primary email address. A person whose own email address differs gets it under their name.",
			),
		},
		{
			fieldname: "show_address",
			label: __("Addresses"),
			fieldtype: "Check",
			default: 1,
			group: __("Contact Details"),
			description: __(
				"Shows each family's primary address. A person whose own address differs gets it under their name.",
			),
		},
		{
			fieldname: "show_birthdays",
			label: __("Birthday List"),
			fieldtype: "Check",
			default: 0,
			group: __("Extra Pages"),
			description: __(
				"Adds a list of birthdays near the end, in calendar order.",
			),
		},
		{
			fieldname: "show_anniversaries",
			label: __("Anniversary List"),
			fieldtype: "Check",
			default: 0,
			group: __("Extra Pages"),
			description: __(
				"Adds a list of wedding anniversaries near the end. A couple shares one line, such as John & Mary Smith.",
			),
		},
		{
			fieldname: "show_missionaries",
			label: __("Missionaries"),
			fieldtype: "Check",
			default: 0,
			group: __("Extra Pages"),
			description: __(
				"Adds a page of the current missionaries and their people, who are then left off the family pages. A Sensitive missionary shows no country, email or website.",
			),
		},
		{
			fieldname: "show_positions",
			label: __("Position List"),
			fieldtype: "Check",
			default: 0,
			group: __("Extra Pages"),
			description: __(
				"Adds a list of the church positions, with the people who hold each one today.",
			),
		},
		{
			fieldname: "include_notes_page",
			label: __("Notes Page"),
			fieldtype: "Check",
			default: 0,
			group: __("Extra Pages"),
			description: __("Adds a lined page for handwritten notes."),
		},
		{
			fieldname: "show_groups",
			label: __("Group List"),
			fieldtype: "Check",
			default: 0,
			group: __("Groups"),
			description: __(
				"Adds a list of the active groups that have Show in Directory ticked, with each name and description.",
			),
		},
		{
			fieldname: "show_group_members",
			label: __("Group Members"),
			fieldtype: "Check",
			default: 0,
			group: __("Groups"),
			depends_on: "eval:doc.show_groups",
			description: __(
				"Lists the members under each group that has Show in Directory ticked.",
			),
		},
		{
			fieldname: "show_group_roles",
			label: __("Member Roles"),
			fieldtype: "Check",
			default: 0,
			group: __("Groups"),
			depends_on: "eval:doc.show_groups && doc.show_group_members",
			description: __(
				"Shows each group member's role next to their name, such as Leader.",
			),
		},
		{
			fieldname: "show_church_image",
			label: __("Church Image on Cover"),
			fieldtype: "Check",
			default: 0,
			group: __("Printing"),
			description: __(
				"Prints the church's image, such as its logo, at the bottom of the cover.",
			),
		},
		{
			fieldname: "show_page_numbers",
			label: __("Page Numbers"),
			fieldtype: "Check",
			default: 0,
			group: __("Printing"),
			description: __("Numbers every page except the cover."),
		},
		{
			fieldname: "booklet_printing",
			label: __("Booklet"),
			fieldtype: "Check",
			default: 0,
			group: __("Printing"),
			description: __(
				"Lays the pages out as a half-size booklet, two on each side of a letter sheet, in folding order. Up to three Notes pages are added so the page count works.",
			),
		},
		{
			fieldname: "blank_back_cover",
			label: __("Blank Back Cover"),
			fieldtype: "Check",
			default: 0,
			group: __("Printing"),
			depends_on: "eval:!doc.booklet_printing",
			description: __(
				"Adds an empty last page, so nothing prints on the back cover.",
			),
		},
	],

	onload: function (report) {
		// The breadcrumbs read page_title again when they are rebuilt.
		report.page_title = __("Church Directory");
		report.page.set_title(report.page_title);
		frappe.query_reports["Church Directory Report"]._report = report;
		frappe.query_reports["Church Directory Report"]._group_options(report);
		frappe.query_reports["Church Directory Report"]._describe_options(
			report,
		);

		report.page.add_inner_button(__("Print Directory"), function () {
			const args =
				frappe.query_reports["Church Directory Report"]._directory_args(
					report,
				);
			window.open(
				"/api/method/churchit.cit_people.report.church_directory_report.church_directory_report.download_directory_pdf?" +
					$.param(args),
			);
		});
	},
};
