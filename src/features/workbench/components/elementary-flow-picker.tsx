"use client";

import { useEffect, useState } from "react";

import type { ReconstructionSection } from "@/features/workbench/types";

export type ElementaryFlow = {
  id: string;
  name: string;
  context: string;
  unit: string;
  section: ReconstructionSection;
};

let catalogRequest: Promise<ElementaryFlow[]> | undefined;

function loadCatalog() {
  catalogRequest ??= fetch("/data/ecoinvent-elementary-flows-3.12.json")
    .then(async (response) => {
      if (!response.ok) throw new Error("Catalog request failed.");
      const catalog: { flows: ElementaryFlow[] } = await response.json();
      return catalog.flows;
    })
    .catch((error) => {
      catalogRequest = undefined;
      throw error;
    });
  return catalogRequest;
}

export function ElementaryFlowPicker({
  initialQuery,
  section,
  onSelect,
}: {
  initialQuery: string;
  section: ReconstructionSection;
  onSelect: (flow: ElementaryFlow) => void;
}) {
  const [query, setQuery] = useState(initialQuery);
  const [flows, setFlows] = useState<ElementaryFlow[] | null>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    let active = true;
    void loadCatalog().then(
      (catalog) => { if (active) setFlows(catalog); },
      () => { if (active) setFailed(true); },
    );
    return () => { active = false; };
  }, []);

  const terms = query.toLowerCase().trim().split(/\s+/).filter(Boolean);
  const matches = terms.length ? flows?.filter((flow) => {
    if (flow.section !== section) return false;
    const searchable = `${flow.name} ${flow.context} ${flow.id}`.toLowerCase();
    return terms.every((term) => searchable.includes(term));
  }) : undefined;

  return (
    <div className="mt-4 border-l-2 border-mist px-4 py-3">
      <label className="block text-sm font-semibold text-ink" htmlFor="elementary-flow-search">
        Search ecoinvent 3.12 elementary flows
      </label>
      <input
        className="mt-2 w-full rounded-sm border border-mist bg-lab px-3 py-2 text-sm text-ink"
        id="elementary-flow-search"
        onChange={(event) => setQuery(event.target.value)}
        placeholder="Flow name, compartment or UUID"
        type="search"
        value={query}
      />
      <p aria-live="polite" className="mt-2 text-xs text-slate">
        {failed ? "The catalog could not load. Close the search and try again."
          : !flows ? "Loading elementary flows..."
            : !terms.length ? "Enter a name or compartment."
              : !matches?.length ? "No matching elementary flows."
                : matches.length > 30 ? `Showing 30 of ${matches.length} matches. Refine the search to narrow the list.`
                  : `${matches.length} matches`}
      </p>
      <ul className="mt-2 max-h-64 divide-y divide-mist/60 overflow-y-auto">
        {matches?.slice(0, 30).map((flow) => (
          <li key={flow.id}>
            <button className="block w-full px-2 py-2.5 text-left hover:bg-lab" onClick={() => onSelect(flow)} type="button">
              <span className="block text-sm font-semibold text-ink">{flow.name}</span>
              <span className="block text-xs text-slate">{flow.context} · {flow.unit}</span>
            </button>
          </li>
        ))}
      </ul>
    </div>
  );
}
