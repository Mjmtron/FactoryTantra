# First-Time Setup

After the installation ([Installation Guide (Windows)](Installation_Guide_Windows.md)). Do these once, in this order.

1. **Sign in as the owner** at `http://localhost:8000/desktop/` (or the Tailscale address). Open *Settings* and make sure you know the password you chose.
2. **Create accounts** (*Employees > New account*): one **admin** account per supervisor, one **employee** account per worker (give each a temporary password; they must change it at first sign-in), and a personal **developer** account for the person who maintains the server (password of 12+ characters with letters and digits). Never share an account.
3. **Company setup:** departments and job titles (Departments; the phone app's team screens), companies, machines, materials and sheet sizes as needed. Material specifications have sensible defaults (see [Inventory and Materials](../03_Feature_Guides/Inventory_and_Materials.md)).
4. **Drawing library:** set `DRAWING_ALLOWED_ROOTS` (installation step 4), then *Drawing Vault > Browse Drawing Library > Register this folder & scan*. Add aliases for companies written in different ways.
5. **First order:** *Excel Import* (download the template or use your customer's sheet), preview, commit. Check the order and its drawings, print QR labels (*QR Labels*).
6. **Phones:** install the Android app, join Tailscale, enter the server address once, sign in. See [Employee Guide](../02_User_Guides/Employee_Guide.md).
7. **Remote access for the owner:** install Tailscale on the owner's computer, then follow [Tailscale Networking](../04_Technical/Tailscale_Networking.md).
8. **Backups:** confirm *Developer > Maintenance > Backup history* shows a verified backup (trigger one now), set `BACKUP_SECONDARY_DIR` to another drive, and decide how backups leave the factory ([Backup and Restore](../05_Maintenance/Backup_and_Restore.md)).
9. **Tell people about Help:** the *Help* menu and the Help button on every screen contain the guides and short walkthroughs for each role.
