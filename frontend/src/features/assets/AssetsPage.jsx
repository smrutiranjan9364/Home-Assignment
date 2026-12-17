import { useApp } from "../../context/AppContext";
import { useState } from "react";
import { useData, usePageSize } from "../../hooks";
import { can } from "../../lib/utils";
import { PageHeading } from "../../components/PageHeading";
import { ArrowUpRight, MapPin, Plus, Search, Upload } from "lucide-react";
import { ErrorMessage } from "../../components/ErrorMessage";
import { SortableHeader } from "../../components/SortableHeader";
import { items, timeAgo } from "../../api/client";
import { Link } from "react-router-dom";
import { AssetIcon } from "../../components/AssetIcon";
import { Badge } from "../../components/Badge";
import { EmptyState } from "../../components/EmptyState";
import { Pagination } from "../../components/Pagination";
import { AssetForm } from "./AssetForm";
import { ImportForm } from "./ImportForm";

export function AssetsPage() {
  const { me, revision } = useApp();
  const params = new URLSearchParams(location.search);
  const [search, setSearch] = useState(""),
    [zone, setZone] = useState(params.get("zone") || ""),
    [category, setCategory] = useState(""),
    [active, setActive] = useState("true"),
    [page, setPage] = useState(1),
    [sort, setSort] = useState({ field: "name", dir: "asc" }),
    [size] = usePageSize(),
    [modal, setModal] = useState(
      params.has("new") && can(me, "asset.create") ? "create" : null,
    );
  const query = new URLSearchParams({
    search,
    zone,
    category,
    active,
    page,
    page_size: size,
    ordering: `${sort.dir === "desc" ? "-" : ""}${sort.field}`,
  });
  const { data, error, loading } = useData(`assets/?${query}`, revision);
  const sortProps = { sort, setSort, setPage };
  const filter = (setter) => (e) => {
    setter(e.target.value);
    setPage(1);
  };
  return (
    <>
      <PageHeading
        title="Your asset directory."
        text="Find, manage, and follow every tagged asset."
      >
        <>
          {can(me, "asset.import") && (
            <button className="button" onClick={() => setModal("import")}>
              <Upload size={16} />
              Import CSV
            </button>
          )}
          {can(me, "asset.create") && (
            <button
              className="button primary"
              onClick={() => setModal("create")}
            >
              <Plus size={17} />
              Add asset
            </button>
          )}
        </>
      </PageHeading>
      <div className="panel table-panel">
        <div className="table-toolbar">
          <div className="search-field">
            <Search size={18} />
            <input
              aria-label="Search assets"
              placeholder="Search name, tag, or assignee…"
              value={search}
              onChange={filter(setSearch)}
            />
          </div>
          <select
            aria-label="Filter zone"
            value={zone}
            onChange={filter(setZone)}
          >
            <option value="">All visible zones</option>
            {me.zones.map((z) => (
              <option key={z.id} value={z.id}>
                {z.name}
              </option>
            ))}
          </select>
          <input
            className="category-filter"
            aria-label="Filter category"
            list="filter-categories"
            placeholder="All categories"
            value={category}
            onChange={filter(setCategory)}
          />
          <datalist id="filter-categories">
            <option>Tools</option>
            <option>Gauges</option>
            <option>Laptops</option>
          </datalist>
          <select
            aria-label="Filter status"
            value={active}
            onChange={filter(setActive)}
          >
            <option value="true">Active assets</option>
            <option value="false">Inactive assets</option>
            <option value="all">All statuses</option>
          </select>
        </div>
        <ErrorMessage error={error} />
        <div className="table-scroll">
          <table>
            <thead>
              <tr>
                <SortableHeader
                  label="Asset / tag ID"
                  field="name"
                  {...sortProps}
                />
                <SortableHeader
                  label="Category"
                  field="category"
                  {...sortProps}
                />
                <SortableHeader label="Location" field="zone" {...sortProps} />
                <SortableHeader
                  label="Assigned to"
                  field="assigned_to"
                  {...sortProps}
                />
                <SortableHeader
                  label="Last seen"
                  field="last_seen"
                  {...sortProps}
                />
                <th>Status</th>
                <th />
              </tr>
            </thead>
            <tbody>
              {items(data).map((a) => (
                <tr key={a.id}>
                  <td className="cell-title">
                    <Link className="asset-cell" to={`/assets/${a.id}`}>
                      <AssetIcon category={a.category} />
                      <span>
                        <strong>{a.name}</strong>
                        <small>{a.tag_id}</small>
                      </span>
                    </Link>
                  </td>
                  <td data-label="Category">{a.category}</td>
                  <td data-label="Location">
                    <span className="location-cell">
                      <MapPin size={14} />
                      {a.zone_name || "Unassigned"}
                    </span>
                  </td>
                  <td data-label="Assigned to">{a.assigned_to || "—"}</td>
                  <td data-label="Last seen">{timeAgo(a.last_seen)}</td>
                  <td data-label="Status">
                    <Badge
                      tone={!a.active ? "gray" : a.unseen ? "amber" : "green"}
                    >
                      {!a.active ? "Inactive" : a.unseen ? "Unseen" : "Tracked"}
                    </Badge>
                  </td>
                  <td className="cell-action">
                    <Link to={`/assets/${a.id}`} aria-label={`View ${a.name}`}>
                      <ArrowUpRight size={17} />
                    </Link>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {!items(data).length && (
          <EmptyState>
            {loading ? "Loading assets…" : "No assets match your filters."}
          </EmptyState>
        )}
        <Pagination data={data} page={page} setPage={setPage} />
      </div>
      {modal === "create" && <AssetForm onClose={() => setModal(null)} />}{" "}
      {modal === "import" && <ImportForm onClose={() => setModal(null)} />}
    </>
  );
}
