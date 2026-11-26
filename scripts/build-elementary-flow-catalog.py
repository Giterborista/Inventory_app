"""Extract the original ecoinvent flow identifiers from the ODbL Brightway snapshot."""

import argparse
import gzip
import json
from pathlib import Path
from uuid import UUID


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path)
    args = parser.parse_args()

    with gzip.open(args.snapshot, "rt", encoding="utf-8") as source:
        snapshot = json.load(source)
    correspondence = next(
        item for item in snapshot["correspondences"]
        if item["@id"].endswith("/ecoinvent-3.12")
    )
    units = {
        "KiloGM": "kg", "KiloBQ": "kBq", "M2": "m2", "M2-YR": "m2*a",
        "M3": "m3", "SCM_1ATM_15DEG_C_ISO": "m3", "MegaJ": "MJ", "M3-YR": "m3*a",
    }
    flows = {}
    for association in correspondence["xkos:madeOf"]:
        record = association["xkos:sourceConcept"]
        context = record["context"]
        compartment = context.split(" / ")[0]
        if compartment not in {"air", "water", "soil", "natural resource"}:
            continue
        flow_id = str(UUID(record["@id"].rsplit("/", 1)[-1]))
        if flow_id in flows:
            raise ValueError(f"Duplicate ecoinvent flow UUID: {flow_id}")
        flows[flow_id] = {
            "id": flow_id,
            "name": record["skos:prefLabel"],
            "context": context,
            "unit": units[record["qudt:hasUnit"]["@id"].rsplit("/", 1)[-1]],
            "section": "INPUT" if compartment == "natural resource" else "OUTPUT",
        }

    if len(flows) != 9830:
        raise ValueError(f"Expected 9830 environmental exchanges, found {len(flows)}")
    catalog = {
        "ecoinventVersion": "3.12",
        "source": "Brightway Labs, Brightway Flows 1.1.0 (https://doi.org/10.5281/zenodo.23554066)",
        "license": "ODbL-1.0",
        "flows": sorted(flows.values(), key=lambda flow: (flow["name"].casefold(), flow["context"], flow["id"])),
    }
    target = Path(__file__).resolve().parents[1] / "public" / "data" / "ecoinvent-elementary-flows-3.12.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(catalog, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
