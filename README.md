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
