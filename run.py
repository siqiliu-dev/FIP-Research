"""Rebuild the paper from original data, or explicitly resume at a later stage."""
import argparse
from pathlib import Path
from fip.paths import RAW, WORK, ROOT, REFERENCE, initialize, output_dir
from fip import prepare, signals, trading, risk, report, figures


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw", type=Path, default=RAW)
    parser.add_argument("--work", type=Path, default=WORK)
    parser.add_argument("--start", choices=["raw", "signals", "trading", "analysis", "reference"], default="raw")
    args = parser.parse_args()
    stage, work = args.start, args.work
    data = work / "aggregates"
    if stage == "raw":
        data = initialize(args.raw, work)
        risk.factors(args.raw, data)
        prepare.prepare(args.raw, work)
    if stage in ("raw", "signals"):
        signals.construct(work, data)
    if stage in ("raw", "signals", "trading"):
        trading.simulate(work, data)
    if stage == "reference":
        data = REFERENCE / "inputs"
    dest = output_dir(ROOT / ("preview" if stage == "reference" else "results"))
    figures.draw(report.report(data, dest), dest)
    print("Read", data, "and wrote", dest)


if __name__ == "__main__":
    main()
