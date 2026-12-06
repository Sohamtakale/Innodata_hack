"""Business-realistic vocabularies for chart and flowchart generation."""

BAR_DOMAINS = [
    {
        "title": "Revenue by Region",
        "magnitudes": [200, 500, 1000],
        "x_label": "Region",
        "y_label": "Revenue (USD thousands)",
        "unit": "USD thousands",
        "categories": ["North", "South", "East", "West", "Central", "Pacific", "Atlantic", "Mountain"],
    },
    {
        "title": "Units Sold by Product",
        "magnitudes": [100, 200, 500, 1000],
        "x_label": "Product",
        "y_label": "Units sold",
        "unit": "units",
        "categories": ["Alpha", "Bravo", "Cobalt", "Delta", "Echo", "Falcon", "Granite", "Helix"],
    },
    {
        "title": "Support Tickets by Team",
        "magnitudes": [50, 100, 200],
        "x_label": "Team",
        "y_label": "Tickets",
        "unit": "tickets",
        "categories": ["Billing", "Network", "Mobile", "Payments", "Identity", "Search", "Storage", "Data"],
    },
    {
        "title": "Monthly Signups",
        "magnitudes": [200, 500, 1000],
        "x_label": "Month",
        "y_label": "New signups",
        "unit": "signups",
        "categories": ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug"],
        "ordered": True,
    },
    {
        "title": "Headcount by Department",
        "magnitudes": [50, 100, 200],
        "x_label": "Department",
        "y_label": "Employees",
        "unit": "employees",
        "categories": ["Sales", "Finance", "Legal", "Research", "Design", "Marketing", "Operations", "Support"],
    },
    {
        "title": "Warehouse Shipments",
        "magnitudes": [100, 200, 500],
        "x_label": "Warehouse",
        "y_label": "Shipments",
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
        "unit": "thousand users",
        "periods": ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"],
        "series": ["Web", "iOS", "Android"],
    },
    {
        "title": "Quarterly Operating Margin",
        "magnitudes": [30, 50, 80],
        "x_label": "Quarter",
        "y_label": "Margin (%)",
        "unit": "percent",
        "periods": ["Q1-23", "Q2-23", "Q3-23", "Q4-23", "Q1-24", "Q2-24", "Q3-24", "Q4-24"],
        "series": ["Retail", "Wholesale", "Online"],
    },
    {
        "title": "Average Response Time",
        "magnitudes": [200, 400, 800],
        "x_label": "Week",
        "y_label": "Response time (ms)",
        "unit": "ms",
        "periods": ["W1", "W2", "W3", "W4", "W5", "W6", "W7", "W8", "W9", "W10"],
        "series": ["API", "Checkout", "Search"],
    },
    {
        "title": "Annual Energy Consumption",
        "magnitudes": [40, 80, 120, 300],
        "x_label": "Year",
        "y_label": "Energy (GWh)",
        "unit": "GWh",
        "periods": ["2016", "2017", "2018", "2019", "2020", "2021", "2022", "2023", "2024"],
        "series": ["Plant A", "Plant B", "Plant C"],
    },
]

# Each decision is paired with the side step taken on its "No" branch.
FLOW_DOMAINS = [
    {
        "title": "Order Processing",
        "start": "Receive Order",
        "steps": ["Validate Order", "Check Inventory", "Reserve Stock", "Charge Payment", "Pack Items",
                  "Print Label", "Ship Order", "Send Confirmation", "Update Ledger", "Archive Order"],
        "decisions": [
            ("Order valid?", "Notify Customer"),
            ("In stock?", "Backorder Item"),
            ("Payment approved?", "Retry Payment"),
            ("Address verified?", "Request Address"),
            ("Express shipping?", "Manual Review"),
        ],
        "ends": ["Order Complete", "Order Cancelled", "Order On Hold"],
    },
    {
        "title": "Loan Approval",
        "start": "Submit Application",
        "steps": ["Verify Identity", "Pull Credit Report", "Assess Income", "Calculate Risk", "Underwrite Loan",
                  "Prepare Contract", "Sign Contract", "Disburse Funds", "Schedule Payments", "Close File"],
        "decisions": [
            ("Identity confirmed?", "Request Documents"),
            ("Credit score OK?", "Senior Review"),
            ("Income sufficient?", "Offer Lower Amount"),
            ("Risk acceptable?", "Escalate Case"),
            ("Collateral required?", "Collect Collateral"),
        ],
        "ends": ["Loan Funded", "Application Declined", "Application Withdrawn"],
    },
    {
        "title": "Incident Response",
        "start": "Alert Triggered",
        "steps": ["Acknowledge Alert", "Assess Impact", "Assign Owner", "Gather Logs", "Identify Root Cause",
                  "Apply Fix", "Verify Recovery", "Notify Stakeholders", "Write Postmortem", "Close Incident"],
        "decisions": [
            ("Customer impact?", "Update Status Page"),
            ("Known issue?", "Page On-call Lead"),
            ("Fix successful?", "Roll Back Release"),
            ("Severity high?", "Escalate to Director"),
            ("Rollback needed?", "Apply Workaround"),
        ],
        "ends": ["Incident Resolved", "Incident Escalated", "False Alarm Closed"],
    },
    {
        "title": "Employee Onboarding",
        "start": "Offer Accepted",
        "steps": ["Collect Documents", "Run Background Check", "Create Accounts", "Assign Laptop",
                  "Schedule Orientation", "Assign Mentor", "Complete Training", "Set Goals", "First Review",
                  "Confirm Probation"],
        "decisions": [
            ("Documents complete?", "Request Missing Forms"),
            ("Background clear?", "HR Escalation"),
            ("Remote role?", "Ship Equipment"),
            ("Training passed?", "Repeat Training"),
            ("Visa required?", "Start Visa Process"),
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
            ("Tests passing?", "Fix Build"),
            ("Vulnerabilities found?", "Patch Dependency"),
            ("Staging healthy?", "Open Bug Ticket"),
            ("Canary healthy?", "Roll Back Canary"),
            ("Change approved?", "Request Approval"),
        ],
        "ends": ["Release Live", "Release Aborted", "Release Deferred"],
    },
]

BAR_COLORS = ["#4C72B0", "#55A868", "#C44E52", "#8172B2", "#CCB974", "#64B5CD", "#DD8452"]
LINE_COLORS = ["#1f77b4", "#d62728", "#2ca02c", "#9467bd", "#ff7f0e"]
