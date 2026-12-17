# Order Drawings (Excel "PDF Name" + the order's drawing folder)

**What it does.** The Excel sheet is the list of drawings an order needs. Each part names its PDF in a column called **PDF Name** (also accepted: `pdf`, `pdf file`, `drawing pdf`). The order is told which folder holds its PDFs (`Ref pdf > company > variant`). The server looks **only in that folder** and links every part whose PDF name matches a file exactly.

**Who.** Administrators and the owner (permission `drawings.manage`). Workers only open the drawings that end up linked.

## Steps
1. Put the PDF names in the Excel column and import as usual (Excel Import).
2. Choose the folder: **Orders > New order > Drawing folder** (optional) or later **Order page > Drawings (PDF) > Choose drawing folder**. Folders are chosen inside the approved root only.
3. Exact names are linked automatically: when the folder is chosen, after every folder scan, after every Excel import and when a part is added. Capitals, spaces, dashes and `.pdf` do not matter (`BR-102`, `br 102`, `BR-102.PDF` are the same).
4. Read the panel: *Linked*, *Likely match*, *Choose*, *Not in folder*, *No PDF name*, and the PDFs in the folder that no part asks for.

## States
| State | Meaning | What you do |
|---|---|---|
| Linked | exact name found, drawing attached | nothing |
| Likely match | one file that looks like the same drawing (another revision, a look-alike O/0) | check, then **Use this** or **Link likely matches too** |
| Choose | several different files fit | pick one with **Use this** |
| Not in folder | the Excel names a PDF the folder does not have | add the PDF, then **Check folder again** |
| No PDF name | the part has no PDF name, drawing number or part number | fill it in |

## Rules (chosen defaults)
* Nothing is replaced or deleted. A changed PDF name on a later Excel import only shows "differs from Excel"; an approved drawing stays.
* Removing the folder from an order keeps the drawings already linked.
* A wrong folder when placing an order never blocks the order; the form says so and the folder can be chosen again.
* Two different files with the same normalised name are never picked silently; identical copies count as one.
* A PDF that cannot be read is never linked silently.
* The search stays inside the order's folder. An administrator can widen it on request (`?scope=all` on the suggestions API).
* If a library folder is already registered, the variant folder is attached inside it, so nothing is indexed twice. Orders without any folder behave as in V4.1.

## API
`GET /drawings/orders/{id}/manifest` - `PUT|DELETE /drawings/orders/{id}/folder` - `POST /drawings/orders/{id}/match` - `POST /orders` accepts `drawing_folder` - components accept `pdf_name`.
