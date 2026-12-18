import { useCallback, useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { get } from "../api";
import PropertyForm from "../components/PropertyForm";
import { Button, EmptyState, Notice, PageHeader, Spinner, UnitStrip } from "../components/ui";
import { TYPE_LABELS } from "../format";
import { PROPERTY_ART } from "../art/illustrations";
import { MapPin, Plus } from "lucide-react";

export default function Properties() {
  const nav = useNavigate();
  const [search, setSearch] = useState("");
  const [type, setType] = useState("");
  const [archived, setArchived] = useState(false);
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  const [adding, setAdding] = useState(false);

  const load = useCallback(async () => {
    const qs = new URLSearchParams({ per_page: "50" });
    if (search) qs.set("search", search);
    if (type) qs.set("type", type);
    if (archived) qs.set("archived", "true");
    try { setData(await get(`/api/properties?${qs}`)); setError(""); }
    catch (e) { setError(e.message); }
  }, [search, type, archived]);

  useEffect(() => {
    const t = setTimeout(load, 250); // debounce typing
    return () => clearTimeout(t);
  }, [load]);

  const filtering = search || type || archived;

  return (
    <div>
      <PageHeader eyebrow="Portfolio" title="Properties" actions={<Button onClick={() => setAdding(true)}><Plus size={16} />Add property</Button>}>
        {data && `${data.total} propert${data.total === 1 ? "y" : "ies"}`}
      </PageHeader>

      <div className="mb-5 flex flex-wrap items-center gap-3">
        <input aria-label="Search properties" placeholder="Search by name, address or city" value={search}
          onChange={(e) => setSearch(e.target.value)}
          className="min-h-10 w-full rounded-md border border-line bg-white px-3 text-sm sm:w-72" />
        <select aria-label="Filter by type" value={type} onChange={(e) => setType(e.target.value)}
          className="min-h-10 rounded-md border border-line bg-white px-3 text-sm">
          <option value="">All types</option>
          {Object.entries(TYPE_LABELS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
        </select>
        <label className="flex items-center gap-2 text-sm">
          <input type="checkbox" checked={archived} onChange={(e) => setArchived(e.target.checked)} className="h-4 w-4 accent-pine" />
          Show archived
        </label>
      </div>

      {error && <Notice>{error}</Notice>}
      {!data && !error && <Spinner />}
      {data && data.items.length === 0 && (
        filtering
          ? <EmptyState art="properties" title="No properties match" body="Try a different search or clear the filters." />
          : <EmptyState art="properties" title="Add your first property"
              body="Start with a house or a building. You can add flats and rooms, each with its own rent, afterwards."
              action={<Button onClick={() => setAdding(true)}>Add property</Button>} />
      )}
      {data && data.items.length > 0 && (
        <ul className="grid gap-5 sm:grid-cols-2 xl:grid-cols-3">
          {data.items.map((p) => {
            const Art = PROPERTY_ART[p.property_type] || PROPERTY_ART.house;
            return (
              <li key={p.id}>
                <Link to={`/properties/${p.id}`} className="surface surface-hover block overflow-hidden">
                  <div className="relative h-36 bg-sky">
                    <Art className="h-full w-full" />
                    <span className="absolute left-3 top-3 rounded-full bg-white/90 px-2.5 py-0.5 text-xs font-semibold shadow-sm backdrop-blur">
                      {TYPE_LABELS[p.property_type]}
                    </span>
                  </div>
                  <div className="p-4">
                    <h2 className="text-lg font-bold">{p.name}</h2>
                    <p className="mt-0.5 flex items-center gap-1 text-sm text-muted"><MapPin size={14} />{p.address_line}, {p.city}</p>
                    <div className="mt-4 flex items-center justify-between gap-3 border-t border-line pt-3">
                      <UnitStrip total={p.unit_count} occupied={p.occupied_count} />
                      <p className="num shrink-0 text-sm font-semibold text-muted">
                        {p.unit_count ? `${p.occupied_count}/${p.unit_count} occupied` : "No units"}
                      </p>
                    </div>
                  </div>
                </Link>
              </li>
            );
          })}
        </ul>
      )}

      {adding && (
        <PropertyForm onClose={() => setAdding(false)} onSaved={(p) => nav(`/properties/${p.id}`)} />
      )}
    </div>
  );
}
