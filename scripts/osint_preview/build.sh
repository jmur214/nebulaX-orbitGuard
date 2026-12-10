#!/usr/bin/env bash
# Build a single-file, offline preview of the OSINT console from the REAL
# dashboard components, fed by a snapshot of the bundled real feed data run
# through the real feeder parsers and core aggregation.
#
#   scripts/osint_preview/build.sh [out.html]
#
# Needs: python3 with skyfield (as the sat-feed service), node, and the
# dashboard's node_modules (cd services/dashboard && npm ci).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
HERE="$ROOT/scripts/osint_preview"
DASH="$ROOT/services/dashboard"
OUT="${1:-$ROOT/osint-preview.html}"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

PY="${PYTHON:-python3}"
"$PY" "$HERE/snapshot.py" "$TMP/snapshot.json"

# JS: bundle the real components (React + satellite.js included).
NODE_PATH="$DASH/node_modules" npx --yes esbuild@0.24.2 "$HERE/entry.js" \
  --bundle --minify --format=iife --target=es2019 \
  --loader:.js=jsx --jsx=automatic \
  --alias:next/dynamic="$HERE/dynamic-shim.js" \
  --define:process.env.NODE_ENV='"production"' \
  --log-level=warning --outfile="$TMP/app.js"

# CSS: the dashboard's Tailwind config, scoped to the OSINT components.
{ printf '@tailwind base;\n@tailwind components;\n@tailwind utilities;\n'; cat "$DASH/src/styles/osint.css"; } > "$TMP/in.css"
(cd "$DASH" && npx tailwindcss -c tailwind.config.js -i "$TMP/in.css" -o "$TMP/app.css" \
  --content './src/components/osint/**/*.js' --minify 2>/dev/null)

"$PY" - "$TMP" "$OUT" "$DASH/public/osint/earth.jpg" <<'PYEOF'
import base64, sys, pathlib
tmp, out, earth = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2]), pathlib.Path(sys.argv[3])
snap = (tmp / "snapshot.json").read_text().replace("</", "<\\/")
js = (tmp / "app.js").read_text().replace("</script", "<\\/script")
css = (tmp / "app.css").read_text()
tex = "data:image/jpeg;base64," + base64.b64encode(earth.read_bytes()).decode()
fonts = ("https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@400;500;600"
         "&family=IBM+Plex+Sans+Condensed:wght@500;600&family=IBM+Plex+Sans:wght@400;500;600;700&display=swap")
html = f"""<title>OrbitGuard OSINT</title>
<meta name="claude:viewport-fit-sides" content="cover">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="{fonts}">
<style>{css}
html,body{{background:#090D14;color-scheme:dark}}
body::before{{content:"";position:fixed;inset:0 0 auto;height:env(safe-area-inset-top,0px);z-index:30;background:#090D14}}</style>
<div id="og-app"><div style="min-height:100vh;background:#090D14;color:#6B778C;font:14px system-ui;padding:96px 16px;text-align:center">Loading the OrbitGuard OSINT console…</div></div>
<script>window.__OG_SNAPSHOT__={snap};window.__OG_EARTH__="{tex}";</script>
<script>{js}</script>
"""
out.write_text(html)
print(f"wrote {out} ({out.stat().st_size // 1024} KB)")
PYEOF
