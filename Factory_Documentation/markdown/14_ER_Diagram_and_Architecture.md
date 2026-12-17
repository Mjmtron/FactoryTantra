# Database ER Diagram and System Architecture

Both diagrams are generated from the code (`python -m scripts.gen_docs`), so they match the implementation. Vector versions: `diagrams/er_diagram.svg`, `diagrams/architecture.svg`.

## System architecture

![System architecture](architecture.png)

## Database ER diagram (29 tables)

PK = primary key, FK = foreign key. `attachments.owner_type/owner_id` is a deliberate polymorphic reference without a foreign key.

<div style="page: er">

![Database ER diagram](er_diagram.png)

</div>
