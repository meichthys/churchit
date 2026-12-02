// Lets a user on /login choose the desk or the member portal as the landing
// page. Frappe's login.js redirects to the URL's ?redirect-to= after a
// successful login, so this adds a second submit button that sets that query
// to /portal before the form submits. The existing Continue button is renamed
// to name its destination, and reverts any redirect-to that this script set
// so a user who changes their mind still lands on the desk.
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

	if (document.readyState === "loading") {
		document.addEventListener("DOMContentLoaded", enhance);
	} else {
		enhance();
	}
})();
