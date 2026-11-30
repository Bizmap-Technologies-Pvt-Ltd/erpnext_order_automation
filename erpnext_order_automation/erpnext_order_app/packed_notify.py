"""Order Packed / Order Shipped WhatsApp messages, sent manually from buttons.

The buttons on a submitted Sales Order / Sales Invoice (Order Packed) and on a
submitted Sales Invoice (Order Shipped) post to n8n webhooks, which send the
bot.space templates:

* /webhook/order-packed  -> b2b_order_packed_utility
    {{1}} Sales Order number
* /webhook/order-shipped -> b2b_order_shipped_utility
    {{1}} Sales Order number  {{2}} mode of transport (By Air / By Sea ...)
    {{3}} flight / vessel     {{4}} AWB no. (air) or BL no. (sea)

Nothing here runs automatically. Marketplace (Unicommerce / Shopify) documents are
refused, and a document that was already sent asks for confirmation before
sending again. Every send is recorded as a comment on the document.
"""

import re

import frappe
import requests
from frappe import _

PACKED_WEBHOOK = "https://n8n.bizmap.in/webhook/order-packed"
SHIPPED_WEBHOOK = "https://n8n.bizmap.in/webhook/order-shipped"
PACKED_PREFIX = "Order Packed WhatsApp sent"
SHIPPED_PREFIX = "Order Shipped WhatsApp sent"

MODE_TEXT = {"Air": "By Air", "Ship": "By Sea", "Road": "By Road", "Rail": "By Rail"}


def _is_marketplace(doc) -> bool:
	return bool(
		doc.get("custom_is_unicommerce")
		or doc.get("unicommerce_order_code")
		or doc.get("unicommerce_channel_id")
	)


def _sales_order_name(doc) -> str:
	"""The Sales Order number: the order itself, or the first one the invoice bills (B2B is 1:1)."""
	if doc.doctype == "Sales Order":
		return doc.name
	for item in doc.get("items") or []:
		if item.get("sales_order"):
			return item.sales_order
	return ""


def _phone(doc) -> str:
	so_name = _sales_order_name(doc)
	so = frappe.db.get_value("Sales Order", so_name, ["contact_mobile", "contact_phone"], as_dict=True) if so_name else None
	candidates = [so.contact_mobile if so else None, doc.get("contact_mobile"), so.contact_phone if so else None]
	return next((str(p).strip() for p in candidates if p and str(p).strip()), "")


def _already_sent(doc, prefix) -> bool:
	return bool(
		frappe.db.exists(
			"Comment",
			{
				"reference_doctype": doc.doctype,
				"reference_name": doc.name,
				"comment_type": "Info",
				"content": ["like", f"{prefix}%"],
			},
		)
	)


def _clean(value) -> str:
	"""WhatsApp template values cannot hold new lines, tabs or runs of spaces."""
	return re.sub(r"\s+", " ", str(value or "")).strip()


def post_webhook(url: str, phone: str, variables: list, reference: str, label: str) -> dict:
	"""POST one message to n8n. Raises a readable error on failure."""
	try:
		response = requests.post(
			url,
			json={"phone": phone, "variables": variables, "reference": reference},
			timeout=20,
		)
	except Exception:
		frappe.log_error(frappe.get_traceback(), f"{label} Webhook Exception")
		frappe.throw(_("Could not reach the WhatsApp service. Please try again."))

	if not 200 <= response.status_code < 300:
		frappe.log_error(
			f"Reference: {reference}\nVariables: {variables}\nStatus: {response.status_code}\nResponse: {response.text}",
			f"{label} Webhook Failed",
		)
		frappe.throw(_("WhatsApp service rejected the message (status {0}).").format(response.status_code))

	return response.json() if response.content else {}


def post_order_packed(phone: str, sales_order: str, reference: str = "") -> dict:
	return post_webhook(PACKED_WEBHOOK, phone, [sales_order], reference, "Order Packed")


def post_order_shipped(phone: str, variables: list, reference: str = "") -> dict:
	return post_webhook(SHIPPED_WEBHOOK, phone, variables, reference, "Order Shipped")


def build_shipped_variables(doc) -> list:
	"""[order no., mode, flight / vessel, AWB or BL]. Throws naming whatever is missing."""
	mode_raw = _clean(doc.get("mode_of_transport"))
	mode = MODE_TEXT.get(mode_raw, "")
	order_no = _sales_order_name(doc)
	vessel = _clean(doc.get("vessel_no"))
	awb = _clean(doc.get("custom_awb_no"))
	bl = _clean(doc.get("bl_no"))
	# air: AWB first, sea (and everything else): BL first; use the other if the first is empty
	reference_no = (awb or bl) if mode_raw == "Air" else (bl or awb)

	missing = [
		label
		for label, value in (
			(_("Sales Order on the invoice"), order_no),
			(_("Mode of Transport"), mode),
			(_("Vessel No/Name"), vessel),
			(_("AWB No (air) / BL No (sea)"), reference_no),
		)
		if not value
	]
	if missing:
		frappe.throw(_("Cannot send Order Shipped. Missing: {0}").format(", ".join(missing)))
	return [order_no, mode, vessel, reference_no]


def _checked_doc(doctype, name, allowed):
	if doctype not in allowed:
		frappe.throw(_("Not available for {0}.").format(_(doctype)))
	doc = frappe.get_doc(doctype, name)
	if not frappe.has_permission(doctype, "write", doc):
		frappe.throw(_("You do not have permission to send this message."), frappe.PermissionError)
	if doc.docstatus != 1:
		frappe.throw(_("Submit the {0} first.").format(_(doctype)))
	if _is_marketplace(doc):
		frappe.throw(_("Marketplace (Unicommerce / Shopify) orders do not get this message."))
	phone = _phone(doc)
	if not phone:
		frappe.throw(_("No WhatsApp number found on this document or its Sales Order."))
	return doc, phone


@frappe.whitelist()
def send_order_packed(doctype, name, force=0):
	doc, phone = _checked_doc(doctype, name, ("Sales Order", "Sales Invoice"))
	order_no = _sales_order_name(doc)
	if not order_no:
		frappe.throw(_("No Sales Order is linked to this invoice."))

	if _already_sent(doc, PACKED_PREFIX) and not frappe.utils.cint(force):
		return {"status": "already_sent", "phone": phone}

	post_order_packed(phone, order_no, reference=f"{doctype} {name}")
	doc.add_comment("Info", f"{PACKED_PREFIX} to {phone} for {order_no} by {frappe.session.user}.")
	return {"status": "sent", "phone": phone}


@frappe.whitelist()
def send_order_shipped(doctype, name, force=0):
	doc, phone = _checked_doc(doctype, name, ("Sales Invoice",))
	variables = build_shipped_variables(doc)

	if _already_sent(doc, SHIPPED_PREFIX) and not frappe.utils.cint(force):
		return {"status": "already_sent", "phone": phone}

	post_order_shipped(phone, variables, reference=f"{doctype} {name}")
	doc.add_comment(
		"Info",
		f"{SHIPPED_PREFIX} to {phone} by {frappe.session.user}: {' | '.join(variables)}",
	)
	return {"status": "sent", "phone": phone}
