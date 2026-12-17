# Packager workspace (and Transporter readiness)

Workspace `packager` = process **Packaging**. Job cards show the order, customer, part number, required quantity and the quantity
that has arrived from the previous step (AVAILABLE NOW), plus the drawing. The existing QR codes (V2.1) still identify parts.

**Not implemented:** packing-type selection, label printing, a "missing components" warning screen, packed-quantity verification
beyond the normal quantity entry.

## Transporter (future-ready)
The workspace key `transporter` is reserved for the process **Dispatching**. Nothing else exists yet (no customer address,
proof of delivery, photographs or acknowledgement). The architecture is ready: add delivery data tables and screens in a later release.
