import { useApp } from "../../context/AppContext";
import { useState } from "react";
import { useData, usePageSize } from "../../hooks/index";
import { PageHeading } from "../../components/PageHeading";
import { ErrorMessage } from "../../components/ErrorMessage";
import { Download, FileDown } from "lucide-react";
import { Form } from "../../components/Form";
import { items } from "../../api/client";
import { dateTime } from "../../lib/utils";
import { EmptyState } from "../../components/EmptyState";
import { Pagination } from "../../components/Pagination";

export function ReportsPage() {
  const { revision } = useApp();
  const [day, setDay] = useState(new Date().toISOString().slice(0, 10)),
    [error, setError] = useState(""),
    [busy, setBusy] = useState(false),
    [page, setPage] = useState(1);
  const [size] = usePageSize();
  const result = useData(`reports/?page=${page}&page_size=${size}`, revision);
  async function download(date) {
    setBusy(true);
    setError("");
    try {
      const response = await fetch(`/api/reports/download/?day=${date}`);
      if (!response.ok)
        throw new Error(
          "Report download failed. Check your permissions and date.",
        );
      const url = URL.createObjectURL(await response.blob());
      const a = document.createElement("a");
      a.href = url;
      a.download = `trackpoint-${date}.csv`;
      a.click();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <>
      <PageHeading
        title="The story of every move."
        text="Daily CSV reports, filtered to the zones you’re allowed to see. Dates use UTC."
      />
      <ErrorMessage error={error || result.error} />
      <div className="panel report-banner">
        <span className="report-icon">
          <FileDown size={36} />
        </span>
        <div>
          <h2>Movement report</h2>
          <p>Export timestamps, locations, and who performed each move.</p>
        </div>
        <Form
          onSubmit={(e) => {
            e.preventDefault();
            download(day);
          }}
        >
          <input
            type="date"
            aria-label="Report date"
            value={day}
            onChange={(e) => setDay(e.target.value)}
            required
          />
          <button className="button primary" disabled={busy}>
            <Download size={16} />
            Download CSV
          </button>
        </Form>
      </div>
      <div className="section-title">
        <h2>Scheduled reports</h2>
        <span>Generated daily at 00:05 UTC</span>
      </div>
      <div className="panel">
        {items(result.data).map((r) => (
          <div className="reader-row" key={r.id}>
            <FileDown size={23} />
            <div>
              <strong>Movement report · {r.day}</strong>
              <small>Generated {dateTime(r.created_at)}</small>
            </div>
            <button
              className="button"
              disabled={busy}
              onClick={() => download(r.day)}
            >
              <Download size={16} />
              Download
            </button>
          </div>
        ))}
        {!items(result.data).length && (
          <EmptyState>
            No scheduled reports yet. You can download any day above.
          </EmptyState>
        )}
        <Pagination data={result.data} page={page} setPage={setPage} />
      </div>
    </>
  );
}
