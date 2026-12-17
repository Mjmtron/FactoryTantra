# Factory Tantra V3.0 - Documentation

60 guides, each in three formats: `markdown/`, `pdf/`, `docx/` (same file names). Start with `00_START_HERE`.
`diagrams/` holds the architecture, ER and V3 workflow diagrams (PNG / SVG / DOT), the generated `API_Reference.md` and `openapi.json`.

V3.0 guides: 42 overview, 43-48 role workspaces (Worker, CAD, Laser, Bender, Buffer, Packager / Transporter), 49 admin, 50 owner mobile, 51 owner desktop console,
52 remote access, 53-55 Drawing Vault (guide, PDF indexing, revisions), 56 dynamic workflow, 57-58 Storage Guardian and clean-up policies, 59 upgrade / migrations, 60 install notes.
Updated for V3: 00, 01, 02, 06, 07, 17, 18, 19, 21 (generated), 22, 23, 25, 26 (testing report), 27, 28 (known limitations), 29 (delivery report).
Older guides (V2.x features) are unchanged and still valid; where V3 changed behaviour the V3 section says so.
The API reference and diagrams are generated from the code (`python -m scripts.gen_docs`).
