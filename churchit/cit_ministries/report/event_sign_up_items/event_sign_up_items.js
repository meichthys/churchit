frappe.query_reports["Event Sign-Up Items"] = {
	filters: [
		...church.report_filters(),
		{
			fieldname: "event",
			label: __("Event"),
			fieldtype: "Link",
			options: "Cit Event",
		},
		{
			fieldname: "item",
			label: __("Item"),
			fieldtype: "Link",
			options: "Cit Sign-Up Item",
		},
		{
			fieldname: "person",
			label: __("Person"),
			fieldtype: "Link",
			options: "Cit Person",
		},
	],
};

// Auto-apply event filter when report loads
frappe.after_ajax(() => {
	setTimeout(() => {
		// Get event from URL parameters if available
		const urlParams = new URLSearchParams(window.location.search);
		const eventParam = urlParams.get("event");

		if (eventParam) {
			// Find and set the event filter input
			const eventFilterInput = document.querySelector(
				'input[data-fieldname="event"]',
			);
			if (eventFilterInput) {
				eventFilterInput.value = eventParam;
				eventFilterInput.dispatchEvent(
					new Event("change", { bubbles: true }),
				);

				// Trigger report refresh
				const refreshBtn = document.querySelector(
					'button.btn-primary[data-label="Refresh"]',
				);
				if (refreshBtn) {
					refreshBtn.click();
				}
			}
		}
	}, 500);
});
