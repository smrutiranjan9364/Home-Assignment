import { ArrowDown, ArrowUp, ChevronsUpDown } from "lucide-react";

export function SortableHeader({ label, field, sort, setSort, setPage }) {
  const active = sort.field === field,
    dir = active ? sort.dir : null;
  return (
    <th
      aria-sort={
        dir === "asc" ? "ascending" : dir === "desc" ? "descending" : "none"
      }
    >
      <button
        className={`sort-btn ${active ? "active" : ""}`}
        onClick={() => {
          setSort({ field, dir: active && dir === "asc" ? "desc" : "asc" });
          setPage(1);
        }}
      >
        {label}
        {dir === "asc" ? (
          <ArrowUp size={13} />
        ) : dir === "desc" ? (
          <ArrowDown size={13} />
        ) : (
          <ChevronsUpDown size={13} />
        )}
      </button>
    </th>
  );
}
