# Inventory Builder: instructions for an LLM editing project JSON

Edit the existing project document in place. Keep its envelope, IDs, activity
relationships, main outputs, scaling settings and unrelated data intact.
The current schema version is 4. The new optional field is a JSON boolean
on an individual inventory row:

`project.molecules[i].rows[j].amountUnknown`

## When to use it

- Use `"amountUnknown": true` only when the flow is known to exist but its
  quantity is intentionally left unknown. This is a documented placeholder,
  not a zero, estimate, missing dataset or unresolved provider choice.
- For a quantified flow, omit the flag or use `false`. Keep a measured zero
  as `"totalValue": "0"`. A known amount with no suitable dataset stays a
  normal flow and must not be marked unknown to avoid validation.
- Never set this flag on the main output. Preserve the activity's
  `mainOutputRowId`, the main row's `outputRole: "main"`, positive recorded
  amount and unit. Do not create a dependency or choose an ecoinvent dataset,
  elementary flow or waste provider for a placeholder. If a row is already
  connected or quantified, ask for confirmation before removing information.

## Example

Insert this object in the appropriate activity's `rows` array. Generate a
project-wide unique row ID and choose the next order within that section.
For an existing row keep its ID, order and documentation.

```json
{
  "id": "row-67dfee9b-81f2-4b8e-966d-dde569fe56ea",
  "section": "INPUT",
  "outputRole": "",
  "order": 3,
  "objectKind": "molecule",
  "name": "Ethanol",
  "amountUnknown": true,
  "totalValue": "",
  "unit": "",
  "amountSource": "",
  "uncertaintyEnabled": false,
  "description": "Used for rinsing. Consumption was not recorded.",
  "reference": "Laboratory notebook, run 12",
  "notes": "Measure at the next run.",
  "ecoinventStatus": "unchecked",
  "linkedMoleculeId": null
}
```

For a secondary output use `"section": "OUTPUT"` and `"outputRole": "other"`.
Use `"objectKind": "generic_object"` for materials, equipment, energy,
transport or services instead of chemical substances. Keep known identity
fields (CAS, synonyms, PubChem identity) and evidence. Do not invent sources.

## Checks before returning the JSON

1. Use the boolean `true`, not the strings `"true"` or `"unknown"`. Do not
   place the flag on an activity or in the documentation or data-source fields.
2. Omit or clear `reactionValue`, `cleaningValue`, `totalValue`, `totalScaledValue`,
   `scaledUnit`, `minimumValue`, `maximumValue`, and `amountSource`. Disable
   uncertainty. Leave `unit` empty if unknown. Do not estimate a quantity.
3. Leave dataset identifiers, dataset metadata and openLCA flow fields empty.
   No entry in `project.links` may use this row as `sourceRowId`.
4. The app lists these rows under **Error center > Unknowns** without adding
   errors or warnings. They remain in the project JSON and documentation but
   are excluded from scaling, mass totals and openLCA exchanges. Calculated
   impacts therefore cover only the included inventory.
5. When a quantity becomes available, remove the flag or set it to `false`,
   enter the recorded amount and unit, document the measurement or estimate,
   and select the appropriate data source. Normal validation resumes.
