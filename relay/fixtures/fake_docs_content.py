"""Source text for Relay's FAKE company documents (decision D5: no real data while learning).

Each entry becomes one PDF at relay/docs/<department>/<file>.pdf, and one row in relay/docs/manifest.yaml.
`audience` is "everyone" or a list of groups (decision D11).
`sections` is a list of (heading, body) pairs.

Deliberate traps for the later test set:
  - overlaps: expenses (HR vs Finance), mandatory training (LND vs Compliance), guest Wi-Fi (IT vs FMS),
    contract signing (Legal vs Finance)
  - restricted documents: salary guide (HR), investigations (Compliance), litigation holds (Legal), budget (Finance)
  - client-facing FPS / CFO Office: process only, never client data (decision D20)
Keep text plain ASCII: the PDF renderer uses a built-in font.
"""

DOCS = [
    # ------------------------------------------------------------------ company-wide
    dict(department="company-wide", file="code-of-conduct", title="Code of Conduct", audience="everyone", sections=[
        ("Purpose", "This code applies to every Employee, contractor and intern. It sets the standard for how we treat each other, our Clients and the company's information."),
        ("Respect", "Harassment, discrimination and bullying are never acceptable. Report concerns to HR or through the confidential reporting line."),
        ("Confidentiality", "Do not share non-public company or Client information outside the company, including on personal messaging apps."),
        ("Speaking up", "Raising a concern in good faith is protected. Retaliation against anyone who reports is a disciplinary offence."),
    ]),
    dict(department="company-wide", file="working-hours-and-holidays", title="Working Hours and Company Holidays", audience="everyone", sections=[
        ("Core hours", "Core hours are 10:00 to 16:00 local time. Outside core hours you may flex your schedule with your manager's agreement."),
        ("Company holidays", "The company observes the public holidays of your office location, plus a company-wide shutdown from 25 December to 1 January. Shutdown days do not count against annual leave."),
        ("Hybrid working", "Employees may work from home up to 3 days per week unless their team sets a different rule."),
    ]),
    # ------------------------------------------------------------------ it
    dict(department="it", file="password-and-account-policy", title="Password and Account Policy", audience="everyone", sections=[
        ("Passwords", "Passwords must be at least 14 characters. Use the company password manager. Passwords expire only if a compromise is suspected."),
        ("Multi-factor authentication", "MFA is required for email, VPN and all cloud applications. Register a second device so a lost phone does not lock you out."),
        ("Locked out", "Reset your password at the self-service portal. If MFA is lost, raise an IT ticket; the service desk verifies your identity by video call before resetting."),
        ("Never share", "IT will never ask for your password. Report any such request as phishing."),
    ]),
    dict(department="it", file="laptops-vpn-and-software", title="Laptops, VPN and Software Requests", audience="everyone", sections=[
        ("Laptops", "New laptops are issued on day one. Replacement is considered after 4 years or on hardware failure. Report loss or theft to IT within 1 hour."),
        ("VPN", "Connect to the VPN whenever you work outside an office. The VPN client is installed on all company laptops."),
        ("Software", "Pre-approved software is in the Self Service catalogue. Anything else needs a software request with a business reason; approval takes up to 5 working days."),
        ("Guest Wi-Fi", "IT manages the guest Wi-Fi network. Visitor access passes are issued by Facilities (see the FMS visitor policy)."),
    ]),
    # ------------------------------------------------------------------ hr
    dict(department="hr", file="leave-policy", title="Leave Policy", audience="everyone", sections=[
        ("Annual leave", "Every full-time Employee receives 25 days of paid annual leave per calendar year, plus public holidays. Leave accrues monthly. Up to 5 unused days may be carried into the next year and must be used by 31 March, after which they lapse."),
        ("Requesting leave", "Submit leave requests in the HR portal at least 2 weeks ahead for absences longer than 3 days. Your manager approves or declines within 3 working days. Leave is not confirmed until approved."),
        ("Sick leave", "Employees receive 10 days of paid sick leave per year. Notify your manager before your start time on the first day of absence. A medical certificate is required from the 3rd consecutive day."),
        ("Parental leave", "Primary carers receive 16 weeks of paid parental leave; secondary carers receive 4 weeks. Notify HR at least 8 weeks before the expected start date."),
        ("Expenses", "Expenses are not an HR matter. For expense claims, see the Finance department's Expense Policy."),
    ]),
    dict(department="hr", file="manager-salary-review-guide", title="Manager Guide to Salary Reviews (Restricted)", audience=["people-managers", "hr-staff"], sections=[
        ("Restricted", "This document is for people managers and HR staff only."),
        ("Timeline", "Salary reviews run once a year in April. Managers submit recommendations in the HR portal by 15 March."),
        ("Salary bands", "Band 3 ranges from 52,000 to 68,000. Band 4 ranges from 66,000 to 88,000. A recommendation above the band maximum needs written approval from the HR Director."),
        ("Budget", "The merit increase pool is 3.5 percent of team payroll. An increase above 6 percent for one person needs a written justification."),
        ("Confidentiality", "Never share band ranges or colleagues' pay with your team."),
    ]),
    # ------------------------------------------------------------------ compliance
    dict(department="compliance", file="gifts-and-conflicts-policy", title="Gifts, Entertainment and Conflicts of Interest", audience="everyone", sections=[
        ("Gifts", "Gifts from Clients or suppliers worth more than 50 must be declared in the gifts register within 5 working days. Cash or cash equivalents must never be accepted."),
        ("Entertainment", "Business meals and events are allowed if reasonable and infrequent. Pre-approval from Compliance is needed above 150 per person."),
        ("Conflicts of interest", "Declare any outside role, directorship or financial interest that could conflict with your duties, using the conflicts form. Compliance replies within 10 working days."),
        ("Personal trading", "Employees in RIS and Finance must pre-clear personal share trades with Compliance."),
    ]),
    dict(department="compliance", file="investigations-procedure", title="Internal Investigations Procedure (Restricted)", audience=["compliance-staff", "hr-staff"], sections=[
        ("Restricted", "This procedure is for Compliance and HR staff only."),
        ("Intake", "Every report is logged within 1 working day and assigned a case number. The reporter's identity is known only to the case lead."),
        ("Investigation", "The case lead decides scope and interviews. Investigations should conclude within 45 days; extensions need the Chief Compliance Officer's approval."),
        ("Outcome", "Findings go to the HR Director for disciplinary decisions. The reporter is told only that the matter is closed."),
    ]),
    # ------------------------------------------------------------------ fps (client-facing, process only)
    dict(department="fps", file="service-delivery-process", title="Financial Service Delivery Process", audience="everyone", sections=[
        ("Scope", "This document describes the internal steps FPS follows to deliver a financial service. It contains no Client data and Relay does not access Client records."),
        ("Stages", "Every engagement moves through intake, scoping, delivery, review and close-out. Each stage has a named owner and a checklist in the FPS workspace."),
        ("Four-eyes review", "No deliverable is released without a second FPS reviewer. Reviewers must not have worked on the deliverable."),
        ("Escalation", "Delays beyond 2 working days against the agreed date are escalated to the FPS team lead."),
    ]),
    dict(department="fps", file="engagement-onboarding-checklist", title="Engagement Onboarding Checklist", audience="everyone", sections=[
        ("Before kickoff", "Confirm the signed engagement letter is on file (Legal holds the contract template), the engagement code exists in Finance, and the FPS team is assigned."),
        ("Kickoff", "Hold a kickoff meeting within 5 working days of signature and record the agreed timeline."),
        ("Records", "Client files are stored only in the FPS client workspace, never in email or personal drives."),
    ]),
    # ------------------------------------------------------------------ ris
    dict(department="ris", file="research-publication-process", title="Research Publication Process", audience="everyone", sections=[
        ("Drafting", "Analysts draft in the RIS research template and attach source data references."),
        ("Review", "Every report needs a senior analyst review and a Compliance disclosure check before publication. Compliance responds within 2 working days."),
        ("Publication", "Approved reports are published on the research portal at 07:00 on the agreed date. Late edits after approval restart the review."),
        ("Corrections", "Errors found after publication are corrected within 1 working day with a visible correction note."),
    ]),
    dict(department="ris", file="data-and-tools-requests", title="Investment Data and Research Tools Requests", audience="everyone", sections=[
        ("Data subscriptions", "Request a market data terminal or subscription through the RIS tools form with a cost-centre code. Requests above 5,000 per year need the RIS director's approval."),
        ("Licences", "Research tool licences are personal. Do not share logins; shared use breaches the vendor licence."),
        ("Dashboards", "For internal dashboards built on research data, contact DIG (Data Intelligence Groups)."),
    ]),
    # ------------------------------------------------------------------ dig
    dict(department="dig", file="data-access-requests", title="Data Access Requests", audience="everyone", sections=[
        ("Requesting access", "Request access to a dataset through the DIG data catalogue. Choose the dataset, state the business reason and name your manager as approver."),
        ("Approval", "The dataset owner approves within 5 working days. Access to personal or sensitive datasets also needs sign-off from Compliance."),
        ("Review", "Access is reviewed every 6 months and removed if unused for 90 days."),
    ]),
    dict(department="dig", file="dashboards-and-data-quality", title="Dashboards and Data Quality", audience="everyone", sections=[
        ("New dashboards", "Submit a dashboard request with the question it answers and who will use it. DIG scopes it within 10 working days."),
        ("Data quality issues", "Report wrong or missing data through the data quality form, naming the dataset and an example row. DIG triages within 2 working days."),
        ("Tooling", "Approved analytics tools are listed in the DIG catalogue. Installing other analytics software on a company laptop is an IT request."),
    ]),
    # ------------------------------------------------------------------ cfo-office (client-facing, process only)
    dict(department="cfo-office", file="reporting-support-process", title="CFO Office Reporting Support Process", audience="everyone", sections=[
        ("Scope", "This document describes how CFO Office Services runs its reporting support work. It contains no Client data and Relay does not access Client records."),
        ("Monthly cycle", "Reporting packs follow a fixed calendar: inputs close on working day 3, draft on working day 5, review on working day 7, release on working day 8."),
        ("Change requests", "Changes to a pack's format after inputs close are logged as change requests and approved by the service lead."),
    ]),
    dict(department="cfo-office", file="quality-and-signoff", title="Quality Checks and Sign-off", audience="everyone", sections=[
        ("Checks", "Each pack passes reconciliation, variance and formatting checks recorded in the CFO Office checklist."),
        ("Sign-off", "A pack is released only with sign-off from the preparer, the reviewer and the service lead."),
        ("Errors", "A released error is reported to the service lead the same day and corrected within 1 working day."),
    ]),
    # ------------------------------------------------------------------ fms
    dict(department="fms", file="office-access-and-visitors", title="Office Access and Visitor Policy", audience="everyone", sections=[
        ("Access badges", "Badges are issued on day one at reception. Report a lost badge to Facilities immediately; it is deactivated within 30 minutes."),
        ("Visitors", "Register visitors in the visitor system at least 1 day ahead. Visitors must be escorted at all times and wear a visitor badge."),
        ("Guest Wi-Fi", "Visitors receive guest Wi-Fi details at reception. Problems with the Wi-Fi network itself go to IT."),
    ]),
    dict(department="fms", file="desks-rooms-and-building-issues", title="Desks, Meeting Rooms and Building Issues", audience="everyone", sections=[
        ("Desk booking", "Desks are booked in the workplace app up to 14 days ahead. Unclaimed bookings are released after 10:30."),
        ("Meeting rooms", "Book rooms in your calendar. Release a room if your meeting ends early."),
        ("Building issues", "Report heating, lighting, spills or broken furniture through the Facilities request form. Urgent safety issues: call the reception desk."),
        ("Parking", "A limited number of parking permits are allocated by lottery each quarter."),
    ]),
    # ------------------------------------------------------------------ lnd
    dict(department="lnd", file="training-catalogue-and-enrolment", title="Training Catalogue and Enrolment", audience="everyone", sections=[
        ("Catalogue", "The learning catalogue lists internal courses and approved external providers."),
        ("Enrolment", "Enrol through the learning portal. External courses need your manager's approval before you book."),
        ("Learning budget", "Each Employee has a learning budget of 1,000 per year. Unused budget does not carry over. Reimbursement follows the Finance Expense Policy."),
    ]),
    dict(department="lnd", file="mandatory-training", title="Mandatory Training Schedule", audience="everyone", sections=[
        ("Required courses", "All Employees complete Information Security Awareness and Code of Conduct training every year, by 30 June."),
        ("Reminders", "Learning and Development sends reminders 30, 14 and 3 days before the deadline."),
        ("Compliance courses", "Regulatory courses assigned by Compliance (for example anti-money-laundering) are tracked by Compliance; LND hosts them in the portal."),
        ("Missed deadline", "Overdue training is reported to your manager and may restrict access to some systems."),
    ]),
    # ------------------------------------------------------------------ legal
    dict(department="legal", file="contracts-and-signing-authority", title="Contracts and Signing Authority", audience="everyone", sections=[
        ("Who may sign", "Only authorised signatories may sign contracts. Managers may sign up to 25,000; directors up to 250,000; anything above needs two directors."),
        ("Review", "Send every contract to Legal Intake for review before signature. Standard review takes 5 working days; complex contracts up to 15."),
        ("NDAs", "Use the approved NDA template. Changes to the template need Legal approval."),
        ("Purchases", "Purchase approval limits are set by Finance; signing authority for the contract itself is set here."),
    ]),
    dict(department="legal", file="litigation-hold-procedure", title="Litigation Hold Procedure (Restricted)", audience=["legal-staff"], sections=[
        ("Restricted", "This procedure is for Legal staff only."),
        ("Issuing a hold", "When litigation is reasonably anticipated, the General Counsel issues a hold notice to the named custodians."),
        ("Duties", "Custodians must not delete or alter relevant documents, messages or files until Legal releases the hold in writing."),
        ("Release", "Legal reviews open holds every quarter and records each release."),
    ]),
    # ------------------------------------------------------------------ finance
    dict(department="finance", file="expense-policy", title="Expense Policy", audience="everyone", sections=[
        ("Claiming", "Submit expense claims in the finance portal within 30 days of the expense, with receipts attached. Claims older than 30 days are rejected."),
        ("Limits", "Meals while travelling: up to 60 per day. Hotels: up to 180 per night in a major city, 130 elsewhere. Flights: economy class for journeys under 6 hours."),
        ("Approval and payment", "Your manager approves claims. Approved claims are paid in the next monthly payroll run."),
        ("Not reimbursable", "Alcohol, personal items, fines and upgrades are not reimbursable."),
    ]),
    dict(department="finance", file="purchase-orders-and-suppliers", title="Purchase Orders and Supplier Payments", audience="everyone", sections=[
        ("Purchase orders", "Any purchase above 1,000 needs a purchase order raised in the finance portal before you commit to the supplier."),
        ("Approval limits", "Managers approve up to 10,000, directors up to 100,000, above that the CFO."),
        ("Supplier payments", "Suppliers are paid 30 days after a valid invoice. Send supplier invoices to the accounts payable mailbox."),
        ("Contracts", "A contract with a supplier also needs Legal review (see the Legal contracts policy)."),
    ]),
    dict(department="finance", file="annual-budget-guidance", title="Annual Budget Guidance (Restricted)", audience=["finance-staff", "people-managers"], sections=[
        ("Restricted", "This guidance is for Finance staff and people managers only."),
        ("Timeline", "Budget submissions open in September and close on 31 October."),
        ("Assumptions", "Planning assumes 3 percent inflation and a 2 percent headcount increase unless Finance states otherwise."),
        ("Variances", "Variances above 10 percent against budget must be explained in the monthly forecast."),
    ]),
    # ------------------------------------------------------------------ sde
    dict(department="sde", file="repository-and-access-standards", title="Repository and Access Standards", audience="everyone", sections=[
        ("Repositories", "All source code lives in the company Git organisation. Personal accounts and personal repositories must not hold company code."),
        ("Access", "Request repository access from the team lead; the SDE platform team grants it within 2 working days."),
        ("Branches", "The main branch is protected. Changes need a pull request with at least one approving review."),
    ]),
    dict(department="sde", file="release-and-on-call", title="Release Process and On-call", audience="everyone", sections=[
        ("Releases", "Production releases happen Tuesday to Thursday. No releases on Fridays or before a company holiday without director approval."),
        ("CI/CD", "A release needs a passing pipeline and a rollback plan recorded in the release ticket."),
        ("On-call", "On-call rotates weekly. The on-call engineer acknowledges a page within 15 minutes and posts an incident summary within 2 working days."),
        ("Security incidents", "Suspected security incidents go to IT Security first, not to the on-call channel."),
    ]),
]
