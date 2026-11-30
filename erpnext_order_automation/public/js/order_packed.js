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

function add_button(frm, method, label) {
	frm.add_custom_button(
		__(label),
		() =>
			frappe.confirm(
				__("Send the {0} WhatsApp message to {1}?", [label, frm.doc.customer_name || frm.doc.customer]),
				() => send_message(frm, method, label, false)
			),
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
