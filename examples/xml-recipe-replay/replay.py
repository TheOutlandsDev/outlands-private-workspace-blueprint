#!/usr/bin/env python3
"""Check the released XML inspector with three disposable fictional recipes."""

import argparse
import csv
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import stat
import subprocess
import sys
from tempfile import TemporaryDirectory
from xml.etree.ElementTree import Element, SubElement, tostring
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
RELEASE = "xml-recipe-inspector-0.1.0"
RELEASE_SIZE = 121184
RELEASE_SHA256 = "2e3aaec7478ad17db29c6cf17d6e59631d981249e7f5022dc49cabe2f52f807b"
CASES = ("known_geometry", "missing_geometry", "invalid_calibration")
REPORTS = {"modules_summary.json", "measurements_summary.json",
           "overlay_line_line_summary.json", "overlay_line_line_summary.csv"}


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def load_inspector(archive, scratch):
    with archive.open("rb") as handle:
        data = handle.read(RELEASE_SIZE + 1)
    require(len(data) == RELEASE_SIZE and sha256(data).hexdigest() == RELEASE_SHA256,
            "XML Recipe Inspector archive does not match the pinned release.")
    runtime = scratch / "runtime"
    runtime.mkdir()
    with ZipFile(BytesIO(data)) as package:
        for member in ("xml_recipe_inspector.py", "xml_windows.py", "LICENSE"):
            (runtime / member).write_bytes(package.read(f"{RELEASE}/{member}"))
    return runtime / "xml_recipe_inspector.py"


def fields(node, values):
    for tag, value in values.items():
        SubElement(node, tag).text = str(value)


def recipe_bytes(seed, case):
    data = seed["recipe"]
    root = Element("Recipe")
    calibration = seed["invalid_calibration"] if case == "invalid_calibration" else data["calibration"]
    fields(SubElement(root, "PixelSize"), {"X": calibration})
    module = SubElement(SubElement(root, "Modules"), "Module")
    fields(module, {"ID": data["module_id"]})
    image = SubElement(SubElement(module, "GeometryImages"), "GeometryImage")
    fields(image, {"ImageID": data["image_id"], "Location": data["location"]})
    origin = SubElement(image, "Origin")
    fields(origin, {"X": data["origin"][0]})
    if case != "missing_geometry":
        fields(origin, {"Y": data["origin"][1]})
    measurement = SubElement(SubElement(root, "Measurements"), "Measurement")
    fields(measurement, {"ID": data["measurement_id"], "Type": "OVL_LN_LN",
                         "ImageID": data["image_id"], "Orientation": data["orientation"],
                         "NominalValue": data["nominal"]})
    for line in data["lines"]:
        points = SubElement(SubElement(measurement, "PointProperty"), "UserPoints")
        for x, y in line:
            fields(SubElement(points, "Point"), {"X": x, "Y": y})
    return tostring(root, encoding="utf-8", xml_declaration=True) + b"\n"


def fingerprint(root):
    result = {}
    for path in (root, *sorted(root.rglob("*"))):
        info = path.lstat()
        require(stat.S_ISDIR(info.st_mode) or stat.S_ISREG(info.st_mode), "Unexpected fixture entry type.")
        digest = sha256(path.read_bytes()).hexdigest() if stat.S_ISREG(info.st_mode) else None
        result[path.relative_to(root).as_posix()] = (
            info.st_dev, info.st_ino, info.st_mode, info.st_size, info.st_mtime_ns, digest,
        )
    return result


def verify_reports(output, seed, case):
    require({path.name for path in output.iterdir()} == REPORTS, f"{case}: unexpected report set.")
    expected = seed["expected"]
    module = dict(expected["module"])
    if case == "missing_geometry":
        module["origin_y"] = None
    modules = json.loads((output / "modules_summary.json").read_text(encoding="utf-8"))
    require(modules == [module], f"{case}: module geometry differs from the seed.")
    measurements = json.loads((output / "measurements_summary.json").read_text(encoding="utf-8"))
    measurement, = measurements
    require(measurement["id"] == seed["recipe"]["measurement_id"]
            and measurement["point_property_count"] == 2
            and [prop["user_points"] for prop in measurement["point_properties"]] == seed["recipe"]["lines"],
            f"{case}: measurement identity or line geometry differs from the seed.")
    overlay = expected["overlay"]
    overlays = json.loads((output / "overlay_line_line_summary.json").read_text(encoding="utf-8"))
    require(overlays == [overlay], f"{case}: the JSON midpoint row differs from the seed.")
    with (output / "overlay_line_line_summary.csv").open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        require(reader.fieldnames == list(overlay) and list(reader) == [{key: str(value) for key, value in overlay.items()}],
                f"{case}: the CSV midpoint row differs from the seed.")
    return module, measurement


def replay(scratch, tool, seed):
    inputs = scratch / "inputs"
    inputs.mkdir()
    reports = scratch / "reports"
    reports.mkdir()
    for case in CASES:
        (inputs / f"{case}.xml").write_bytes(recipe_bytes(seed, case))
    original_inputs, original_runtime = fingerprint(inputs), fingerprint(tool.parent)
    results = {}
    accepted_measurements = []
    for case in CASES:
        output = reports / case
        run = subprocess.run(
            [sys.executable, "-I", "-B", str(tool), str(inputs / f"{case}.xml"), "--out-dir", str(output)],
            stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", timeout=20,
        )
        require(fingerprint(inputs) == original_inputs and fingerprint(tool.parent) == original_runtime,
                f"{case}: inspector modified the fictional inputs or its runtime.")
        if case == "invalid_calibration":
            require(run.returncode == 2 and not run.stdout and len(run.stderr.splitlines()) == 1
                    and json.loads(run.stderr) == {"status": "error", "code": "NONFINITE_NUMBER"}
                    and not output.exists(), "Invalid calibration was not rejected before report creation.")
            results[case] = {"exit_code": 2, "code": "NONFINITE_NUMBER", "reports_created": False}
            continue
        require(run.returncode == 0 and not run.stderr and len(run.stdout.splitlines()) == 1
                and json.loads(run.stdout) == {"status": "ok", "modules": 1, "measurements": 1,
                                               "overlay_rows": 1, "files_written": 4},
                f"{case}: inspector did not report the exact expected counts.")
        module, measurement = verify_reports(output, seed, case)
        accepted_measurements.append(measurement)
        overlay = seed["expected"]["overlay"]
        results[case] = {"exit_code": 0, "origin_y": module["origin_y"], "measurement_preserved": True,
                         "delta_px": [overlay["delta_mid_x_px"], overlay["delta_mid_y_px"]],
                         "delta_um": [overlay["delta_mid_x_um"], overlay["delta_mid_y_um"]],
                         "json_csv_agree": True}
    require(accepted_measurements[0] == accepted_measurements[1], "Missing module geometry changed the measurement row.")
    require({path.name for path in reports.iterdir()} == {"known_geometry", "missing_geometry"},
            "Unexpected recipe report directory.")
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inspector-zip", type=Path, required=True)
    args = parser.parse_args()
    if not (3, 12) <= sys.version_info[:2] <= (3, 15):
        parser.error("Use Python 3.12 through 3.15 for the pinned tool release.")
    seed = json.loads((HERE / "seed.json").read_text(encoding="utf-8"))
    with TemporaryDirectory(prefix="xml-recipe-replay-", dir="/tmp") as directory:
        scratch = Path(directory)
        tool = load_inspector(args.inspector_zip, scratch)
        cases = replay(scratch, tool, seed)
    require(not scratch.exists(), "The disposable recipe directory was not removed.")
    print(json.dumps({"result": "PASS", "cases": cases, "inputs_unchanged": True,
                      "runtime_unchanged": True, "scratch_removed": True}, indent=2))


if __name__ == "__main__":
    main()
