"""Renders the four role guides (02_User_Guides) from the SAME JSON the in-app Help Centre uses (app/help/content/guides).
One source, two outputs: edit the JSON (or tools/make_help.py), then regenerate. Usage: python tools/build_guides_md.py <content-dir> <out-dir>"""
import json, pathlib, sys
src, out = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2]); out.mkdir(parents=True, exist_ok=True)
G = [json.loads(f.read_text(encoding="utf-8")) for f in sorted(src.glob("*.json"))]
TITLES = {"owner": ("Owner Guide", "For the factory owner: business overview, orders, money, reports, remote access."),
          "admin": ("Admin Guide", "For administrators and supervisors: orders, Excel import, drawings, employees, inventory, quality."),
          "employee": ("Employee Guide", "For factory workers: sign in, find your work, update it, report problems."),
          "developer": ("Developer Guide", "For the person who maintains the server: diagnostics, backups, restarts, versions.")}
NOTE = {"source-reviewed": "\n> *Described from the application's source code; not executed on a device in the V4.0 build environment.*\n"}
for role, (title, blurb) in TITLES.items():
    mine = [g for g in G if role in g["roles"] or "all" in g["roles"]]
    mine.sort(key=lambda g: (not g["id"].endswith("-guide"), g["title"]))
    t = f"# {title}\n\n{blurb}\n\n> This guide is generated from the in-app Help Centre content (`app/help/content/guides`), so the app and this document always agree. Help Centre version 4.0.0.\n\n## Contents\n\n"
    t += "".join(f"- [{g['title']}](#{''.join(c for c in g['title'].lower().replace(' ', '-') if c.isalnum() or c == '-')})\n" for g in mine) + "\n"
    for g in mine:
        t += f"## {g['title']}\n\n{g['description']}\n{NOTE.get(g['verification'], '')}\n"
        for i, s in enumerate(g["steps"], 1):
            t += f"### {i}. {s['title']}\n\n{s['body']}\n\n"
        rel = [r for r in g.get("related", []) if any(x['id'] == r for x in mine)]
        if rel: t += "Related: " + ", ".join(next(x['title'] for x in mine if x['id'] == r) for r in rel) + "\n\n"
    (out / f"{title.replace(' ', '_')}.md").write_text(t, encoding="utf-8")
print("guides written")
