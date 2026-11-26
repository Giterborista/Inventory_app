# ecoinvent 3.12 elementary flows

The catalog is a subset of the ecoinvent 3.12 source concepts in
[Brightway Labs, Brightway Flows 1.1.0](https://doi.org/10.5281/zenodo.23554066).
It preserves the original ecoinvent names, identifiers and contexts. Unit symbols
are expressed as used in openLCA, and rows are flagged as emissions or resource
inputs. Economic and inventory indicator flows are excluded.

The catalog database is available under the
[Open Database License 1.0](https://opendatacommons.org/licenses/odbl/1-0/).
The [upstream attribution and license](https://flows.brightway.dev/download/)
apply to the source data. This catalog contains flow metadata only.

To regenerate the catalog from `harmonised-flows-simple.json.gz`, run
`python3 scripts/build-elementary-flow-catalog.py /path/to/harmonised-flows-simple.json.gz`.

Import the generated foreground JSON-LD ZIP into openLCA with ecoinvent 3.12
already installed. The converter references existing elementary flows by UUID
and writes each selected amount in the reference unit. Earlier Nexus releases
can have different UUIDs for some of the same elementary flows.
