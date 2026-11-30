app_name = "erpnext_order_automation"
app_title = "ERPNext Order App"
app_publisher = "Bizmap"
app_description = "order automation app"
app_email = "jignesh@bizmap.com"
app_license = "mit"

# Apps
# ------------------

required_apps = ["erpnext", "otp_generation"]

# Each item in the list will be shown as an app in the apps page
# add_to_apps_screen = [
# 	{
# 		"name": "erpnext_order_automation",
# 		"logo": "/assets/erpnext_order_automation/logo.png",
# 		"title": "ERPNext Order App",
# 		"route": "/erpnext_order_automation",
# 		"has_permission": "erpnext_order_automation.api.permission.has_app_permission"
# 	}
# ]

# Includes in <head>
# ------------------

# include js, css files in header of desk.html
# app_include_css = "/assets/erpnext_order_automation/css/erpnext_order_automation.css"
# app_include_js = "/assets/erpnext_order_automation/js/erpnext_order_automation.js"

# include js, css files in header of web template
# web_include_css = "/assets/erpnext_order_automation/css/erpnext_order_automation.css"
# web_include_js = "/assets/erpnext_order_automation/js/erpnext_order_automation.js"

# include custom scss in every website theme (without file extension ".scss")
# website_theme_scss = "erpnext_order_automation/public/scss/website"

# include js, css files in header of web form
# webform_include_js = {"doctype": "public/js/doctype.js"}
# webform_include_css = {"doctype": "public/css/doctype.css"}

# include js in page
# page_js = {"page" : "public/js/file.js"}

# include js in doctype views
# doctype_js = {"doctype" : "public/js/doctype.js"}
doctype_js = {
    "Sales Order": ["public/js/sales_order.js", "public/js/order_packed.js"],
    "Sales Invoice": "public/js/order_packed.js",
}
# doctype_list_js = {"doctype" : "public/js/doctype_list.js"}
# doctype_tree_js = {"doctype" : "public/js/doctype_tree.js"}
# doctype_calendar_js = {"doctype" : "public/js/doctype_calendar.js"}

# Svg Icons
# ------------------
# include app icons in desk
# app_include_icons = "erpnext_order_automation/public/icons.svg"

# Home Pages
# ----------

# application home page (will override Website Settings)
# home_page = "login"

# website user home page (by Role)
# role_home_page = {
# 	"Role": "home_page"
# }

# Generators
# ----------

# automatically create page for each record of this doctype
# website_generators = ["Web Page"]

# Jinja
# ----------

# add methods and filters to jinja environment
# jinja = {
# 	"methods": "erpnext_order_automation.utils.jinja_methods",
# 	"filters": "erpnext_order_automation.utils.jinja_filters"
# }

# Installation
# ------------

# before_install = "erpnext_order_automation.install.before_install"
# after_install = "erpnext_order_automation.install.after_install"

# Uninstallation
# ------------

# before_uninstall = "erpnext_order_automation.uninstall.before_uninstall"
# after_uninstall = "erpnext_order_automation.uninstall.after_uninstall"

# Integration Setup
# ------------------
# To set up dependencies/integrations with other apps
# Name of the app being installed is passed as an argument

# before_app_install = "erpnext_order_automation.utils.before_app_install"
# after_app_install = "erpnext_order_automation.utils.after_app_install"

# Integration Cleanup
# -------------------
# To clean up dependencies/integrations with other apps
# Name of the app being uninstalled is passed as an argument

# before_app_uninstall = "erpnext_order_automation.utils.before_app_uninstall"
# after_app_uninstall = "erpnext_order_automation.utils.after_app_uninstall"

# Desk Notifications
# ------------------
# See frappe.core.notifications.get_notification_config

# notification_config = "erpnext_order_automation.notifications.get_notification_config"

# Permissions
# -----------
# Permissions evaluated in scripted ways

# permission_query_conditions = {
# 	"Event": "frappe.desk.doctype.event.event.get_permission_query_conditions",
# }
#
# has_permission = {
# 	"Event": "frappe.desk.doctype.event.event.has_permission",
# }

# DocType Class
# ---------------
# Override standard doctype classes

# override_doctype_class = {
# 	"ToDo": "custom_app.overrides.CustomToDo"
# }

# Document Events
# ---------------
# Hook on document methods and events

doc_events = {
    "Sales Order": {
        "on_submit": "erpnext_order_automation.erpnext_order_app.doctype.order_confirmation.order_confirmation.send_order_confirmation"
    }
}

# Customer confirmation page: /order-confirmation/<secure key or name> (www/order-confirmation.html)
website_route_rules = [
    {"from_route": "/order-confirmation/<name>", "to_route": "order-confirmation"},
]

after_migrate = [
    "erpnext_order_automation.erpnext_order_app.risk.setup_custom_fields",
    "erpnext_order_automation.erpnext_order_app.skip_confirmation.setup_custom_fields",
]

# Scheduled Tasks
# ---------------

scheduler_events = {
    # DB-IP Lite + VPN lists for the order confirmation risk check (new DB-IP file monthly)
    "monthly_long": [
        "erpnext_order_automation.erpnext_order_app.risk.update_risk_data",
    ],
}

# scheduler_events = {
# 	"all": [
# 		"erpnext_order_automation.tasks.all"
# 	],
# 	"daily": [
# 		"erpnext_order_automation.tasks.daily"
# 	],
# 	"hourly": [
# 		"erpnext_order_automation.tasks.hourly"
# 	],
# 	"weekly": [
# 		"erpnext_order_automation.tasks.weekly"
# 	],
# 	"monthly": [
# 		"erpnext_order_automation.tasks.monthly"
# 	],
# }

# Testing
# -------

# before_tests = "erpnext_order_automation.install.before_tests"

# Overriding Methods
# ------------------------------
#
# override_whitelisted_methods = {
# 	"frappe.desk.doctype.event.event.get_events": "erpnext_order_automation.event.get_events"
# }
#

fixtures = [
    {
        "doctype": "Client Script",
        "filters": [
            [
                "name",
                "in",
                [
                    "Order Conformation contact filter",
                    "Order Confirmation Whatsapp Msg",
                ],
            ]
        ],
    },
    {
        "doctype": "Custom Field",
        "filters": [
            [
                "name",
                "in",
                [
                    "Order Confirmation-custom_whatsapp_message_sent",
                    "Order Confirmation-custom_shipping_terms",
                    "Order Confirmation-custom_current_date",
                    "Order Confirmation-custom_time",
                    "Sales Order-custom_order_confirm_via_otp",
                    "Sales Order-custom_current_date",
                    "Sales Order-custom_time",
                    "Sales Order-custom_is_unicommerce",
                ],
            ]
        ],
    },
    {
        "doctype": "Web Page",
        "filters": [
            [
                "name",
                "in",
                [
                    "orderr-conformationn",
                ],
            ]
        ],
    },
]


# each overriding function accepts a `data` argument;
# generated from the base implementation of the doctype dashboard,
# along with any modifications made in other Frappe apps
# override_doctype_dashboards = {
# 	"Task": "erpnext_order_automation.task.get_dashboard_data"
# }

# exempt linked doctypes from being automatically cancelled
#
# auto_cancel_exempted_doctypes = ["Auto Repeat"]

# Ignore links to specified DocTypes when deleting documents
# -----------------------------------------------------------

# ignore_links_on_delete = ["Communication", "ToDo"]

# Request Events
# ----------------
# before_request = ["erpnext_order_automation.utils.before_request"]
# after_request = ["erpnext_order_automation.utils.after_request"]

# Job Events
# ----------
# before_job = ["erpnext_order_automation.utils.before_job"]
# after_job = ["erpnext_order_automation.utils.after_job"]

# User Data Protection
# --------------------

# user_data_fields = [
# 	{
# 		"doctype": "{doctype_1}",
# 		"filter_by": "{filter_by}",
# 		"redact_fields": ["{field_1}", "{field_2}"],
# 		"partial": 1,
# 	},
# 	{
# 		"doctype": "{doctype_2}",
# 		"filter_by": "{filter_by}",
# 		"partial": 1,
# 	},
# 	{
# 		"doctype": "{doctype_3}",
# 		"strict": False,
# 	},
# 	{
# 		"doctype": "{doctype_4}"
# 	}
# ]

# Authentication and authorization
# --------------------------------

# auth_hooks = [
# 	"erpnext_order_automation.auth.validate"
# ]

# Automatically update python controller files with type annotations for this app.
# export_python_type_annotations = True

# default_log_clearing_doctypes = {
# 	"Logging DocType Name": 30  # days to retain logs
# }

