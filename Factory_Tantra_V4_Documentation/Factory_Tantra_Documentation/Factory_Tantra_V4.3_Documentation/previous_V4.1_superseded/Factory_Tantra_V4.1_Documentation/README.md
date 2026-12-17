# Factory Tantra: Documentation (V4.1)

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
| [08_Reports](08_Reports/) | V4.1 Implementation Report, Test Report, Known Limitations |
| [CHANGELOG](CHANGELOG.md) | what changed, with condensed earlier history |

## Conventions
- **One version name:** V4.1 (server 4.0.0, schema 0017). Older versions appear only in the CHANGELOG history and in upgrade instructions.
- **One authoritative guide per subject**; guides link to each other instead of copying.
- **Honesty labels:** anything that was not executed is marked *unverified* or *source-reviewed*. Read [Known Limitations](08_Reports/Known_Limitations.md) before relying on the Windows start-up, Tailscale or Android parts.
- Generated files (`02_User_Guides`, `07_Reference` except Configuration_Reference) say so at the top; change the code or the Help content and regenerate (`tools/`).


## New in V4.1
* [Installation Guide: Windows 10 and 11](01_Getting_Started/Installation_Guide_Windows.md) (new installation and upgrade from V4.0)
* [Shared Work and XP](03_Feature_Guides/Shared_Work_and_XP.md) - [Departments and Roles](03_Feature_Guides/Departments_and_Roles.md) - [Inventory and Sheets](03_Feature_Guides/Inventory_and_Sheets.md) - [Profitability](03_Feature_Guides/Profitability.md) - [Notifications](03_Feature_Guides/Notifications.md) - [Machines](03_Feature_Guides/Machines.md) - [Drawing Vault](03_Feature_Guides/Drawing_Vault.md)
* [Developer Notes V4.1](06_Development/Developer_Notes_V4_1.md) - [Testing Guide](06_Development/Testing_Guide.md)
* [Implementation Report](08_Reports/V4_1_Implementation_Report.md) - [Test Report](08_Reports/V4_1_Test_Report.md) - [Feature Parity Matrix](08_Reports/Feature_Parity_Matrix.md) - [Known Limitations](08_Reports/Known_Limitations.md)

## New in V4.1 Updated
* [Order Drawings](03_Feature_Guides/Order_Drawings.md) - [Task Department Access](03_Feature_Guides/Task_Department_Access.md) - [Stock Valuation](03_Feature_Guides/Stock_Valuation.md)
* [Implementation Report](08_Reports/V4_2_Implementation_Report.md) - [Test Report](08_Reports/V4_2_Test_Report.md) - [Upgrade steps](05_Maintenance/Update_and_Upgrade.md)
* The version number inside the programs still reads 4.1.0. Schema head is 0023.
