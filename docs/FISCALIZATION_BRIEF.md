# Fiscalization brief (from the owner, 2026-12-11)

The owner's master brief for fiscal invoices (Fiskalizimi) in the CRM, kept here word for word so every device and
every AI session works from the same text. **Not started:** decision D8 (2026-12-11) is to build fiscalization
ourselves once the company is registered; until then the Klinika receipt stays the provisional one.

## What we already know (before Phase 1 of the brief)

- **Stack** (brief §1, "inspect first"): Django 5.2, PostgreSQL 17, Celery + Redis, WeasyPrint PDFs, Docker on
  Hetzner/Coolify. Money rules: `Decimal` with currency, EUR frozen at the day's rate (`apps/finance`). Payments
  (`Payment`: deposits, partial, full, refunds, cash/card/transfer) already exist and are what a fiscal invoice
  would come from; Klinika receipts (`apps/clinic`, K2026-0001) are internal, **not** fiscal invoices.
- **Legal research so far:** `docs/PLAN_2026-12-11.md` §6.2 (Law 87/2019, VKM 239/2020, producer/maintainer
  registration on e-Albania, clinic certificate, business unit, TCR, operator codes, NSLF/NIVF, QR, cash deposit,
  later sending when offline, corrective invoices; medical care likely VAT-exempt, the accountant confirms).
- **Blockers before any connector code** (the brief forbids guessing, rightly):
  1. Our company registered as software producer and maintainer; the software registered with the tax office.
  2. Access to the tax office's **test environment** and the current official technical specification.
  3. A test certificate, a test business unit, TCR and operator codes for DREAM.
  4. The accountant's answer on VAT for dental care, deposits and partial payments (one invoice per payment, or
     per treatment?) and for foreign (Italian) patients.
- **Possible shortcut:** an already registered Albanian fiscal provider with a documented API (brief §6
  "ThirdPartyProvider") while we register.

## When we start

Phase 1 of the brief (assessment, no code) can be done at any time; Phases 2–6 need the blockers above. Tell Claude
"start the fiscalization brief, Phase 1".

---

## The brief

MASTER PROMPT — Albanian Fiscalization Integration for Dream Dental Clinic CRM

ROLE

Act as a senior full-stack software architect, Python backend engineer, database engineer, and Albanian fiscalization integration specialist.
You are working on an EXISTING, FUNCTIONAL dental clinic CRM called Dream Dental Clinic.
Your task is to design and implement a complete Albanian electronic fiscalization integration into the existing CRM.
Do not build a new CRM. Do not replace existing functionality. Extend the existing application safely.
You must inspect the actual codebase before making architectural decisions or modifying files.

1. EXISTING TECHNOLOGY STACK

Current application:

* Frontend: HTML, CSS, JavaScript.
* Backend: Python.
* Database: Inspect the existing database technology and schema.
* Application: Already operational.
* Existing functionality: Patient management, dental treatments, quotations, payments, and clinic operations.

IMPORTANT:
Do not assume Flask, Django, FastAPI, SQLite, PostgreSQL, or any other framework or database until you inspect the project.
First identify:

1. Backend framework and entry points.
2. Database technology and ORM, if applicable.
3. Existing database models and relationships.
4. Patient management implementation.
5. Treatment and quotation implementation.
6. Existing payment and financial workflows.
7. Authentication and authorization.
8. Existing invoice or receipt functionality.
9. Existing PDF generation.
10. Deployment environment and configuration.

Produce an architectural assessment before implementing anything.

2. MAIN OBJECTIVE

Integrate Albania's official electronic fiscalization system (Fiskalizimi), administered by the General Directorate of Taxes (Drejtoria e Përgjithshme e Tatimeve).
The CRM must eventually be capable of issuing legally valid fiscal invoices for Dream Dental Clinic.
The integration must comply with the applicable Albanian fiscalization legislation, technical specifications, registration requirements, certification requirements, and current API protocols.
Do not invent API endpoints, XML fields, certificates, government responses, NIVF values, NSLF values, or fiscalization requirements.
Use official Albanian government documentation as the authoritative technical source.
Official starting points:

* https://tatime.gov.al/
* https://e-albania.al/

Find and inspect the current official fiscalization technical documentation before implementing the government connector.
If documentation is unavailable, identify the missing information rather than guessing.

3. REQUIRED FUNCTIONALITY

A. Fiscal invoice management

Create a dedicated fiscal invoice management module.
Features:

* Create fiscal invoices from existing CRM financial records.
* Associate invoices with patients.
* Associate invoices with treatment plans and quotations.
* Support Albanian and foreign customers.
* Support customer identification details required by applicable regulations.
* Support ALL and EUR transactions where legally permitted.
* Support cash payments.
* Support bank transfers.
* Support card payments.
* Support applicable payment classifications.
* Store invoice numbers and fiscal identifiers.
* Store QR codes and invoice verification information.
* Store the complete government/provider response.
* Allow authorized staff to view, download, and print invoices.
* Provide a searchable invoice archive.

Do not confuse a quotation, payment receipt, or internal CRM document with a legally fiscalized invoice.

B. Payment integration

Dream Dental Clinic commonly uses deposits and subsequent payments.
The system must support:

* Initial deposits.
* Partial payments.
* Remaining balances.
* Full payments.
* Multiple payments associated with one treatment plan.
* Cash and bank payments.
* Payment history.
* Refunds and corrections where legally applicable.

IMPORTANT:
Do not automatically assume that every payment must generate a separate invoice.
Determine the correct legal treatment of advance payments, partial payments, and final settlements under Albanian fiscalization and VAT rules.
Implement configurable invoice/payment workflows based on verified requirements.
Prevent duplicate fiscalization when a user clicks a button multiple times or when an API request is retried.
Use idempotency keys and transaction-safe database operations.

C. Dental clinic-specific workflows

The CRM must support the clinic's actual services.
Examples:

* Dental implants.
* Zirconia crowns.
* Dental bridges.
* Full-mouth rehabilitation.
* All-on-4.
* All-on-6.
* Extractions.
* Root canal treatment.
* Cosmetic dentistry.
* Other dental procedures.

Each service should be configurable as a billing item.
Do not hardcode tax rates or assume all services have identical VAT treatment.
Implement configurable tax classifications based on verified Albanian tax requirements and professional accounting guidance.
Support:

* Quantity.
* Unit price.
* Discounts.
* Taxable amount.
* Tax rate.
* Tax amount.
* Gross amount.
* Currency.
* Appropriate invoice descriptions.

Preserve the clinic's existing quotation and treatment workflows.

D. Foreign patients

Dream Dental Clinic works with international dental tourism patients.
Support:

* Albanian customers.
* Italian customers.
* Spanish customers.
* Other foreign customers.
* Foreign addresses.
* Foreign identification documents where permitted.
* Customer identification according to applicable fiscalization requirements.
* Invoice descriptions and documentation appropriate for international customers.

Do not assume that foreign customers are automatically exempt from Albanian VAT.
Tax treatment must be configurable and compliant with verified regulations.

4. DATABASE ARCHITECTURE

Inspect the current database before making changes.
Extend existing models where appropriate.
Design a dedicated fiscalization data model.
Suggested entities:

FiscalConfiguration

* Environment: TEST or PRODUCTION.
* Business identification details.
* Business operator identification.
* Fiscalization registration details.
* Software identification.
* Operator identification.
* Certificate references.
* API/provider configuration.
* Active status.

FiscalInvoice

* Internal invoice ID.
* Patient ID.
* Treatment plan ID.
* Related payment ID.
* Invoice type.
* Invoice status.
* Internal invoice number.
* Invoice issue date.
* Currency.
* Exchange rate where applicable.
* Net amount.
* Tax amount.
* Gross amount.
* NIVF.
* NSLF.
* QR code data or URL.
* Fiscalization timestamp.
* Government/provider response.
* Error details.
* Created by.
* Created timestamp.

FiscalInvoiceItem

* Invoice ID.
* Service/product description.
* Quantity.
* Unit price.
* Discount.
* Tax classification.
* Tax rate.
* Tax amount.
* Total.

FiscalPayment

* Invoice ID.
* Payment method.
* Payment amount.
* Currency.
* Payment date.
* Transaction reference.
* Payment status.

FiscalAuditLog

* User.
* Action.
* Timestamp.
* Related invoice.
* Previous status.
* New status.
* Request reference.
* Response reference.
* Error details.

These are conceptual requirements, not mandatory table names.
Reuse existing payment and patient models when appropriate.
Avoid duplicate financial records.
Create database migrations and preserve existing records.

5. BACKEND API

Create a clean, secure fiscalization API integrated with the existing backend.
Suggested endpoints (adapt them to the existing architecture):

POST /api/fiscal/invoices
GET /api/fiscal/invoices
GET /api/fiscal/invoices/{id}
POST /api/fiscal/invoices/{id}/submit
POST /api/fiscal/invoices/{id}/retry
POST /api/fiscal/invoices/{id}/correct
GET /api/fiscal/invoices/{id}/pdf
GET /api/fiscal/invoices/{id}/status
GET /api/fiscal/configuration
PUT /api/fiscal/configuration

Requirements:

* Server-side validation.
* Authentication.
* Role-based authorization.
* Input sanitization.
* Database transaction management.
* Idempotency.
* Structured error handling.
* Request logging.
* Secure configuration.
* Rate limiting where appropriate.
* No exposure of private certificates or credentials to JavaScript.

Never allow the frontend to directly communicate with government fiscalization endpoints using private certificates.
All sensitive operations must happen on the Python backend.

6. GOVERNMENT FISCALIZATION CONNECTOR

Implement a modular connector.
Suggested architecture:

FiscalizationService
|
|-- FiscalizationProviderInterface
|
|-- DirectGovernmentProvider
|
|-- ThirdPartyProvider

The direct government provider must implement the actual official protocol and specifications.
The third-party provider should be available as an alternative if a suitable provider offers a documented and legally compliant API.
For direct integration, investigate and implement the actual required:

* SOAP communication.
* XML invoice structures.
* Digital signatures.
* Electronic certificates.
* HTTPS communication.
* Government test environment.
* Government production environment.
* Invoice submission.
* Response processing.
* NIVF and NSLF handling.
* QR code generation or processing.
* Corrections and cancellations.
* Error handling.

Use the actual current official specifications.
Do not create fake success responses.
Do not generate fake NIVF or NSLF identifiers.
Do not treat an invoice as fiscalized until a genuine valid fiscalization response has been received and verified.

7. FRONTEND DESIGN

Integrate fiscalization into the existing CRM interface.
Do not redesign the entire CRM.
Create a new navigation section:
FISCALIZATION
Suggested subsections:

1. Fiscal Dashboard
2. Invoices
3. Payments
4. Fiscal Settings
5. Fiscalization Logs

Fiscal dashboard
Display:

* Total fiscal invoices.
* Successfully fiscalized invoices.
* Pending invoices.
* Failed invoices.
* Total invoiced amount.
* Invoice amounts by payment method.
* Recent fiscalization activity.

Invoice interface
Create a professional invoice interface.
Display:

* Clinic information.
* Customer information.
* Invoice number.
* Issue date.
* Service descriptions.
* Quantities.
* Unit prices.
* Discounts.
* Tax breakdown.
* Total.
* Payment information.
* NIVF.
* NSLF.
* QR code.
* Fiscalization status.

Add buttons:

* Create invoice.
* Preview invoice.
* Submit to fiscalization.
* Download PDF.
* Print.
* View fiscalization details.

Show clear statuses:

* Draft.
* Pending.
* Fiscalized.
* Failed.
* Correction required.
* Cancelled, where legally applicable.

Use the existing CRM visual language.
The interface must be responsive and work on desktop and mobile.

8. PDF GENERATION

Implement a professional fiscal invoice PDF.
Requirements:

* Proper clinic branding.
* Business identification information.
* Customer information.
* Invoice details.
* Service descriptions.
* Tax breakdown.
* Payment details.
* Fiscal identifiers.
* QR code.
* Fiscalization date.
* Any other legally required invoice fields.

IMPORTANT:
The PDF must accurately reflect the official fiscalization response.
Never print a fabricated NIVF, NSLF, or QR code.
Keep internal quotations and legally fiscalized invoices visually distinguishable.

9. SECURITY

Treat fiscalization credentials as highly sensitive.
Requirements:

* Store certificates securely.
* Never store private keys in frontend code.
* Never expose credentials in API responses.
* Use environment variables or a secure secrets manager.
* Encrypt sensitive configuration where appropriate.
* Restrict fiscal settings to authorized administrators.
* Maintain immutable fiscal audit records where legally required.
* Validate every invoice before submission.
* Protect against duplicate submissions.
* Handle network failures safely.
* Never silently discard failed fiscalization requests.

Do not modify existing authentication in ways that break current users.

10. ERROR HANDLING AND RELIABILITY

The system must handle:

* Government service unavailable.
* Network timeouts.
* Invalid customer details.
* Invalid invoice data.
* Invalid certificate.
* Invalid digital signature.
* Invalid XML.
* Duplicate submissions.
* Rejected invoices.
* Missing government responses.
* Provider API failures.

Use a persistent submission queue.
If fiscalization fails, preserve the invoice data and submission state.
Implement safe retries without creating duplicate legal invoices.
Never mark a failed or unconfirmed invoice as fiscalized.
Maintain a detailed audit trail.

11. TESTING

Implement comprehensive tests.
Test:

1. Invoice creation.
2. Invoice calculations.
3. Tax calculations.
4. Currency conversions.
5. Foreign customer details.
6. Cash payment.
7. Bank payment.
8. Card payment.
9. Partial payments.
10. Advance payments.
11. Duplicate submission prevention.
12. Network failures.
13. Invalid XML.
14. Invalid certificates.
15. Fiscalization success responses.
16. Fiscalization failure responses.
17. Invoice PDF generation.
18. Authorization.
19. Database persistence.
20. Existing CRM functionality.

Use mocked government responses for automated development tests.
Use the official test environment for actual integration verification.
Never send real clinic invoices to production during development.

12. IMPLEMENTATION STRATEGY

Work in phases.

PHASE 1 — Codebase inspection
Do not modify files yet.
Inspect the existing project and report:

* Architecture.
* Database structure.
* Existing financial workflows.
* Integration points.
* Dependencies.
* Potential risks.
* Recommended implementation plan.

Identify missing official fiscalization information.

PHASE 2 — Database and backend foundation
Implement:

* Database migrations.
* Fiscalization models.
* Fiscal invoice service.
* Invoice validation.
* Payment integration.
* Audit logging.
* Configuration management.

Do not connect to production.

PHASE 3 — Fiscalization integration
Implement the chosen provider adapter.
Prioritize a documented, legally compliant integration path.
Implement test-environment communication.
Validate real responses.

PHASE 4 — Frontend
Add fiscalization pages and integrate them into the existing CRM.
Keep the existing design and workflows intact.

PHASE 5 — PDF and reporting
Implement fiscal invoice PDFs, QR code presentation, searchable history and dashboard statistics.

PHASE 6 — Testing and deployment
Run all tests.
Verify existing CRM functionality.
Prepare a deployment checklist.
Provide a clear guide for registering the business/software, obtaining the required certificates, configuring the test environment and obtaining any necessary approvals.
Only enable production after the required legal and technical prerequisites are satisfied.

13. NON-NEGOTIABLE RULES

1. Do not rebuild the CRM.
2. Do not break existing functionality.
3. Do not delete existing patient, treatment, or financial records.
4. Do not invent government API specifications.
5. Do not fabricate fiscal identifiers.
6. Do not hardcode tax rates.
7. Do not expose certificates or credentials.
8. Do not assume a successful submission without a genuine response.
9. Do not automatically fiscalize every quotation.
10. Do not confuse a payment receipt with a fiscal invoice.
11. Do not assume that using a third-party API removes all certification or registration obligations.
12. Do not deploy to production without explicit approval.
13. Preserve existing coding conventions and architecture.
14. Keep changes modular and maintainable.
15. Document every new configuration variable and dependency.

If a legal or technical requirement cannot be verified, explicitly flag it.

14. REQUIRED FINAL DELIVERABLES

When finished, provide:

1. Architectural assessment.
2. Implementation summary.
3. Files created.
4. Files modified.
5. Database migrations.
6. New dependencies.
7. API endpoint documentation.
8. Fiscalization configuration guide.
9. Test results.
10. Official registration and certification requirements.
11. Deployment instructions.
12. Outstanding legal or technical blockers.

Include a checklist separating:

* Implemented.
* Tested in development.
* Verified in official test environment.
* Legally approved for production.
* Not yet completed.

Be honest about what has and has not been verified.

FINAL INSTRUCTION

Start by inspecting the entire existing CRM project.
Do not start coding immediately.
First understand the actual application, its database, patient records, treatment plans, quotations and payment workflows.
Then present the implementation plan and identify the official Albanian fiscalization requirements.
After the assessment, implement the integration incrementally, preserving the existing CRM.
The ultimate objective is a professional dental CRM that can manage patient billing and issue legally compliant Albanian fiscal invoices from within the same application.
