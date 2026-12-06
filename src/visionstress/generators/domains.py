"""Business-realistic vocabularies for chart and flowchart generation."""

BAR_DOMAINS = [
    {
        "title": "Revenue by Region",
        "magnitudes": [200, 500, 1000],
        "x_label": "Region",
        "y_label": "Revenue (USD thousands)",
        "measure": "revenue",  # grammatical noun phrase used in question text
        "unit": "USD thousands",
        "categories": ["North", "South", "East", "West", "Central", "Pacific", "Atlantic", "Mountain"],
    },
    {
        "title": "Units Sold by Product",
        "magnitudes": [100, 200, 500, 1000],
        "x_label": "Product",
        "y_label": "Units sold",
        "measure": "number of units sold",  # grammatical noun phrase used in question text
        "unit": "units",
        "categories": ["Alpha", "Bravo", "Cobalt", "Delta", "Echo", "Falcon", "Granite", "Helix"],
    },
    {
        "title": "Support Tickets by Team",
        "magnitudes": [50, 100, 200],
        "x_label": "Team",
        "y_label": "Tickets",
        "measure": "number of support tickets",  # grammatical noun phrase used in question text
        "unit": "tickets",
        "categories": ["Billing", "Network", "Mobile", "Payments", "Identity", "Search", "Storage", "Data"],
    },
    {
        "title": "Monthly Signups",
        "magnitudes": [200, 500, 1000],
        "x_label": "Month",
        "y_label": "New signups",
        "measure": "number of new signups",  # grammatical noun phrase used in question text
        "unit": "signups",
        "categories": ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug"],
        "ordered": True,
    },
    {
        "title": "Headcount by Department",
        "magnitudes": [50, 100, 200],
        "x_label": "Department",
        "y_label": "Employees",
        "measure": "headcount",  # grammatical noun phrase used in question text
        "unit": "employees",
        "categories": ["Sales", "Finance", "Legal", "Research", "Design", "Marketing", "Operations", "Support"],
    },
    {
        "title": "Warehouse Shipments",
        "magnitudes": [100, 200, 500],
        "x_label": "Warehouse",
        "y_label": "Shipments",
        "measure": "number of shipments",  # grammatical noun phrase used in question text
        "unit": "shipments",
        "categories": ["Austin", "Boston", "Chicago", "Denver", "Phoenix", "Seattle", "Tampa", "Omaha"],
    },
]

# Bar categories that never appear in a chart; used for unanswerable questions.
ABSENT_CATEGORY_POOL = ["Nordic", "Zenith", "Quantum", "Legacy", "Orbit", "Summit", "Harbor", "Vertex"]

LINE_DOMAINS = [
    {
        "title": "Monthly Active Users",
        "magnitudes": [80, 120, 300, 600],
        "x_label": "Month",
        "y_label": "Users (thousands)",
        "measure": "number of active users",  # grammatical noun phrase used in question text
        "unit": "thousand users",
        "periods": ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"],
        "series": ["Web", "iOS", "Android"],
    },
    {
        "title": "Quarterly Operating Margin",
        "magnitudes": [30, 50, 80],
        "x_label": "Quarter",
        "y_label": "Margin (%)",
        "measure": "operating margin",  # grammatical noun phrase used in question text
        "unit": "percent",
        "periods": ["Q1-23", "Q2-23", "Q3-23", "Q4-23", "Q1-24", "Q2-24", "Q3-24", "Q4-24"],
        "series": ["Retail", "Wholesale", "Online"],
    },
    {
        "title": "Average Response Time",
        "magnitudes": [200, 400, 800],
        "x_label": "Week",
        "y_label": "Response time (ms)",
        "measure": "average response time",  # grammatical noun phrase used in question text
        "unit": "ms",
        "periods": ["W1", "W2", "W3", "W4", "W5", "W6", "W7", "W8", "W9", "W10"],
        "series": ["API", "Checkout", "Search"],
    },
    {
        "title": "Annual Energy Consumption",
        "magnitudes": [40, 80, 120, 300],
        "x_label": "Year",
        "y_label": "Energy (GWh)",
        "measure": "energy consumption",  # grammatical noun phrase used in question text
        "unit": "GWh",
        "periods": ["2016", "2017", "2018", "2019", "2020", "2021", "2022", "2023", "2024"],
        "series": ["Plant A", "Plant B", "Plant C"],
    },
]

# Each decision is (question, side step taken on its "No" branch, anchor step). The anchor is the main-flow
# step that produces the information the decision checks; the generator always includes it and places the
# decision directly after it, so every chart reads as a plausible process ("Run Unit Tests -> Tests passing?").
# The "Yes" branch continues the main flow; the "No" branch is the remediation / exception path.
FLOW_DOMAINS = [
    {
        "title": "Order Processing",
        "start": "Receive Order",
        "steps": ["Validate Order", "Screen for Fraud", "Check Inventory", "Reserve Stock", "Charge Payment",
                  "Pack Items", "Verify Address", "Print Label", "Ship Order", "Send Confirmation"],
        "decisions": [
            ("Order valid?", "Notify Customer", "Validate Order"),
            ("Fraud check clear?", "Manual Review", "Screen for Fraud"),
            ("In stock?", "Backorder Item", "Check Inventory"),
            ("Payment approved?", "Retry Payment", "Charge Payment"),
            ("Address verified?", "Request Address", "Verify Address"),
        ],
        "ends": ["Order Complete", "Order Cancelled", "Order On Hold"],
    },
    {
        "title": "Loan Approval",
        "start": "Submit Application",
        "steps": ["Verify Identity", "Pull Credit Report", "Assess Income", "Calculate Risk", "Underwrite Loan",
                  "Prepare Contract", "Sign Contract", "Disburse Funds", "Schedule Payments", "Close File"],
        "decisions": [
            ("Identity confirmed?", "Request Documents", "Verify Identity"),
            ("Credit score OK?", "Senior Review", "Pull Credit Report"),
            ("Income sufficient?", "Offer Lower Amount", "Assess Income"),
            ("Risk acceptable?", "Escalate Case", "Calculate Risk"),
            ("Collateral on file?", "Collect Collateral", "Underwrite Loan"),
        ],
        "ends": ["Loan Funded", "Application Declined", "Application Withdrawn"],
    },
    {
        "title": "Incident Response",
        "start": "Alert Triggered",
        "steps": ["Acknowledge Alert", "Assess Impact", "Classify Severity", "Gather Logs", "Identify Root Cause",
                  "Apply Fix", "Verify Recovery", "Notify Stakeholders", "Write Postmortem", "Close Incident"],
        "decisions": [
            ("Impact contained?", "Update Status Page", "Assess Impact"),
            ("Severity low?", "Escalate to Director", "Classify Severity"),
            ("Known issue?", "Page On-call Lead", "Gather Logs"),
            ("Hotfix possible?", "Roll Back Release", "Identify Root Cause"),
            ("Fix successful?", "Reopen Investigation", "Verify Recovery"),
        ],
        "ends": ["Incident Resolved", "Incident Escalated", "False Alarm Closed"],
    },
    {
        "title": "Employee Onboarding",
        "start": "Offer Accepted",
        "steps": ["Collect Documents", "Verify Work Permit", "Run Background Check", "Create Accounts",
                  "Assign Laptop", "Schedule Orientation", "Assign Mentor", "Complete Training", "First Review",
                  "Confirm Probation"],
        "decisions": [
            ("Documents complete?", "Request Missing Forms", "Collect Documents"),
            ("Work permit valid?", "Start Visa Process", "Verify Work Permit"),
            ("Background clear?", "HR Escalation", "Run Background Check"),
            ("On-site role?", "Ship Equipment", "Assign Laptop"),
            ("Training passed?", "Repeat Training", "Complete Training"),
        ],
        "ends": ["Onboarding Complete", "Offer Rescinded", "Start Postponed"],
    },
    {
        "title": "Software Deployment",
        "start": "Merge Request",
        "steps": ["Run Unit Tests", "Build Artifact", "Scan Dependencies", "Deploy to Staging",
                  "Run Smoke Tests", "Approve Release", "Deploy Canary", "Monitor Metrics", "Full Rollout",
                  "Tag Release"],
        "decisions": [
            ("Tests passing?", "Fix Build", "Run Unit Tests"),
            ("Security scan clean?", "Patch Dependency", "Scan Dependencies"),
            ("Staging healthy?", "Open Bug Ticket", "Run Smoke Tests"),
            ("Change approved?", "Request Approval", "Approve Release"),
            ("Canary healthy?", "Roll Back Canary", "Monitor Metrics"),
        ],
        "ends": ["Release Live", "Release Aborted", "Release Deferred"],
    },
]

BAR_COLORS = ["#4C72B0", "#55A868", "#C44E52", "#8172B2", "#CCB974", "#64B5CD", "#DD8452"]
LINE_COLORS = ["#1f77b4", "#d62728", "#2ca02c", "#9467bd", "#ff7f0e"]
