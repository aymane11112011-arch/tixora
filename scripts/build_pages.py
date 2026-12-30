import json
import os
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB_DIR = ROOT / "web"
OUTPUT_DIR = ROOT / "build" / "pages"


def build_pages():
    supabase_url = os.getenv("SUPABASE_URL", "").strip().rstrip("/")
    supabase_anon_key = os.getenv("SUPABASE_ANON_KEY", "").strip()

    if OUTPUT_DIR.exists():
        shutil.rmtree(OUTPUT_DIR)
    shutil.copytree(WEB_DIR, OUTPUT_DIR)

    # Fichier .nojekyll pour GitHub Pages
    (OUTPUT_DIR / ".nojekyll").write_text("", encoding="utf-8")

    # Injection déterministe de la configuration Supabase
    config_js = (
        f"window.TIXORA_SUPABASE_URL = {json.dumps(supabase_url)};\n"
        f"window.TIXORA_SUPABASE_ANON_KEY = {json.dumps(supabase_anon_key)};\n"
    )
    config_path = OUTPUT_DIR / "assets" / "js" / "config.js"
    config_path.parent.mkdir(parents=True, exist_ok=True)
    config_path.write_text(config_js, encoding="utf-8")

    print(f"Build terminé dans {OUTPUT_DIR}")
    if not supabase_url or not supabase_anon_key:
        print("Attention : SUPABASE_URL ou SUPABASE_ANON_KEY non défini.")


if __name__ == "__main__":
    build_pages()