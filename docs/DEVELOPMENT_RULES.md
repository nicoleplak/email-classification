# General rules: development backlog

Source: business notes «General Rules» (photos of 3 and 7 Dec 2026). Each rule below shows what happens today, what
must change, the files involved and how we check it. The rules apply to every category, on top of the per-category
rules in `inputs/action_rules.json`. **Status: to build.** The open questions at the end need an answer first; the
proposed answer is used if none comes.

---

## R1. A forward or an Outlook folder means no Qualco action

**Rule.** When the email's action is a forward or an Outlook folder, nothing else is done in Qualco: no request and
no activity for that category.

**Today.** Categories that only forward or file (Αγωγές, Τιμολόγια, Παράπονα, Διοίκηση, Φορείς, …) already get no
request. Two categories mix a forward with requests:
- Πλειστηριασμοί, 4738 cancellation: request 81 **and** a forward to L4738_Support@ and others;
- Ρύθμιση: request 40 / 142 **and** a forward to support_special_cases@.

**Change.**
- `core/action_rules.py` `decide`: when a category fires a `forward` or `outlook_folder` rule, its `request` and
  `activity` rules are dropped (and no activity follows). Other categories of the same email are not affected.
- `inputs/action_rules.json`: a `_general` section stating the rule; the two mixed categories as answered in Q1.
- `inputs/categories.json`: the Actions text of Πλειστηριασμοί and Ρύθμιση.

**Check.** An email of Αγωγές has only the forward. An email of Πλειστηριασμοί (4738) follows Q1. An email of
Αγωγές + Δοσολόγιο has the forward and the Δοσολόγιο request with its activity.

---

## R2. Forward to special cases only when a document is attached

**Rule.** The forward to **support_special_cases@dovaluegreece.gr** is made only when the email has a document
attached. Emails that need a forward of this kind go to review.

**Today.** Ρύθμιση always forwards to support_special_cases@; an email whose only actions are forwards or folders
can be handled automatically.

**Change.**
- New fact `document_attached`, set from the attachments (at least one read attachment whose type is not
  irrelevant: `attachment_summaries`), not asked from the model.
- `inputs/action_rules.json`, Ρύθμιση (and Πλειστηριασμοί «auction_imminent», which also lists special cases):
  the special-cases forward gets `"when": {"document_attached": true}`.
- Review: as answered in Q5 (proposed: an email with a forward to special cases always goes to review, reason
  «Προώθηση σε special cases»; other forwards stay automatic).

**Check.** Ρύθμιση without an attachment: no forward to special cases. Ρύθμιση with a document: the forward, and
the email in review with that reason.

---

## R3. Portal only after the customer is identified, from the customer's Portal status

**Rule.** The Portal is suggested after the customer is identified, not from the category / request first: check
the customer's Portal status (PORTAL_FLAG of the Qualco export), then whether the request can be made on the Portal.

**Today.** An email without an identified customer in a Portal category gets the Portal reply
(reason `unidentified_online`).

**Change.** `core/action_rules.py` `decide`, order of checks:
1. customer identified (tax ID or account) and in the registry; otherwise **Need more Info**, never the Portal;
2. the customer's Portal flag = Y; otherwise we file the request ourselves (`no_portal`);
3. the category / request can be made on the Portal (`portal`, `portal_codes`); a technical problem with the Portal
   or another request of the email that is not online keeps the request with us (unchanged).
Remove `unidentified_online`. Decision page, draw.io and the Greek reasons follow.

**Check.** Βεβαιώσεις οφειλής (request 89) without a customer → Need more Info. Same with a customer whose Portal
flag is N → request 89 and its activity. With flag Y → Portal reply.

---

## R4. Portal reply + activity 6677

**Rule.** When the Portal reply is sent, activity **6677** is logged in Qualco.

**Change.**
- `inputs/qualco_requests.json`: activity 6677 with its name (Q6) and a `reply_activities` map
  `{"portal": ["6677"]}`.
- `core/action_rules.py`: after the reply is chosen, the activity is added on the customer's account (Q3: proposed
  one per SPV, on the account picked by the category's account rule, like requests).
- Review app: shown under Ενέργειες like any activity; editable account.

**Check.** A Portal reply always comes with 6677 on an account of the customer.

---

## R5. Every automatic reply + activity 6564

**Rule.** For every automatic reply email, activity **6564** is logged in Qualco.

**Change.**
- `inputs/qualco_requests.json`: activity 6564 with its name (Q6); `reply_activities`
  `{"received": ["6564"], "in_progress": ["6564"], "need_more_info": ["6564"], "erb_branch": ["6564"],
  "health_declaration": ["6564"], "portal": ["6677"]}` (portal as answered in Q3).
- Only with an identified customer (an activity is logged on the customer's case): Need more Info to an unknown
  sender logs nothing, as answered in Q4.
- Categories with a forward / folder and a reply follow Q2.

**Check.** A Received reply on an identified customer comes with 6564; Need more Info without a customer has none.

---

## Applies to all rules
- Qualco request file (`core/qualco_batch.py`): unchanged; activities are not part of it (they go with the
  mass-activities file, still to build).
- Data table recalculation (`core/data_rows.redecide`) uses the same `decide`, so a reviewer's correction applies
  the rules again.
- Tests in `AI_email_classifier/tests/test_actions_identifiers.py` for every «Check» above; decision page, draw.io, CHANGELOG and the
  architecture document updated.
- `tools/reclassify.py --all` to apply the rules to emails already classified (reviewed ones are kept).

## Open questions (proposed answer in brackets)

| # | Question | Proposed |
|---|---|---|
| Q1 | Πλειστηριασμοί (4738) and Ρύθμιση: do requests 81 and 40 / 142 stay with the forward, or does the forward replace them? | Keep the requests; R1 applies only to categories whose action is a forward or folder alone |
| Q2 | Forward / folder categories that also send a reply (Διοίκηση, Εξώδικα, Φορείς, Κώδικας δεοντολογίας, Τιμολόγια, Αναβολές δικασίμων, Διαφημιστικά, Αποδείξεις πληρωμών, Γνωστοποίηση κωδικού, Τεχνικό πρόβλημα με Portal): log 6564? | No (R1 wins) |
| Q3 | Portal reply: 6677 only, or 6677 and 6564? On which account? | 6677 only; one per SPV |
| Q4 | Need more Info to an unidentified sender: skip 6564? | Skip |
| Q5 | Which forwards send the email to review? | Only the forward to special cases |
| Q6 | Qualco names of 6564 and 6677 | To be given |
