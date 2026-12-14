"""IntegrityIQ bridge fixture (Phase 4, 14 Dec 2026).

Exports the bundled synthetic sample as clean CSV + data dictionary +
per-cell provenance, then — if an IntegrityIQ checkout is supplied —
runs its headless CLI over the clean CSV and records exactly what it
reports. Without IntegrityIQ it only writes the export pack and prints
the manual steps. It claims nothing the run did not show.

    python bridge_integrityiq.py [--integrityiq PATH] [--out DIR]
"""
import argparse
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import messy_intel as mi  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--integrityiq", default=None,
                    help="path to an IntegrityIQ checkout (contains cli.py)")
    ap.add_argument("--out", default=os.path.join(HERE, "bridge_fixture"))
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)

    text = open(os.path.join(HERE, "sample_messy.txt"), encoding="utf-8").read()
    df, _confs, metas = mi.parse_text_detailed(text)
    files = {
        "messy_clean.csv": mi.integrityiq_csv(df, metas),
        "data_dictionary.csv": mi.data_dictionary_csv(df, metas),
        "provenance.csv": mi.provenance_csv(df, metas),
    }
    for name, content in files.items():
        with open(os.path.join(args.out, name), "w", encoding="utf-8",
                  newline="") as fh:
            fh.write(content)
    print(f"Exported {len(df)} records -> {args.out} "
          f"({', '.join(files)})")

    if not args.integrityiq:
        print("No --integrityiq path given. Manual steps: in IntegrityIQ, "
              "upload messy_clean.csv (or run: python cli.py run --input "
              "<path>/messy_clean.csv --no-record). Expected: 30 rows "
              "profiled; gate/score are whatever IntegrityIQ reports — "
              "not predicted here.")
        return 0

    cli = os.path.join(args.integrityiq, "cli.py")
    proc = subprocess.run(
        [sys.executable, cli, "run", "--input",
         os.path.join(args.out, "messy_clean.csv"), "--no-record",
         "--out", args.out],
        capture_output=True, text=True)
    print(proc.stdout)
    if proc.stderr:
        print(proc.stderr, file=sys.stderr)
    result = {"exit_code": proc.returncode, "stdout": proc.stdout}
    report_path = os.path.join(args.out, "report.json")
    if os.path.exists(report_path):
        result["report"] = json.load(open(report_path, encoding="utf-8"))
    with open(os.path.join(args.out, "bridge_result.json"), "w",
              encoding="utf-8") as fh:
        json.dump(result, fh, indent=2, ensure_ascii=False, default=str)
    print(f"IntegrityIQ exit code: {proc.returncode} "
          "(0=PASS/PASS WITH WARNINGS, 1=FAIL, 2=INCOMPLETE/error)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
