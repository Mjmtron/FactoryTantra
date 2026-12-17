# Worker Mode (the Work tab)

**Who sees it:** floor employees (permission `production.update_own`, no task-assignment right). Managers keep the Tasks board.

1. Open the **Work** tab. If you are authorised for several roles (for example Laser and Bender) you get a row of chips at the
   top: tap to switch. Which workspaces you get comes from your **job title(s)**: each job title lists the processes it can do,
   and each process belongs to a workspace (cad, laser, bender, buffer, packager, transporter).
2. Each **job card** shows the part, the process, the order and customer, the delivery date and five big numbers:
   **AVAILABLE NOW** (what you may work on right now), RECEIVED (arrived from the previous required step), DONE, REJECTED,
   REQUIRED. If the previous department has not delivered yet, the card says why.
3. **Open drawing** shows the approved PDF. Pinch to zoom, rotate, jump between pages, search text. If the drawing cannot be
   shown, the button says why (see below) - tell the admin.
4. A job assigned to you has the normal task buttons underneath (start / update quantities / report problem / complete). They
   are the **same** buttons as before, so the offline queue, XP and duplicate protection behave exactly as in V2.3.
5. A job nobody has taken shows **Claim this job**.

## Drawing messages
| Message | Meaning | What to do |
|---|---|---|
| (opens normally) | approved drawing found | - |
| **No drawing is linked to this component yet** | admin has not linked a PDF | tell the admin |
| **Drawing file is missing / not found on the server** | the PDF was moved, renamed or deleted | tell the admin; do not guess |
| **Drawing changed - not approved** | the PDF on the server changed and nobody approved the new version | ask before relying on it (the old approved version is not overwritten) |
| This part is not on your task list | you may only open drawings for parts assigned to you, parts you worked on, or open jobs you may claim | - |

## Offline
The job list needs the server (it is loaded fresh). Updating quantities still works offline through the task card and is
retried safely (each update carries a client operation id, so a retry never doubles a quantity).
