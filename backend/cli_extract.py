import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.core.extractor_pipeline import run_extraction


def main() -> None:
    parser = argparse.ArgumentParser(description="BG3 Viet Hoa Studio - Read-only extractor CLI")
    parser.add_argument("--game-data", default="", help="Path to Baldur's Gate 3\\Data (read-only)")
    parser.add_argument("--release-dir", default="", help="Path to existing Viet Hoa release folder (read-only)")
    parser.add_argument("--no-seed", action="store_true", help="Skip seeding from bg3_viethoa.bg3vh and glossary JSON")
    parser.add_argument("--max-dialogs", type=int, default=0, help="0 = all dialogs")
    parser.add_argument("--portraits", type=int, default=200, help="Pre-extracted portrait count")
    args = parser.parse_args()

    def cb(phase, pct, detail, _counts):
        print(f"[{pct:3d}%] ({phase}) {detail}", flush=True)

    counts = run_extraction(
        game_data_dir=args.game_data,
        release_dir=args.release_dir,
        seed_viethoa=not args.no_seed,
        max_dialogs=args.max_dialogs,
        extract_portraits_limit=args.portraits,
        progress_cb=cb,
    )
    print("\n=== EXTRACTION SUMMARY ===")
    print(json.dumps(counts, ensure_ascii=False, indent=2), flush=True)


if __name__ == "__main__":
    main()
