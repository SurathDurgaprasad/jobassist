---
title: JobAssist
emoji: 🌅
colorFrom: yellow
colorTo: green
sdk: docker
app_port: 7860
pinned: false
license: mit
short_description: Tailor your resume to a job post without inventing anything
---

# JobAssist

Paste your resume and a job post to get a match score, the gaps that matter, a tailored resume
and a cover letter draft. A fact guard blocks any claim your resume does not support.

This Space runs the open-source [jobassist](https://github.com/SurathDurgaprasad/jobassist) engine
in hosted mode: it keeps no data, and the application tracker is only in the local app.

Everything is free. To have Claude polish the wording, add your own Anthropic API key on the page
("Your Claude API key"). It stays in your browser, is sent only with your own AI requests, and is
never stored on the server. Its use is billed to your own Anthropic account.

This Space never uses a key of its own unless its owner sets `USE_SERVER_KEY=1` together with
`ANTHROPIC_API_KEY` as Space secrets.
