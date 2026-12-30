// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

// /desk opens Frappe's Apps screen. When its only tile is Churchit, open what the tile opens
// instead. /desk/desktop still shows the screen.
(function () {
	const router = frappe.router;
	if (!router || !router.re_route) return;

	function only_tile_route() {
		const { setup_complete, home_page } = frappe.boot;
		if (!setup_complete || home_page !== "desktop") return null;

		const get_apps = frappe.utils.get_apps_screen_apps;
		const sidebar = frappe.app && frappe.app.sidebar;
		if (!get_apps || !sidebar || !sidebar.app_landing_route) return null;

		const apps = get_apps.call(frappe.utils);
		if (apps.length !== 1 || apps[0].app_name !== "churchit") return null;

		// A route back to /desk would loop.
		const route = sidebar.app_landing_route(apps[0]);
		return route && route.startsWith("/desk/") ? route : null;
	}

	const re_route = router.re_route.bind(router);
	router.re_route = function (sub_path) {
		const route = sub_path === "" ? only_tile_route() : null;
		if (!route) return re_route(sub_path);

		// Replace /desk in the history, so that Back does not return to it and get sent on again.
		frappe.route_flags.replace_route = true;
		frappe.set_route(route);
		return true;
	};
})();
