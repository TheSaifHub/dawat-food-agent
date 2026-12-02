"""Builds the app's food-photo data from the approved staging set. Rerunnable; writes only inside mobile/.

    python mobile/scripts/make-photos.py        (from the repo root)

Reads  data/photo_staging/final_manifest.json   the approved photos (WebP 640 px, quality 80), with credits
       data/photo_staging/dishes_aliases.json   every dish, its category, veg flag, item count and Latin aliases (from the local dev DB)
       data/photo_staging/webp/*.webp
Writes mobile/assets/food/*.webp                the bundled photos
       mobile/src/data/photoAssets.ts           static require() map (Metro needs literal paths)
       mobile/src/data/photoData.ts             photo metadata + credits, dish/alias index, dish -> photo, dish -> family, family -> photo

The matching rules live in src/lib/photos.ts and are tested; this script only produces the tables they use.
"""
import json
import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ST = ROOT / "data" / "photo_staging"
APP = ROOT / "mobile"
OUT_ASSETS = APP / "assets" / "food"
OUT_DATA = APP / "src" / "data"

LICENCE_URL = {
    "CC0": "https://creativecommons.org/publicdomain/zero/1.0/",
    "CC BY-SA 4.0": "https://creativecommons.org/licenses/by-sa/4.0/",
    "CC BY-SA 3.0": "https://creativecommons.org/licenses/by-sa/3.0/",
    "CC BY 4.0": "https://creativecommons.org/licenses/by/4.0/",
    "CC BY 3.0": "https://creativecommons.org/licenses/by/3.0/",
    "Pexels License": "https://www.pexels.com/license/",
}


def norm(s: str) -> str:
    """The same normalisation as src/lib/photos.ts: lowercase ASCII words separated by single spaces."""
    return re.sub(r"[^a-z0-9]+", " ", s.lower()).strip()


def family(d: dict) -> str | None:
    """A dish's family, used only for the fallback photo when the dish has none of its own (same kind of dish, never a guess)."""
    i, c, v = d["id"], d["category"], d["isVeg"]
    if c == "biryani":
        return "biryani"
    gravy = {"kadai-paneer", "palak-paneer", "shahi-paneer", "paneer-tikka-masala", "mix-veg-curry", "aloo-gobi", "chana-masala", "thai-green-curry-veg",
             "kadai-chicken", "egg-curry", "mutton-curry", "chicken-tikka-masala", "fish-curry", "prawns-curry", "andhra-kodi-kura", "gongura-mutton",
             "gongura-chicken", "natu-kodi-pulusu", "chicken-korma", "mutton-korma", "mutton-rogan-josh", "thai-green-curry-chicken",
             "paneer-butter-masala", "butter-chicken", "chicken-curry"}
    if i in gravy:
        return "gravy"
    if i in {"butter-naan", "plain-naan", "garlic-naan", "tandoori-roti", "rumali-roti", "butter-roti", "aloo-paratha", "parota", "laccha-paratha", "chapati"}:
        return "bread"
    if c == "rice" and i not in {"mushroom-risotto", "rajma-chawal", "dal-khichdi", "mandi-rice"}:
        return "rice"
    if c == "kebab":
        return "kebab"
    if i.endswith("-dosa") or i in {"uttapam", "pesarattu"}:
        return "dosa"
    if i in {"jalebi", "rava-kesari", "phirni", "rasmalai", "sheer-khurma", "gulab-jamun"}:
        return "sweet"
    if i in {"masala-chai", "ginger-tea", "irani-chai"}:
        return "tea"
    if i in {"cappuccino", "cafe-latte", "americano", "espresso", "filter-coffee", "cold-coffee"}:
        return "coffee"
    if i in {"sweet-lassi", "mango-lassi"}:
        return "lassi"
    if c == "mandi" and not v:
        return "mandi"
    if c == "shawarma" and not v:
        return "shawarma"
    return None


# family + veg -> the representative photo: a dish id (the photo of that dish) or a label (a photo that has no dish of its own)
FAMILY_REP = {
    ("biryani", True): "dish:veg-dum-biryani",
    ("biryani", False): "dish:chicken-dum-biryani",
    ("gravy", True): "label:Mattar paneer (veg gravy-curry fallback)",
    ("gravy", False): "dish:chicken-curry",
    ("bread", True): "dish:garlic-naan",
    ("rice", True): "dish:jeera-rice",
    ("kebab", True): "dish:paneer-tikka",
    ("kebab", False): "label:Chicken kebab (non-veg kebab fallback)",
    ("dosa", True): "dish:masala-dosa",
    ("sweet", True): "dish:gulab-jamun",
    ("tea", True): "dish:masala-chai",
    ("coffee", True): "dish:cappuccino",
    ("lassi", True): "dish:mango-lassi",
    ("mandi", False): "label:Mandi-style chicken and rice (mandi fallback)",
    ("shawarma", False): "dish:chicken-shawarma-roll",
}


def main() -> int:
    photos = json.loads((ST / "final_manifest.json").read_text(encoding="utf-8"))
    dd = json.loads((ST / "dishes_aliases.json").read_text(encoding="utf-8"))
    dishes = {d["id"]: d for d in dd["dishes"]}

    OUT_ASSETS.mkdir(parents=True, exist_ok=True)
    OUT_DATA.mkdir(parents=True, exist_ok=True)
    for old in OUT_ASSETS.glob("*.webp"):
        old.unlink()
    meta, files = {}, {}
    for p in photos:
        pid = f"p{p['n']:03d}"
        src = ST / "webp" / p["webp"]
        if not src.exists():
            sys.exit(f"missing {src}")
        shutil.copy(src, OUT_ASSETS / p["webp"])
        files[pid] = p["webp"]
        lic = p["licence"]
        if lic not in LICENCE_URL:
            sys.exit(f"no licence URL for {lic}")
        meta[pid] = dict(label=p["label"], veg=bool(p["veg"]), source=p["source"], licence=lic, licenceUrl=LICENCE_URL[lic],
                         author=p["author"], pageUrl=p["page_url"], credit=p["credit"])

    # dish -> photo (only photos that show that dish)
    dish_photo, by_label = {}, {}
    for p in photos:
        pid = f"p{p['n']:03d}"
        by_label[p["label"]] = pid
        if p.get("role", "dish") == "dish":
            for did in p["dish_ids"]:
                if did not in dishes:
                    sys.exit(f"photo {pid} names an unknown dish {did}")
                dish_photo[did] = pid
    fam_of = {d["id"]: f for d in dd["dishes"] if (f := family(d))}
    fam_photo = {}
    for (fam, veg), rep in FAMILY_REP.items():
        kind, key = rep.split(":", 1)
        pid = dish_photo.get(key) if kind == "dish" else by_label.get(key)
        if not pid:
            sys.exit(f"no photo for family rep {rep}")
        fam_photo[f"{fam}:{'veg' if veg else 'nonveg'}"] = pid

    # name / alias index (normalised); a key may point to only one dish
    index, clash = {}, []
    for d in dd["dishes"]:
        for text in [d["name"], *d["aliases"]]:
            k = norm(text)
            if not k:
                continue
            if k in index and index[k] != d["id"]:
                clash.append((k, index[k], d["id"]))
                continue
            index[k] = d["id"]
    if clash:
        print("note: name/alias keys shared by two dishes (first kept):", clash[:8], file=sys.stderr)

    def ts(o) -> str:
        return json.dumps(o, ensure_ascii=False, indent=1, sort_keys=True)

    dish_table = {d["id"]: dict(n=d["name"], c=d["category"], v=bool(d["isVeg"])) for d in dd["dishes"]}
    (OUT_DATA / "photoData.ts").write_text(
        "// GENERATED by mobile/scripts/make-photos.py. Do not edit by hand; rerun the script.\n"
        "// Photo metadata and credits, the dish/alias index, and the dish -> photo and family -> photo tables.\n\n"
        "export type PhotoMeta = { label: string; veg: boolean; source: string; licence: string; licenceUrl: string; author: string; pageUrl: string; credit: string };\n"
        "export type DishRow = { n: string; c: string; v: boolean };\n\n"
        f"export const PHOTOS: Record<string, PhotoMeta> = {ts(meta)};\n\n"
        f"/** Every dish (name, DB category, veg flag). */\nexport const DISHES: Record<string, DishRow> = {ts(dish_table)};\n\n"
        f"/** Normalised dish names and Latin aliases -> dish id. */\nexport const NAME_INDEX: Record<string, string> = {ts(index)};\n\n"
        f"/** Dishes that have a photo of their own. */\nexport const DISH_PHOTO: Record<string, string> = {ts(dish_photo)};\n\n"
        f"/** Dish -> family (used only for the fallback photo). */\nexport const FAMILY_OF: Record<string, string> = {ts(fam_of)};\n\n"
        f"/** 'family:veg' | 'family:nonveg' -> photo id. */\nexport const FAMILY_PHOTO: Record<string, string> = {ts(fam_photo)};\n\n"
        f"/** Items per dish in the menu data this was built from (for tests and reports). */\nexport const ITEMS_PER_DISH: Record<string, number> = {ts({d['id']: d['items'] for d in dd['dishes']})};\n",
        encoding="utf-8",
    )
    lines = ["// GENERATED by mobile/scripts/make-photos.py. Metro needs literal require() paths, so this is a plain list.", "", "export const PHOTO_FILES: Record<string, number> = {"]
    for pid, fn in sorted(files.items()):
        lines.append(f"  {pid}: require('../../assets/food/{fn}'),")
    lines += ["};", ""]
    (OUT_DATA / "photoAssets.ts").write_text("\n".join(lines), encoding="utf-8")

    total = sum(f.stat().st_size for f in OUT_ASSETS.glob("*.webp"))
    print(f"{len(photos)} photos copied ({total // 1024} KB), {len(dish_photo)} dishes with their own photo, {len(fam_photo)} family photos, {len(index)} name/alias keys")
    return 0


if __name__ == "__main__":
    sys.exit(main())
