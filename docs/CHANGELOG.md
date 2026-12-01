# Changes

## Release 20261130.1 (deployed 30 Nov 2026)

Everything since the previous release («3-step review with actions, classify everything live»).

### Classification and rules
- **Rules from rules_for_prompt v2 / v3**: categories with Priority (a complaint leads only when nothing else is
  asked); Qualco request per category with open-case code (`_Cust` once the closed-account flag exists); the
  request's **activity** (sheet Activities); Portal only for the requests the sheet names (113, 89, 119); one reply
  template per email; decision page and draw.io generated from the rule files.
- **Identification only by tax ID or account**; names and emails are «πιθανός» and never make an email automatic.
  **Inheritance**: the deceased debtor is searched first, the heir second (review when found only through the heir).
  When no marked tax ID finds the customer, every valid tax ID in the email and documents is tried in the registry.
- **Actions follow the identification**: without a customer only «Need more Info» (no Qualco request or activity);
  a category that needs the account keeps the request without account for the reviewer to place.
- **Account and SPV**: per-SPV / SPV categories pick one account by rule; one request per SPV when the SPV is unknown;
  an SPV name or code written in the email or an attachment (`inputs/spvmapping.csv`, SPVNAME;SPVCODE) picks the SPV.
- **Follow-up**: a request of the same type already «Καταχώρηση αιτήματος» in Qualco gets only its activity.
- **Second and third categories** added automatically from 80% certainty, with their actions.
- **Rules that do not depend on the model** (`inputs/forced_categories.json`): a board member named → Διοίκηση as the
  main request; an authorization attached → Εξουσιοδοτήσεις; an insurance policy attached → Ασφαλιστήρια; an email
  with no text of its own is classified by its attachment.
- **Senders**: @dovaluegreece.gr → category 38 without a model call; Retail Support addresses
  (`inputs/retail_support_emails.txt`) classified as usual and marked; Eurobank named → mark **ERB**.
- **Documents**: attachments get a document type (19 types), the lender and a Greek summary; the reader sees whole
  pages (not 600 characters) and the passages about people in long ones; contract and account numbers in any shape
  (1234/2008, LN-778899, dotted accounts) and RF payment codes; values the model skips are kept.
- Every chosen category has its own reason (in Greek) and quote.

### Review app
- **Email page**: customer first, possible customers in a drop-down with «Αυτός είναι ο πελάτης» (recalculates);
  categories side by side with their reasons; «Συνημμένα» with type, lender, summary, and unread ones with the error;
  why it went to review at the top; all To / Cc addresses.
- **Data table** «Δεδομένα email και εγγράφων» (replaces «Στοιχεία που βρέθηκαν»): every value with its source;
  correct, add or remove and **recalculate** customer, requests and accounts (registry loaded in the app); stored
  in Cosmos `data`.
- **Actions**: change or add from every Qualco request by code and description; picked requests get an account by
  rule; accounts editable; activities follow their request.
- **List**: filters for category, sender, review reason and ERB; review reason under each email; Excel export
  (with a «Δεδομένα» sheet).
- **Statistics**: daily intake, routing, certainty bands, actions, reviewers, category × actions; every count opens
  its emails. Review reasons grouped: «Δεν ταυτοποιήθηκε πελάτης», Χαμηλή βεβαιότητα, Συνημμένο δεν διαβάστηκε,
  No Match Found, Κατηγορία από κανόνα, …
- Full history of each email, including category and data changes. Attachments open fast (cached, preloaded).

### Outputs
- **Qualco request file** (`gold/qualco/yyyy/mm/dd/qc_requests_<time>.xlsx`): columns of qc_file_template,
  REQ_REFERENCE_NO `LLM<yyyymmdd><nnnn>`, request description, status, SPV code, 8-digit customer code, account, and
  the email as `.eml`; each request once; missing mandatory values on «Εξαιρέσεις».
- **Warehouse export** (`gold/dwh/`): EMCLF_EMAIL, EMCLF_EMAIL_DATA, EMCLF_EMAIL_ACTION as CSV, incremental;
  Synapse tables and load in `deployment/dwh/emclf_tables.sql`.

### Operations
- Settings for Azure in `deployment/configure_azure.sh`: Cosmos container `data`; review app 2 CPU / 4 GiB with
  `REVIEW_REGISTRY`, `REVIEW_CACHE_MB`, `REVIEW_RUNS_KEPT`; job `DWH_EXPORT_ENABLED`, `QUALCO_BATCH_ENABLED`.
- An attachment that cannot be read always sends the email to review, with the error; Document Intelligence retried once.
- Local work without Azure (`LOCAL_BLOB_DIR`, demo data), `.env.example`, and tools: `fetch_sample`, `import_msg`
  (also saves `.eml`), `check_extraction` (`--ocr`), `reclassify`, `qualco_batch`, `dwh_export`, `rules_report`,
  `rules_drawio`. Guide: `docs/LOCAL_TESTING.md`.
- `docs/model_options.html`: models to replace GPT-4.1, with cost and time.

### Open items
- Business: SPV mapping rows; board member names; activity 2090 for requests 96 / 111; whether ERB or heir-only emails
  go to review; REQ_REFERENCE_NO per request or per file; Qualco status rule; Retail Support addresses.
- IT: Contributor for the pipeline on `caj-job-emclf-llm-gr` (the job image is updated by hand today); Document
  Intelligence reachable from laptops (private endpoint / DNS); Synapse load pipeline for the DWH files.
- Before January: replace GPT-4.1 (see `docs/model_options.html`).
