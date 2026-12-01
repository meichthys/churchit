// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

frappe.ui.form.on("Missionary", {
	refresh(frm) {
		if (frm.doc.sensitive && frm.doc.publish) {
			frm.set_intro(
				__(
					"This missionary is sensitive and published on the public website. Check that nothing sensitive shows there.",
				),
				"red",
			);
		} else if (frm.doc.sensitive) {
			frm.set_intro(
				__(
					"This missionary is sensitive. Do not share their details outside the church.",
				),
				"yellow",
			);
		} else if (frm.doc.publish) {
			frm.set_intro(
				__("This missionary is published on the public website."),
				"blue",
			);
		}

		const grid = frm.fields_dict.people.grid;
		// Frappe prepends custom buttons; append so "Add row" stays first.
		grid.add_custom_button(__("Add Family"), () => {
			frappe.prompt(
				{
					fieldtype: "Link",
					fieldname: "family",
					label: __("Family"),
					options: "Family",
					reqd: 1,
				},
				(values) => add_family(frm, values.family),
				__("Add Family"),
				__("Add"),
			);
		}).appendTo(grid.grid_buttons);
	},

	// Picking a Map Address replaces the pin. The user chose this address, so a
	// manually placed pin is replaced too; clearing the address leaves the pin alone.
	location_address(frm) {
		if (!frm.doc.location_address) return;

		frappe
			.xcall("churchit.church_people.geocoding.get_address_coordinates", {
				address: frm.doc.location_address,
			})
			.then((coordinates) => {
				// No answer while address lookups are off.
				if (!coordinates) return;
				const [latitude, longitude] = coordinates;
				if (!latitude && !longitude) {
					frappe.msgprint(__("Address could not be geocoded."));
					return;
				}
				frm.set_value(
					"geolocation",
					point_geojson(latitude, longitude),
				);
			});
	},
});

function point_geojson(latitude, longitude) {
	return JSON.stringify({
		type: "FeatureCollection",
		features: [
			{
				type: "Feature",
				geometry: { type: "Point", coordinates: [longitude, latitude] },
				properties: {},
			},
		],
	});
}

function add_family(frm, family) {
	frm.call("add_family", { family }).then(async (r) => {
		const added = r.message || [];
		// Rows from the server carry Person IDs; fetch titles so the grid shows names.
		await Promise.all(
			added.map((person) =>
				frappe.utils.fetch_link_title("Person", person),
			),
		);
		frm.refresh_field("people");
		// Syncing the server's copy leaves a saved form looking unchanged.
		if (added.length) frm.dirty();
		frappe.show_alert({
			message: added.length
				? __("{0} family member(s) added", [added.length])
				: __("Everyone in this family is already listed"),
			indicator: added.length ? "green" : "blue",
		});
	});
}
