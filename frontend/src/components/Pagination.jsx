import { PAGE_SIZES, usePageSize } from "../hooks/index";
import {
  ChevronLeft,
  ChevronRight,
  ChevronsLeft,
  ChevronsRight,
} from "lucide-react";

export function pageWindow(page, total) {
  if (total <= 7) return Array.from({ length: total }, (_, i) => i + 1);
  const pages = new Set([1, total, page - 1, page, page + 1]);
  if (page <= 3) [2, 3, 4].forEach((n) => pages.add(n));
  if (page >= total - 2)
    [total - 1, total - 2, total - 3].forEach((n) => pages.add(n));
  const sorted = [...pages]
    .filter((n) => n >= 1 && n <= total)
    .sort((x, y) => x - y);
  return sorted.flatMap((n, i) =>
    i && n - sorted[i - 1] > 1 ? ["…", n] : [n],
  );
}
export function Pagination({ data, page, setPage }) {
  const [size, setSize] = usePageSize();
  if (!data?.count) return null;
  const current = data.page ?? page,
    pageSize = data.page_size ?? size,
    total = data.total_pages ?? Math.ceil(data.count / pageSize),
    from = (current - 1) * pageSize + 1,
    to = Math.min(current * pageSize, data.count);
  const go = (n) => setPage(Math.min(Math.max(1, n), total));
  return (
    <nav className="pagination" aria-label="Pagination">
      <div className="pagination-info">
        <span>
          Showing <strong>{from}</strong>–<strong>{to}</strong> of{" "}
          <strong>{data.count}</strong>
        </span>
        <label className="page-size">
          Rows
          <select
            aria-label="Rows per page"
            value={size}
            onChange={(e) => {
              setSize(Number(e.target.value));
              setPage(1);
            }}
          >
            {PAGE_SIZES.map((n) => (
              <option key={n} value={n}>
                {n}
              </option>
            ))}
          </select>
        </label>
      </div>
      {total > 1 && (
        <div className="pagination-pages">
          <button
            className="page-btn"
            disabled={current === 1}
            onClick={() => go(1)}
            aria-label="First page"
          >
            <ChevronsLeft size={16} />
          </button>
          <button
            className="page-btn"
            disabled={current === 1}
            onClick={() => go(current - 1)}
            aria-label="Previous page"
          >
            <ChevronLeft size={16} />
          </button>
          {pageWindow(current, total).map((n, i) =>
            n === "…" ? (
              <span className="page-gap" key={`gap-${i}`}>
                …
              </span>
            ) : (
              <button
                key={n}
                className={`page-btn num ${n === current ? "active" : ""}`}
                onClick={() => go(n)}
                aria-label={`Page ${n}`}
                aria-current={n === current ? "page" : undefined}
              >
                {n}
              </button>
            ),
          )}
          <button
            className="page-btn"
            disabled={current === total}
            onClick={() => go(current + 1)}
            aria-label="Next page"
          >
            <ChevronRight size={16} />
          </button>
          <button
            className="page-btn"
            disabled={current === total}
            onClick={() => go(total)}
            aria-label="Last page"
          >
            <ChevronsRight size={16} />
          </button>
        </div>
      )}
    </nav>
  );
}
