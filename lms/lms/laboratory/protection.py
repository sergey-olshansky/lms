import frappe

WRITER = object()


def guard_quiz(doc, method=None):
	if doc.flags.get("from_laboratory") is WRITER:
		return
	original = doc.get_doc_before_save()
	origin = original.get("laboratory_origin") if original else None
	if origin == "sample":
		frappe.throw("Эталонный образец доступен только для чтения.", frappe.PermissionError)
	doc.laboratory_origin = origin


def guard_question(doc, method=None):
	if doc.doctype == "LMS Question" and doc.is_new():
		return
	parent = doc.parent if doc.doctype == "LMS Quiz Question" else None
	if parent:
		locked = frappe.db.get_value("LMS Quiz", parent, "laboratory_origin") == "sample"
	else:
		locked = frappe.db.sql(
			"""SELECT 1 FROM `tabLMS Quiz Question` item
          JOIN `tabLMS Quiz` quiz ON quiz.name=item.parent
          WHERE item.question=%s AND quiz.laboratory_origin='sample' LIMIT 1""",
			(doc.name,),
		)
	if locked:
		frappe.throw("Нельзя изменить задание эталонного образца.", frappe.PermissionError)
