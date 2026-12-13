// The native website login handler reads last_visited before redirect-to.
// Keep explicit return URLs authoritative, including links opened on mobile.
if (location.pathname.replace(/\/$/, "") === "/login" &&
	new URLSearchParams(location.search).has("redirect-to")) {
	try {
		localStorage.removeItem("last_visited");
	} catch {
		// Storage can be disabled in private browsing.
	}
}
