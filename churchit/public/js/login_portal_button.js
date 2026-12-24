// Lets a user on /login choose the desk or the member portal as the landing
// page. Frappe's login.js redirects to the URL's ?redirect-to= after a
// successful login, so this adds a second submit button that sets that query
// to /portal before the form submits. The existing Continue button is renamed
// to name its destination, and reverts any redirect-to that this script set
// so a user who changes their mind still lands on the desk. A page that sent
// the user here, such as Give or the one that connects another app, gets them
// back, so there is nothing to choose.
(function () {
	if (window.location.pathname !== "/login") return;

	function enhance() {
		const forms = document.querySelectorAll("form.form-login");
		forms.forEach(function (form) {
			const deskBtn = form.querySelector("button.es-button[type=submit]");
			if (!deskBtn || deskBtn.dataset.churchitEnhanced) return;
			deskBtn.dataset.churchitEnhanced = "1";

			deskBtn.textContent = __("Continue to Desk");

			const portalBtn = document.createElement("button");
			portalBtn.type = "submit";
			portalBtn.className = "es-button w-full";
			// matches frappe's login.show_loading selector so the spinner lands
			// on this button when it is clicked, not on the Desk one above
			portalBtn.setAttribute("data-variant", "solid");
			portalBtn.textContent = __("Continue to Member Portal");
			deskBtn.insertAdjacentElement("afterend", portalBtn);

			let setByUs = false;
			portalBtn.addEventListener("click", function () {
				const url = new URL(window.location.href);
				url.searchParams.set("redirect-to", "/portal");
				window.history.replaceState(null, "", url);
				setByUs = true;
			});
			deskBtn.addEventListener("click", function () {
				if (!setByUs) return;
				const url = new URL(window.location.href);
				if (url.searchParams.get("redirect-to") === "/portal") {
					url.searchParams.delete("redirect-to");
					window.history.replaceState(null, "", url);
				}
				setByUs = false;
			});
		});
	}

	// While the sample data is loaded, as on the public demo, fill in its demo login,
	// so a visitor does not have to find the credentials in the README.
	function fill_demo_login() {
		const email = document.getElementById("login_email");
		const password = document.getElementById("login_password");
		if (!email || !password || email.value || password.value) return;
		frappe
			.call({
				method: "churchit.setup.sample_data.get_demo_login",
				type: "GET",
			})
			.then((r) => {
				const login = r.message || {};
				if (!login.email || email.value || password.value) return;
				email.value = login.email;
				password.value = login.password;
				const note = document.createElement("p");
				note.className = "text-base text-ink-gray-5 mb-0";
				note.textContent = __(
					"This is a demo site. The demo login is filled in for you.",
				);
				email
					.closest("form")
					.insertAdjacentElement("beforebegin", note);
			});
	}

	function start() {
		const params = new URLSearchParams(window.location.search);
		if (!params.has("redirect-to")) enhance();
		fill_demo_login();
	}

	if (document.readyState === "loading") {
		document.addEventListener("DOMContentLoaded", start);
	} else {
		start();
	}
})();
