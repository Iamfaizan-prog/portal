#!/usr/bin/env python3
import json
import re
import shutil
from datetime import datetime
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
NEW_DIR = BASE_DIR / "NEW 600 QUESTIONS"

MAPPINGS = {
    "Biology": {
        "target": BASE_DIR / "Biology_questions.json",
        "files": ["BIO.json", "BIO2.json", "BIO3.json"],
    },
    "Chemistry": {
        "target": BASE_DIR / "Chemistry_questions.json",
        "files": ["CHEM1.json", "CHEM2.json", "CHEM3.json"],
    },
    "Physics": {
        "target": BASE_DIR / "Physics_questions.json",
        "files": ["PHY.JSON", "PHY2.json", "phy3.json"],
    },
}


def norm_text(s: str) -> str:
    return re.sub(r"\s+", " ", (s or "").strip().lower())


def load_json(path: Path):
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def save_json(path: Path, data):
    with path.open("w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
        f.write("\n")


def main():
    if not NEW_DIR.exists():
        raise FileNotFoundError(f"Missing directory: {NEW_DIR}")

    loaded_sources = {}
    for subject, cfg in MAPPINGS.items():
        loaded_sources[subject] = []
        for fname in cfg["files"]:
            src_path = NEW_DIR / fname
            if not src_path.exists():
                raise FileNotFoundError(f"Missing source file: {src_path}")
            items = load_json(src_path)
            if not isinstance(items, list):
                raise ValueError(f"Expected list in {src_path}")
            loaded_sources[subject].append((fname, src_path, items))

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_dir = BASE_DIR / f"backup_before_merge_{stamp}"
    backup_dir.mkdir(parents=True, exist_ok=True)

    for subject, cfg in MAPPINGS.items():
        target_path = cfg["target"]
        shutil.copy2(target_path, backup_dir / target_path.name)

        main_items = load_json(target_path)
        if not isinstance(main_items, list):
            raise ValueError(f"Expected list in {target_path}")

        seen_q = {
            (norm_text(x.get("subject", subject)), norm_text(x.get("question", "")))
            for x in main_items
            if isinstance(x, dict)
        }
        seen_ids = {
            x.get("id") for x in main_items if isinstance(x, dict) and "id" in x
        }

        added = 0
        dupes = 0

        for fname, src_path, src_items in loaded_sources[subject]:
            shutil.copy2(src_path, backup_dir / src_path.name)
            for item in src_items:
                if not isinstance(item, dict):
                    continue
                q_key = (
                    norm_text(item.get("subject", subject)),
                    norm_text(item.get("question", "")),
                )
                if q_key in seen_q:
                    dupes += 1
                    continue

                entry = dict(item)
                entry.setdefault("subject", subject)
                orig_id = entry.get("id")
                if orig_id in seen_ids:
                    entry["original_id"] = entry.get("original_id", orig_id)
                    entry["id"] = f"NEW600_{orig_id}"
                else:
                    entry.setdefault("original_id", orig_id)
                entry.setdefault("source_file", f"NEW 600 QUESTIONS/{fname}")

                seen_q.add(q_key)
                if "id" in entry:
                    seen_ids.add(entry["id"])
                main_items.append(entry)
                added += 1

        save_json(target_path, main_items)
        print(
            f"[{subject}] +{added} added, {dupes} duplicates skipped -> "
            f"new total={len(main_items)}"
        )

    print(f"Backups saved to: {backup_dir}")


if __name__ == "__main__":
    main()
