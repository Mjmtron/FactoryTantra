# Factory Tantra: Documentation (V4.0)

One documentation set for the self-hosted Factory Tantra manufacturing ERP. **Start with [Start Here](01_Getting_Started/Start_Here.md).** The same guides are inside the application (Help menu and the Help button on every screen).

| Folder | Contents |
|---|---|
| [01_Getting_Started](01_Getting_Started/) | Start Here, System Overview, Installation Guide (Windows), First-Time Setup |
| [02_User_Guides](02_User_Guides/) | Owner, Admin, Employee, Developer guides (generated from the in-app Help Centre content) |
| [03_Feature_Guides](03_Feature_Guides/) | Orders and Excel Import, Production Workflow, Employee Management, Inventory and Materials, Drawing Vault, QR Labels, Reports and Analytics, Help Centre |
| [04_Technical](04_Technical/) | Architecture, Backend API, Database and Migrations, Android Architecture, Desktop Frontend, Authentication and Permissions, Tailscale Networking, Windows Service Management |
| [05_Maintenance](05_Maintenance/) | Backup and Restore, Server Health, Troubleshooting, Update and Upgrade, Recovery Procedures, Storage Management |
| [06_Development](06_Development/) | Developer Setup, Project Structure, Coding Standards, Testing Guide, Release Checklist |
| [07_Reference](07_Reference/) | API Reference, Database Reference, Permissions Matrix, Environment Variables (all generated from the code), Configuration Reference |
| [08_Reports](08_Reports/) | V4.0 Implementation Report, Test Report, Known Limitations |
| [CHANGELOG](CHANGELOG.md) | what changed, with condensed earlier history |

## Conventions
- **One version name:** V4.0 (server 4.0.0, schema 0017). Older versions appear only in the CHANGELOG history and in upgrade instructions.
- **One authoritative guide per subject**; guides link to each other instead of copying.
- **Honesty labels:** anything that was not executed is marked *unverified* or *source-reviewed*. Read [Known Limitations](08_Reports/Known_Limitations.md) before relying on the Windows start-up, Tailscale or Android parts.
- Generated files (`02_User_Guides`, `07_Reference` except Configuration_Reference) say so at the top; change the code or the Help content and regenerate (`tools/`).
