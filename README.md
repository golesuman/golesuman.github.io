# portfolio — golesuman.github.io

Static portfolio for GitHub Pages + custom domain via CNAME.

## Deploy (2 min)
1. Create repo named **`golesuman.github.io`** (public).
2. Copy contents of `portfolio-site/` to repo root:
   `index.html`, `styles.css`, `Suman_Tamang_Gole_DevOps.pdf`, `CNAME`, `.nojekyll`
3. Push → Settings → Pages → Deploy from branch → `main` / `/ (root)`.
4. Site live at `https://golesuman.github.io`.

## Custom domain (your plan)
1. Edit `CNAME` — replace with your domain, e.g.:
   `www.yourdomain.com`
   Single line, no protocol, no trailing slash.
2. DNS at your registrar:
   - Subdomain (`www`): `CNAME www → golesuman.github.io`
   - Apex (root): `A` → `185.199.108.153`, `.109`, `.110`, `.111` (GitHub Pages IPs)
3. Back in repo Settings → Pages → Custom domain → enter same domain → Save → Enforce HTTPS (wait 10-30 min).

## Local preview
`python3 -m http.server 8000` inside `portfolio-site/`, open `http://localhost:8000`.

## Update resume
Re-export PDF to `Resume/Suman_Tamang_Gole_DevOps.pdf`, then copy over `portfolio-site/Suman_Tamang_Gole_DevOps.pdf` so the Download button stays fresh.

## Blog
Posts are Markdown files in `blog/posts/` with front matter (`title`, `date`, `summary`,
optional `tags`, `slug`, `draft`). `build.py` generates the static pages:

```bash
cd portfolio-site
python3 build.py            # published posts only -> blog/index.html, blog/<slug>/index.html, blog/feed.xml
python3 build.py --drafts   # local preview including drafts (do not commit this output)
python3 -m http.server 8000 # preview at http://localhost:8000/blog/
```

The blog index has client-side search and pagination (3 posts per page), driven by
`assets/js/blog-list.js` with shareable `?q=` and `?page=` URLs. Without JavaScript
the full post list still renders; the controls stay hidden. No server-side work needed.

Commit the generated output (`blog/index.html`, `blog/<slug>/`, `blog/feed.xml`,
`blog/.generated.json`) together with the Markdown source and assets so GitHub Pages serves it.
The generator deletes pages for posts that were removed or switched back to draft.
Drafts are skipped in the HTML and RSS, but the Markdown file in `blog/posts/` is still
served publicly if committed — keep unpublished drafts out of the repo if that matters.
`blog/posts/_TEMPLATE.md` is ignored by the build; copy it to start a post.
Requires Python 3.10+ and `pip install markdown` (the `markdown` package).

## Labs
The Labs section in `index.html` links to the interactive lab apps. Each app lives in its own repo under `github.com/golesuman/<name>` and is served from its own GitHub Pages site — no app files are copied into this repo, so there is nothing to sync here.

| Lab | Live | Source |
| --- | --- | --- |
| Scale Studio — Interactive System Design | `https://golesuman.github.io/scale-studio/` | `https://github.com/golesuman/scale-studio` |
| Algo Tracer — LeetCode Patterns, Traced | `https://golesuman.github.io/algo-tracer/` | `https://github.com/golesuman/algo-tracer` |
| DB Internals — How Databases Work | `https://golesuman.github.io/db-internals/` | `https://github.com/golesuman/db-internals` |
| Computer Fundamentals — From Bits to the OS | `https://golesuman.github.io/computer-fundamentals/` | `https://github.com/golesuman/computer-fundamentals` |

To add a lab, add its card to the Labs section in `index.html`.
