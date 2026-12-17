# Bender workspace

Workspace `bender` = process **Bending**. Bending is an *optional* process: a component has a Bending step only when the admin
added it to that component's route (or its template). **Components without a Bending step - or with Bending marked
*not required* or *skipped* - never appear in the bender's list.** This is tested.

Job cards show part size, material, quantity received from the previous step, done, rejected, and the drawing. Quantity limits:
with **piecewise handover** switched on for Bending, the bender can work on exactly the pieces the laser has finished so far; the
rest stay pending (guide 56).

**Not implemented:** bend sequence, bend angles, inspection requirements and a bending history view (the generic production
history exists). Put such instructions in the component's instruction text or on the PDF drawing.
