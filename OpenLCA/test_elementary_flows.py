import unittest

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


class ElementaryFlowTests(unittest.TestCase):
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


if __name__ == "__main__":
    unittest.main()
