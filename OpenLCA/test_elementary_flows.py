import json
import tempfile
import unittest
import zipfile
from pathlib import Path

import build_openlca_package as generator


FOSSIL_CO2 = "349b29d1-3e58-4c66-98b9-9d1a076efd2e"


def three_activity_project():
    molecules = []
    for key, product_amount, emission_amount, upstream_amount in (
        ("A", 2, 6, 0), ("B", 8, 4, 4), ("C", 4, 3, 2)
    ):
        output_id = f"product-{key}"
        molecule = {
            "id": f"elementary-smoke-test-{key}",
            "name": f"Elementary flow test - stage {key}",
            "mainOutputRowId": output_id,
            "referenceProductName": f"Test product {key}",
            "rows": [
                {"id": output_id, "name": f"Test product {key}", "section": "OUTPUT",
                 "outputRole": "main", "order": 1, "totalValue": str(product_amount), "unit": "kg"},
                {"id": f"co2-{key}", "name": "Direct fossil carbon dioxide", "section": "OUTPUT",
                 "order": 2, "totalValue": str(emission_amount), "unit": "kg",
                 "openLcaFlowType": "ELEMENTARY_FLOW", "openLcaElementaryFlowUuid": FOSSIL_CO2},
            ],
        }
        if molecules:
            producer = molecules[-1]
            molecule["rows"].append(
                {"id": f"input-{key}", "name": producer["referenceProductName"], "section": "INPUT",
                 "order": 1, "totalValue": str(upstream_amount), "unit": "kg",
                 "linkedMoleculeId": producer["id"]},
            )
        if key in {"A", "C"}:
            molecule.update(scaleReferenceAmount=str(product_amount), scaleTargetAmount="1", scaleUnit="kg")
            for row in molecule["rows"]:
                row.update(totalScaledValue=str(float(row["totalValue"]) / product_amount), scaledUnit="kg")
        molecules.append(molecule)
    return {"schemaVersion": 4, "project": {"name": "Elementary flow scaling test", "molecules": molecules}}


class SecondaryProductTests(unittest.TestCase):
    def setUp(self):
        self.document = three_activity_project()
        self.stage = self.document["project"]["molecules"][-1]
        self.row = {
            "id": "secondary", "name": "Recovered material", "section": "OUTPUT",
            "outputRole": "other", "secondaryProductNoCredit": True, "unit": "kg",
            "totalValue": "0.8", "totalScaledValue": "999", "reference": "Weighing log",
            "notes": "No subsequent use modelled", "evidenceLedger": {"code": "test-code"},
        }

    def package(self):
        prepared, _ = generator.prepare_project_document(self.document)
        package, diagnostics = generator.build_package(prepared, {}, generator.empty_provider_index())
        self.assertEqual(generator.conversion_errors(diagnostics, package), [])
        return package

    def test_exported_descriptions_and_provenance_match_original_project(self):
        self.stage["rows"].append(self.row)
        self.stage["documentation"] = {
            "referenceAndScope": "Pilot plant\nSwitzerland, 2025",
            "calculationNotes": "Input: 4 kg\n\nSource: https://example.org/plant",
            "evidenceLedger": {"code": "process-code", "year": "2025"},
        }
        rows = {row["id"]: row for row in self.stage["rows"]}
        for row in rows.values():
            row.update(reference=f"{row['name']}\nhttps://example.org/log?x=1&y=2",
                       notes="  Balance:\r\n2 kg + 500 g", evidenceLedger={"code": "row-code"})
        prepared, _ = generator.prepare_project_document(self.document)
        package, diagnostics = generator.build_package(prepared, {}, generator.empty_provider_index())
        pid = generator.stable_uuid("proxy-process", self.stage["id"])
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "export"
            generator.write_package_files(root, package, diagnostics)
            generator.zip_directory(root, root.with_suffix(".zip"))
            with zipfile.ZipFile(root.with_suffix(".zip")) as archive:
                process = json.loads(archive.read(f"processes/{pid}.json"))
        doc = self.stage["documentation"]
        self.assertEqual(process["description"],
                         f"ACTIVITY CONTEXT AND BOUNDARY\n{doc['referenceAndScope']}\n\n"
                         f"SOURCES, CALCULATIONS AND ASSUMPTIONS\n{doc['calculationNotes']}")
        metadata = process["otherProperties"]
        self.assertEqual(metadata["proxyAppDocumentation"], doc)
        for exchange in process["exchanges"]:
            source = metadata["proxyAppExchanges"][str(exchange["internalId"])]
            row = rows.pop(source["id"])
            self.assertEqual(source["evidenceLedger"], row["evidenceLedger"])
            self.assertEqual(exchange["description"],
                             f"REFERENCE\n{row['reference']}\n\nADDITIONAL NOTES\n{row['notes']}")
        self.assertFalse(rows)

    def test_no_credit_is_a_scaled_output_only(self):
        before = self.package()
        self.stage["rows"].append(self.row)
        after = self.package()
        process_id = generator.stable_uuid("proxy-process", self.stage["id"])
        process = after["processes"][process_id]
        extra = process["exchanges"][-1]
        expected = before["processes"][process_id]
        self.assertEqual(extra["internalId"], expected["lastInternalId"] + 1)
        expected["lastInternalId"] = extra["internalId"]
        expected["exchanges"].append(extra)
        key = str(extra["internalId"])
        source = process["otherProperties"]["proxyAppExchanges"][key]
        self.assertEqual(source["id"], self.row["id"])
        self.assertEqual(source["evidenceLedger"], self.row["evidenceLedger"])
        expected["otherProperties"]["proxyAppExchanges"][key] = source
        self.assertEqual(before["processes"], after["processes"])
        self.assertNotIn("allocationFactors", process)
        self.assertNotIn("defaultProvider", extra)
        for field in ("isAvoidedProduct", "isInput", "isQuantitativeReference"):
            self.assertIs(extra[field], False)
        self.assertEqual(extra["amount"], 0.2)
        self.assertEqual(extra["unit"]["name"], "kg")
        self.assertEqual(extra["description"], "REFERENCE\nWeighing log\n\nADDITIONAL NOTES\nNo subsequent use modelled")
        flow_id = extra["flow"]["@id"]
        self.assertEqual(after["flows"][flow_id]["flowType"], "PRODUCT_FLOW")
        self.assertEqual(set(after["flows"]) - set(before["flows"]), {flow_id})
        self.stage["rows"].append(dict(self.row, id="second", unit="g", totalValue="2"))
        self.row["name"] = "Renamed material"
        repeated = self.package()
        self.assertEqual(repeated["flows"][flow_id]["name"], "Renamed material")
        self.assertEqual(len(repeated["flows"]), len(before["flows"]) + 2)

    def test_conflicts_do_not_silently_change_the_model(self):
        for changes in (
            {"section": "INPUT"}, {"outputRole": "main"}, {"isReferenceOutput": True},
            {"amountUnknown": True}, {"secondaryProductNoCredit": "false"},
            {"linkedMoleculeId": "foreign"}, {"ecoinventDatasetUuid": "foreign"},
            {"openLcaFlowType": "ELEMENTARY_FLOW"}, {"openLcaWasteFlowUuid": "foreign"},
            {"totalValue": "0"}, {"totalValue": "-1"}, {"totalValue": "nan"},
            {"unit": ""}, {"unit": "invalid"}, {"id": ""}, {"id": "co2-C"},
        ):
            with self.subTest(changes=changes):
                self.stage["rows"].append({**self.row, **changes})
                with self.assertRaises(ValueError):
                    self.package()
                self.stage["rows"].pop()
        self.stage["rows"].append(self.row)
        self.stage["mainOutputRowId"] = self.row["id"]
        with self.assertRaises(ValueError):
            self.package()

    def test_missing_reference_does_not_promote_secondary_product(self):
        self.stage["rows"] = [self.row]
        self.stage.pop("mainOutputRowId")
        with self.assertRaisesRegex(ValueError, "no unambiguous main output"):
            self.package()


class ElementaryFlowTests(unittest.TestCase):
    def test_unknown_placeholders_do_not_change_exchanges(self):
        document = three_activity_project()
        baseline, _ = generator.build_package(document, {}, generator.empty_provider_index())
        activity = document["project"]["molecules"][0]
        activity["rows"].extend([
            {"id": "unknown-in", "section": "INPUT", "name": "Pending", "amountUnknown": True},
            {"id": "unknown-out", "section": "OUTPUT", "name": "Pending", "amountUnknown": True,
             "totalValue": "400", "totalScaledValue": "200", "unit": "kg",
             "openLcaFlowType": "ELEMENTARY_FLOW", "openLcaElementaryFlowUuid": "stale"},
        ])
        prepared, _ = generator.prepare_project_document(document)
        package, diagnostics = generator.build_package(prepared, {}, generator.empty_provider_index())
        self.assertEqual(generator.conversion_errors(diagnostics, package), [])
        self.assertEqual(diagnostics["counts"]["skippedRows"], 0)
        for key, process in baseline["processes"].items():
            self.assertEqual(package["processes"][key]["exchanges"], process["exchanges"])

    def test_unknown_cannot_replace_reference_or_use_string_flag(self):
        document = three_activity_project()
        row = document["project"]["molecules"][0]["rows"][0]
        for flag, message in [(True, "main output"), ("false", "boolean")]:
            row["amountUnknown"] = flag
            with self.assertRaisesRegex(ValueError, message):
                generator.prepare_project_document(document)

    def test_package_preserves_elementary_ids_and_scales_with_main_outputs(self):
        document, _ = generator.prepare_project_document(three_activity_project())
        package, diagnostics = generator.build_package(document, {}, generator.empty_provider_index())

        self.assertEqual(diagnostics["counts"]["matchedElementaryFlows"], 3)
        self.assertEqual(diagnostics["counts"]["linkedProxyRows"], 2)
        self.assertNotIn(FOSSIL_CO2, package["flows"])
        for key, expected_output, expected_emission in (("A", 1, 3), ("B", 8, 4), ("C", 1, 0.75)):
            process_id = generator.stable_uuid("proxy-process", f"elementary-smoke-test-{key}")
            exchanges = package["processes"][process_id]["exchanges"]
            output = next(exchange for exchange in exchanges if exchange["isQuantitativeReference"])
            emission = next(exchange for exchange in exchanges if exchange["flow"]["@id"] == FOSSIL_CO2)
            self.assertEqual(output["amount"], expected_output)
            self.assertEqual(emission["amount"], expected_emission)
            self.assertFalse(emission["isInput"])
            self.assertNotIn("defaultProvider", emission)

    def test_invalid_elementary_uuid_fails_conversion(self):
        document = three_activity_project()
        document["project"]["molecules"][0]["rows"][1]["openLcaElementaryFlowUuid"] = "unknown"
        with self.assertRaisesRegex(ValueError, "not in the ecoinvent 3.12 catalog"):
            generator.build_package(document, {}, generator.empty_provider_index())

    def test_scaled_exchange_uses_recorded_amount_and_unit_at_full_precision(self):
        for raw, unit, expected in (("0.000001", "kg", 2.5e-7), ("1000", "g", 0.25)):
            with self.subTest(unit=unit):
                document = three_activity_project()
                row = document["project"]["molecules"][2]["rows"][1]
                row.update(totalValue=raw, unit=unit, totalScaledValue="0", scaledUnit="kg")
                package, diagnostics = generator.build_package(document, {}, generator.empty_provider_index())
                self.assertEqual(generator.conversion_errors(diagnostics, package), [])
                process_id = generator.stable_uuid("proxy-process", "elementary-smoke-test-C")
                emission = next(x for x in package["processes"][process_id]["exchanges"] if x["flow"]["@id"] == FOSSIL_CO2)
                self.assertEqual(emission["amount"], expected)

    def test_missing_main_output_is_rejected(self):
        document = three_activity_project()
        document["project"]["molecules"][0]["rows"].pop(0)
        with self.assertRaisesRegex(ValueError, "no unambiguous main output"):
            generator.prepare_project_document(document)

    def test_unclassified_emission_blocks_export_even_when_another_flow_is_resolved(self):
        document = three_activity_project()
        document["project"]["molecules"][1]["rows"][1].pop("openLcaFlowType")
        package, diagnostics = generator.build_package(document, {}, generator.empty_provider_index())
        errors = generator.conversion_errors(diagnostics, package)
        self.assertTrue(any("stage B / Direct fossil carbon dioxide" in error for error in errors), errors)

    def test_uncertainty_range_is_documented_at_the_applied_scale(self):
        document = three_activity_project()
        row = document["project"]["molecules"][2]["rows"][1]
        row.update(uncertaintyEnabled=True, minimumValue="2", maximumValue="5")
        package, _ = generator.build_package(document, {}, generator.empty_provider_index())
        process_id = generator.stable_uuid("proxy-process", "elementary-smoke-test-C")
        emission = next(x for x in package["processes"][process_id]["exchanges"] if x["flow"]["@id"] == FOSSIL_CO2)
        self.assertIn("Scaled range in recorded units: 0.5 to 1.25 kg", emission["description"])
        self.assertNotIn("uncertainty", emission)

        row["minimumValue"] = "4"
        with self.assertRaisesRegex(ValueError, "bounds that contain the recorded amount"):
            generator.build_package(document, {}, generator.empty_provider_index())


if __name__ == "__main__":
    unittest.main()
