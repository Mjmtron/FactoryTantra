# Laser Cutter workspace

Workspace `laser` = process **Laser Cutting**. Job cards show material and thickness, sheet size, part size, required /
received / done / rejected quantities, the priority and the delivery date, whether a machine is assigned, and the drawing.
Machine assignment, downtime reporting and machine status are the existing V2 Machines features. Quantities and rejections are
entered through the normal task card.

**Not implemented:** a separate "approved nesting file" object and CypCut export, so *"only approved nesting files are released to
cutting"* is not enforced by a file check; it is enforced only by the workflow (the cutter sees a job when its route reaches
Laser Cutting and the previous required step has delivered).
