"""Generate tools/id_registry.json from the current corpus manifest (title -> id).

This seeds the stable-id registry so future rebuilds never reshuffle ids when
new papers are added. Run once, then build_corpus.py maintains it."""

import json
import os

_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
manifest_path = os.path.join(_REPO_ROOT, "corpus", "_manifest.json")
registry_path = os.path.join(_REPO_ROOT, "tools", "id_registry.json")

manifest = json.load(open(manifest_path, encoding="utf-8"))
registry = {b["title"]: b["id"] for b in manifest["built"]}
json.dump(registry, open(registry_path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("registry entries:", len(registry))
