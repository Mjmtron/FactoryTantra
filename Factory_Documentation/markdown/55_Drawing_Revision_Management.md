# Drawing revision management

* The **active approved drawing** of a component is its single active link. Linking is the approval (who and when are recorded).
* **Replacing** an approved drawing needs `replace=true` **and a reason**; the old link stays as a superseded row. Completed
  production can be traced to the link history of the component.
* If the PDF **changes on disk**, V3 keeps the old version's record, indexes the new one and flags the component: workers see
  "changed - not approved" until an admin links the new version.
* Revision text (e.g. `_RevB` or "Rev B") is *guessed* and must be confirmed.

**Not implemented:** automatic notifications when a revision arrives, a stored "drawing revision used" on each production entry
(history is by link dates), a separate multi-person approval step.
