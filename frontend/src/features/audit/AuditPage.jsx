import { useApp } from "../../context/AppContext";
import { useState } from "react";
import { useData, usePageSize } from "../../hooks/index";
import { PageHeading } from "../../components/PageHeading";
import { ErrorMessage } from "../../components/ErrorMessage";
import { items } from "../../api/client";
import { dateTime } from "../../lib/utils";
import { EmptyState } from "../../components/EmptyState";
import { Pagination } from "../../components/Pagination";

export function AuditPage() {
  const { revision } = useApp();
  const [page, setPage] = useState(1),
    [action, setAction] = useState(""),
    [actor, setActor] = useState(""),
    [size] = usePageSize();
  const result = useData(
    `audit/?${new URLSearchParams({ page, page_size: size, action, actor })}`,
    revision,
  );
  return (
    <>
      <PageHeading
        title="A clear trail of every action."
        text="Changes, sign-ins, and denied requests. Recorded with actor, time, and IP address."
      />
      <div className="panel table-panel">
        <div className="table-toolbar">
          <input
            aria-label="Filter audit action"
            placeholder="Filter action…"
            value={action}
            onChange={(e) => {
              setAction(e.target.value);
              setPage(1);
            }}
          />
          <input
            aria-label="Filter audit user"
            placeholder="Filter username…"
            value={actor}
            onChange={(e) => {
              setActor(e.target.value);
              setPage(1);
            }}
          />
        </div>
        <ErrorMessage error={result.error} />
        <div className="table-scroll">
          <table>
            <thead>
              <tr>
                <th>Timestamp</th>
                <th>Actor</th>
                <th>Action</th>
                <th>Target</th>
                <th>IP address</th>
                <th>Changes</th>
              </tr>
            </thead>
            <tbody>
              {items(result.data).map((a) => (
                <tr key={a.id}>
                  <td className="cell-title">{dateTime(a.timestamp)}</td>
                  <td data-label="Actor">{a.actor_name || "Anonymous"}</td>
                  <td data-label="Action">
                    <code>{a.action}</code>
                  </td>
                  <td data-label="Target">{a.target}</td>
                  <td data-label="IP address">{a.ip || "—"}</td>
                  <td data-label="Changes">
                    <details>
                      <summary>Inspect</summary>
                      <pre>
                        {JSON.stringify(
                          { before: a.before, after: a.after },
                          null,
                          2,
                        )}
                      </pre>
                    </details>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {!items(result.data).length && (
          <EmptyState>No matching audit entries.</EmptyState>
        )}
        <Pagination data={result.data} page={page} setPage={setPage} />
      </div>
    </>
  );
}
