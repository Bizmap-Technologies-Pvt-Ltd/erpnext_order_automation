// WhatsApp buttons: "Order Packed" (Sales Order / Sales Invoice) and "Order Shipped" (Sales Invoice)
const BASE = "erpnext_order_automation.erpnext_order_app.packed_notify.";

function send_message(frm, method, label, force) {
	frappe.call({
		method: BASE + method,
		args: { doctype: frm.doctype, name: frm.doc.name, force: force ? 1 : 0 },
		freeze: true,
		freeze_message: __("Sending {0} WhatsApp...", [label]),
		callback: (r) => {
			if (r.exc || !r.message) return;
			if (r.message.status === "already_sent") {
				frappe.confirm(
					__("{0} was already sent for this document. Send it again to {1}?", [label, r.message.phone]),
					() => send_message(frm, method, label, true)
				);
				return;
			}
			frappe.show_alert({ message: __("{0} sent to {1}", [label, r.message.phone]), indicator: "green" });
			frm.reload_doc();
		},
	});
}

// Fields each message needs, checked in the browser before anything is sent.
// Mirrors packed_notify.py: the server still validates as a backstop.
function missing_fields(frm, method) {
	const d = frm.doc;
	const missing = [];
	if (frm.doctype === "Sales Invoice" && !(d.items || []).some((i) => i.sales_order)) {
		missing.push(__("Sales Order on the invoice items"));
	}
	if (method === "send_order_shipped") {
		const by_air = (d.pre_carriage_by || "").toUpperCase() === "BY AIR";
		const fallback = by_air ? d.custom_awb_no || d.bl_no : d.bl_no || d.custom_awb_no;
		if (!d.pre_carriage_by) missing.push(__("Pre Carriage by"));
		if (!(d.vessel_no || "").trim()) missing.push(__("Vessel No/Name"));
		if (!(d.custom_flight_no__vessel_no || fallback || "").trim()) missing.push(__("Flight No. / Vessel No."));
	}
	return missing;
}

function add_button(frm, method, label) {
	frm.add_custom_button(
		__(label),
		() => {
			if (frm.is_dirty()) {
				frappe.msgprint({
					title: __("Save first"),
					message: __("You have unsaved changes. Click Update, then send the {0} message.", [label]),
					indicator: "orange",
				});
				return;
			}
			const missing = missing_fields(frm, method);
			if (missing.length) {
				frappe.msgprint({
					title: __("Cannot send {0}", [label]),
					message:
						__("Please fill these fields on this invoice first:") +
						"<ul>" + missing.map((m) => `<li>${frappe.utils.escape_html(m)}</li>`).join("") + "</ul>",
					indicator: "red",
				});
				return;
			}
			frappe.confirm(
				__("Send the {0} WhatsApp message to {1}?", [label, frm.doc.customer_name || frm.doc.customer]),
				() => send_message(frm, method, label, false)
			);
		},
		__("WhatsApp")
	);
}

frappe.ui.form.on("Sales Order", {
	refresh(frm) {
		if (frm.doc.docstatus === 1) add_button(frm, "send_order_packed", "Order Packed");
	},
});

frappe.ui.form.on("Sales Invoice", {
	refresh(frm) {
		if (frm.doc.docstatus !== 1) return;
		add_button(frm, "send_order_packed", "Order Packed");
		add_button(frm, "send_order_shipped", "Order Shipped");
	},
});
