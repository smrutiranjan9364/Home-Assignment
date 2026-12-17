import { useApp } from "../../context/AppContext";
import { useData } from "../../hooks";
import { items, timeAgo } from "../../api/client";
import { PageHeading } from "../../components/PageHeading";
import {
  Activity,
  ArrowRight,
  ArrowUpRight,
  Bell,
  Boxes,
  Package,
  Plus,
  Radio,
  RefreshCw,
  Wifi,
  WifiOff,
} from "lucide-react";
import { can } from "../../lib/utils";
import { Link } from "react-router-dom";
import { ErrorMessage } from "../../components/ErrorMessage";
import { StatCard } from "../../components/StatCard";
import { Badge } from "../../components/Badge";
import { AssetIcon } from "../../components/AssetIcon";
import { EmptyState } from "../../components/EmptyState";
import { HourlyChart } from "./HourlyChart";

export function DashboardPage() {
  const { me, revision, refresh } = useApp();
  const zones = useData("zones/summary/", revision),
    readers = useData("readers/", revision),
    alerts = useData("assets/?unseen=true", revision);
  const board = zones.data || [],
    devices = items(readers.data),
    total = board.reduce((n, z) => n + z.count, 0),
    online = devices.filter((r) => r.online).length;
  return (
    <>
      <PageHeading
        eyebrow="FACTORY WORKSPACE"
        title="Operations overview"
        text="Track your assets, monitor your readers, and keep your floor moving."
      >
        <button className="button" onClick={refresh}>
          <RefreshCw size={16} />
          Refresh
        </button>
        {can(me, "asset.create") && (
          <Link className="button primary" to="/assets?new=1">
            <Plus size={17} />
            Add asset
          </Link>
        )}
      </PageHeading>
      <ErrorMessage error={zones.error || readers.error || alerts.error} />
      <div className="stats">
        <StatCard
          title="Assets on the floor"
          value={zones.loading && !zones.data ? "—" : total}
          icon={Package}
          note="Across your visible zones"
        />
        <StatCard
          title="Active zones"
          value={board.length}
          icon={Boxes}
          note="Connected work areas"
        />
        <StatCard
          title="Readers online"
          value={`${online}/${devices.length}`}
          icon={Radio}
          note={
            online === devices.length && devices.length
              ? "All readers operational"
              : "Waiting for reader heartbeats"
          }
          green={online === devices.length && devices.length > 0}
        />
        <StatCard
          title="Needs attention"
          value={alerts.data?.count ?? "—"}
          icon={Bell}
          note="Assets not seen recently"
          amber
        />
      </div>
      <div className="section-title">
        <div>
          <h2>
            Live zone board{" "}
            <Badge tone="green">
              <span className="dot" />
              LIVE
            </Badge>
          </h2>
          <p>Assets in their last known location</p>
        </div>
        <Link to="/assets">
          View all assets <ArrowUpRight size={16} />
        </Link>
      </div>
      <div className="zone-grid">
        {board.map((zone, index) => (
          <section className={`zone-card zone-${index % 3}`} key={zone.id}>
            <div className="zone-card-top">
              <span className="zone-symbol">
                <Boxes size={23} />
              </span>
              <Badge>ZONE {String(index + 1).padStart(2, "0")}</Badge>
            </div>
            <div className="zone-title">
              <div>
                <h3>{zone.name}</h3>
                <span>
                  {devices.some((r) => r.zone === zone.id && r.online)
                    ? "Reader connected"
                    : "Reader offline"}
                </span>
              </div>
              <strong>
                {zone.count}
                <small>assets</small>
              </strong>
            </div>
            <div className="zone-assets">
              {zone.assets.slice(0, 4).map((a) => (
                <Link to={`/assets/${a.id}`} key={a.id}>
                  <AssetIcon category={a.category} />
                  <span>
                    {a.name}
                    <small>{a.tag_id}</small>
                  </span>
                  {a.unseen ? (
                    <span className="status-dot amber" />
                  ) : (
                    <span className="status-dot" />
                  )}
                </Link>
              ))}
              {!zone.assets.length && (
                <EmptyState>No assets in this zone.</EmptyState>
              )}
            </div>
            <Link className="zone-footer" to={`/assets?zone=${zone.id}`}>
              {zone.count > 4
                ? `View all ${zone.count} assets`
                : "Explore zone"}
              <ArrowRight size={16} />
            </Link>
          </section>
        ))}
      </div>
      <HourlyChart revision={revision} />
      <div className="lower-grid">
        <section className="panel">
          <div className="panel-heading">
            <div>
              <h2>Reader health</h2>
              <p>A pulse on your connected devices</p>
            </div>
            <Radio size={20} />
          </div>
          {devices.map((r) => (
            <div className="reader-row" key={r.id}>
              <span className={`reader-icon ${r.online ? "" : "offline"}`}>
                {r.online ? <Wifi size={20} /> : <WifiOff size={20} />}
              </span>
              <div>
                <strong>{r.reader_id}</strong>
                <small>
                  {r.zone_name} · {timeAgo(r.last_heartbeat)}
                </small>
              </div>
              <Badge tone={r.online ? "green" : "gray"}>
                {r.online ? "Online" : "Offline"}
              </Badge>
            </div>
          ))}
          {!devices.length && <EmptyState>No readers available.</EmptyState>}
        </section>
        <section className="panel attention-panel">
          <div className="panel-heading">
            <div>
              <h2>
                Attention needed{" "}
                <span className="count">{alerts.data?.count || 0}</span>
              </h2>
              <p>A little visibility goes a long way</p>
            </div>
            <Bell size={20} />
          </div>
          {items(alerts.data)
            .slice(0, 3)
            .map((a) => (
              <Link className="alert-row" to={`/assets/${a.id}`} key={a.id}>
                <span className="alert-icon">
                  <Activity size={18} />
                </span>
                <div>
                  <strong>{a.name}</strong>
                  <small>
                    Last seen {timeAgo(a.last_seen)} ·{" "}
                    {a.zone_name || "Unassigned"}
                  </small>
                </div>
                <ArrowUpRight size={16} />
              </Link>
            ))}
          {!items(alerts.data).length && (
            <EmptyState>All clear. No unseen asset alerts.</EmptyState>
          )}
          <Link className="text-link panel-link" to="/alerts">
            View alerts
            <ArrowRight size={16} />
          </Link>
        </section>
      </div>
    </>
  );
}
