"""Package the built, offline presentation replay with its computed results."""
import hashlib
import json
import argparse
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("output/CapacityPlanner-MVP.zip"))
    args = parser.parse_args()
    source = Path("dashboard/dist")
    target = args.output
    if target.exists():
        raise FileExistsError(target)
    if not (source / "pipeline/scenarios/spike/bundle.json").exists():
        raise RuntimeError("Build the scenario dashboard before packaging")
    target.parent.mkdir(exist_ok=True)
    with ZipFile(target, "x", compression=ZIP_DEFLATED) as archive:
        for path in source.rglob("*"):
            if path.is_file():
                archive.write(path, path.relative_to(source).as_posix())
        archive.writestr("START_DEMO.cmd",
                         '@echo off\r\ncd /d "%~dp0"\r\necho Open http://127.0.0.1:5180/ in your browser.\r\npython -m http.server 5180 --bind 127.0.0.1\r\n')
        archive.writestr("README-DEMO.txt", (
            "Capacity Planner presentation MVP\n\n"
            "Extract this ZIP, then run START_DEMO.cmd or run this command in the extracted folder:\n"
            "python -m http.server 5180 --bind 127.0.0.1\n"
            "Open http://127.0.0.1:5180/\n\n"
            "Choose Scenario: Spike & Recovery and click Replay workload.\n"
            "The 94-step demo shows quiet demand, a sustained capacity crunch, recovery and a second surge.\n"
            "Choose Sustained Surge for an 88-step alternative. Historical replay remains selectable.\n\n"
            "These labeled synthetic scenarios use dedicated trained models with a known scheduled-event signal.\n"
            "Replay displays saved actual inference, placement and SHAP outputs.\n"
            "The schedule-only baseline is included in the detailed metrics. Historical findings retain their limitations.\n"
            "The fixed capacity overlay is modeled, and the forecast horizon is five minutes.\n"
            "Metrics and the executed verification record are included in presentation-results/.\n"
        ))
        for name in ("metrics.json", "verification.json", "demo_verification.json", "forecast_validation.png"):
            archive.write(Path("results/mvp_scenarios") / name, "presentation-results/" + name)
    with ZipFile(target) as archive:
        assert archive.testzip() is None
        entries = len(archive.namelist())
    report = dict(archive=str(target), bytes=target.stat().st_size, files=entries,
                  sha256=hashlib.sha256(target.read_bytes()).hexdigest(), crc_verified=True)
    report_path = Path("results/mvp_scenarios") / (target.stem + "-package.json")
    if report_path.exists():
        raise FileExistsError(report_path)
    report_path.write_text(json.dumps(report, indent=2))
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
