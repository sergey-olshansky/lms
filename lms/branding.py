"""Public branding shared by the login page, LMS and installed app."""


def site_name(value):
	if not value or value.strip().casefold() in {"frappe", "frappe learning", "frappe lms", "learning"}:
		return "MyTutor"
	return value


def site_icon(value):
	if not value or value.startswith("/assets/frappe/"):
		return "/assets/lms/frontend/learning.svg"
	return value


def login_context(context):
	if context.get("path") != "login":
		return

	context.app_name = site_name(context.get("app_name"))
	context.favicon = site_icon(context.get("favicon"))
	context.logo = site_icon(context.get("logo"))
	context.splash_image = site_icon(context.get("splash_image"))
	context.show_footer_on_login = False
