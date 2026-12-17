# Help Centre

The in-app Help Centre is part of the product. It is **one shared library** read by the desktop app and the Android app.

## Content
`app/help/content/guides/*.json` and `tutorials/*.json` (version-controlled). A guide has: `id`, `title`, `description`, `roles`, `module`, `steps` (title + Markdown-subset body), `related`, `tags`, `errors` (error messages people search for), `tutorial`, `version`, `verification` (`tested` = exercised by the V4.0 tests or on the live server; `source-reviewed` = described from source, not run on a device here).
Generated from `tools/make_help.py` and `tools/make_tutorials.py`; the four role guides in `02_User_Guides` are rendered from the same JSON (`tools/build_guides_md.py`). Edit the content once, regenerate, and both outputs agree.

## API
`GET /help/guides?q=&role=&module=`, `GET /help/guides/{id}`, `GET /help/tutorials`, `GET /help/tutorials/{id}` (sign-in required). Non-owner users see only guides written for their role plus `all`; the owner sees everything. Search matches feature names, roles, tags, common problems, error messages and step text. IDs are validated, never used as file paths.

## In the app
Help is in the main navigation and every screen has a **Help** button that opens the guide for *that* screen. First-time walkthroughs (first login, first order, first Excel import, first drawing-folder registration, first assignment, first inventory transaction, first employee task, developer tour) appear as a dismissible banner, never block normal use, and can be replayed from the Help Centre.

## Writing rules
Document only features that exist and were verified; mark anything else `source-reviewed`. The test suite checks that every guide is complete, related links exist, every screen's help id and tutorial exists, and that no unbuilt features are claimed.
