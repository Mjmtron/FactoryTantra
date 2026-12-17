# CAD Operator workspace

**Honest status:** the workspace exists and works; the specialised CAD tools do **not** exist yet.

**What you get:** workspace `cad` = the processes Designing, Nesting and Programming (an admin can move any process to any
workspace). You see the jobs of those processes for parts whose route includes them, the drawing number and revision, material,
thickness and sheet size (if entered), the available quantity, and the PDF drawing.
"Designing" is **not compulsory**: an admin can mark it *not required* for a part (guide 56) and the route moves on.

**Not implemented (planned):** DXF import, component identification from drawings, duplicate-component warnings, a nesting
workspace, nesting efficiency / waste calculation, nesting approval before cutting, CypCut export, revision notifications.
Until then, "approved before cutting" is enforced only by the route: Laser Cutting cannot start before the previous required step
has delivered pieces (or finished, depending on the handover mode).
