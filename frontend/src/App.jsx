import {
  Bell,
  Check,
  FileDown,
  LayoutDashboard,
  Map as MapIcon,
  LogOut,
  Menu,
  Package,
  PanelLeftClose,
  PanelLeftOpen,
  Radio,
  ScrollText,
  ShieldCheck,
  Users,
} from "lucide-react";
import { Link, NavLink, Route, Routes, useLocation } from "react-router-dom";
import React, { useCallback, useEffect, useRef, useState } from "react";
import { api } from "./api";
import { can } from "./utils";
import { Brand } from "./components/Brand";
import { Login } from "./pages/Login";
import { Context } from "./context";
import { PasswordReset } from "./pages/PasswordReset";
import { Badge } from "./components/Badge";
import { Guard } from "./components/Guard";
import { Overview } from "./pages/Overview";
import { Floor } from "./pages/Floor";
import { Assets } from "./pages/Assets";
import { AssetDetail } from "./pages/AssetDetail";
import { Readers } from "./pages/Readers";
import { Alerts } from "./pages/Alerts";
import { Reports } from "./pages/Reports";
import { Team } from "./pages/Team";
import { Roles } from "./pages/Roles";
import { Audit } from "./pages/Audit";
import { Empty } from "./components/Empty";

export const navigation = [
  ["/", "Overview", LayoutDashboard, "dashboard.view"],
  ["/floor", "Live floor", MapIcon, "dashboard.view"],
  ["/assets", "Assets", Package, "asset.view"],
  ["/readers", "Readers & zones", Radio, "dashboard.view"],
  ["/alerts", "Alerts", Bell, "asset.view"],
  ["/reports", "Reports", FileDown, "report.download"],
  ["/users", "Team members", Users, "user.manage"],
  ["/roles", "Roles & permissions", ShieldCheck, "role.manage"],
  ["/audit", "Audit log", ScrollText, "audit.view"],
];
export const ADMIN_FROM = 6;
export function App() {
  const route = useLocation();
  const section =
    navigation.find(([path]) =>
      path === "/" ? route.pathname === "/" : route.pathname.startsWith(path),
    )?.[1] || "Workspace";
  const [me, setMe] = useState(null),
    [loading, setLoading] = useState(true),
    [revision, setRevision] = useState(0),
    [live, setLive] = useState(false),
    [mobile, setMobile] = useState(false),
    [collapsed, setCollapsed] = useState(
      () => localStorage.getItem("trackpoint-sidebar") === "collapsed",
    ),
    [toast, setToast] = useState(""),
    [alertCount, setAlertCount] = useState(null);
  const lastAlerts = useRef(null);
  const reloadMe = useCallback(async () => {
    const user = await api("me/");
    setMe(user);
  }, []);
  const refresh = useCallback(() => setRevision((n) => n + 1), []);
  const toggleSidebar = () =>
    setCollapsed((c) => {
      localStorage.setItem("trackpoint-sidebar", c ? "expanded" : "collapsed");
      return !c;
    });
  useEffect(() => setMobile(false), [route.pathname]);
  useEffect(() => {
    reloadMe()
      .catch(() => setMe(null))
      .finally(() => setLoading(false));
    const handler = () => setMe(null);
    window.addEventListener("session-expired", handler);
    return () => window.removeEventListener("session-expired", handler);
  }, [reloadMe]);
  // Unseen-asset count for the bell in the top-right corner; announce when it grows.
  useEffect(() => {
    if (!me || me.must_reset_password || !can(me, "asset.view")) return;
    let live = true;
    api("assets/?unseen=true&page_size=1")
      .then((r) => {
        if (!live) return;
        const n = r.count ?? 0;
        if (lastAlerts.current !== null && n > lastAlerts.current)
          setToast(
            `${n - lastAlerts.current} new unseen asset alert${n - lastAlerts.current > 1 ? "s" : ""}`,
          );
        lastAlerts.current = n;
        setAlertCount(n);
      })
      .catch(() => {});
    return () => {
      live = false;
    };
  }, [me, revision]);
  useEffect(() => {
    if (!toast) return;
    const timer = setTimeout(() => setToast(""), 4500);
    return () => clearTimeout(timer);
  }, [toast]);
  useEffect(() => {
    if (!me || me.must_reset_password || !can(me, "dashboard.view")) return;
    let ws,
      stopped = false,
      reconnect,
      debounce;
    const connect = () => {
      ws = new WebSocket(
        `${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/ws/dashboard/`,
      );
      ws.onmessage = (e) => {
        const msg = JSON.parse(e.data);
        if (msg.type === "ready") setLive(true);
        if (msg.type === "refresh" && !debounce)
          debounce = setTimeout(() => {
            refresh();
            debounce = null;
          }, 700);
      };
      ws.onclose = () => {
        setLive(false);
        if (!stopped) reconnect = setTimeout(connect, 5000);
      };
    };
    connect();
    const timer = setInterval(() => {
      refresh();
      if (ws?.readyState === 1) ws.send(JSON.stringify({ type: "ping" }));
    }, 15000);
    return () => {
      stopped = true;
      clearInterval(timer);
      clearTimeout(reconnect);
      clearTimeout(debounce);
      ws?.close();
    };
  }, [me, refresh]);
  async function logout() {
    try {
      await api("logout/", { method: "POST" });
    } finally {
      setMe(null);
    }
  }
  if (loading)
    return (
      <div className="boot">
        <Brand />
        <p>Opening your workspace…</p>
      </div>
    );
  if (!me) return <Login onLogin={reloadMe} />;
  const value = { me, refresh, revision, toast: setToast, reloadMe };
  if (me.must_reset_password)
    return (
      <Context.Provider value={value}>
        <PasswordReset />
      </Context.Provider>
    );
  return (
    <Context.Provider value={value}>
      <div className={`app-shell ${collapsed ? "collapsed" : ""}`}>
        <aside className={`sidebar ${mobile ? "open" : ""}`}>
          <Brand />
          <div className="workspace">
            <span className="workspace-logo">F</span>
            <div className="side-text">
              <strong>Factory workspace</strong>
              <small>
                {import.meta.env.DEV ? "Local development" : "Live tracking"}
              </small>
            </div>
            {import.meta.env.DEV && (
              <span className="side-text badge-wrap">
                <Badge>DEV</Badge>
              </span>
            )}
          </div>
          <div className="nav-label">
            <span className="side-text">Workspace</span>
          </div>
          <nav>
            {(() => {
              const visible = navigation.filter((n) => can(me, n[3])),
                firstAdmin = visible.find(
                  (n) => navigation.indexOf(n) >= ADMIN_FROM,
                );
              return visible.map((n) => {
                const [path, label, Icon] = n;
                return (
                  <React.Fragment key={path}>
                    {n === firstAdmin && (
                      <div className="nav-label admin-label">
                        <span className="side-text">Administration</span>
                      </div>
                    )}
                    <NavLink
                      to={path}
                      end={path === "/"}
                      onClick={() => setMobile(false)}
                      title={collapsed ? label : undefined}
                    >
                      <span className="nav-icon">
                        <Icon size={18} />
                      </span>
                      <span className="side-text">{label}</span>
                    </NavLink>
                  </React.Fragment>
                );
              });
            })()}
          </nav>
          <div className="sidebar-bottom">
            <div className="scope-note">
              <ShieldCheck size={18} />
              <div className="side-text">
                <strong>
                  {me.scope === "all"
                    ? "All-zone access"
                    : "Zone-scoped access"}
                </strong>
                <small>
                  {me.scope === "all"
                    ? "Your whole factory, connected."
                    : me.zones.map((z) => z.name).join(", ")}
                </small>
              </div>
            </div>
            <button className="profile" onClick={logout} title="Sign out">
              <span className="avatar">
                {me.name.slice(0, 2).toUpperCase()}
              </span>
              <span className="side-text">
                <strong>{me.name}</strong>
                <small>{me.role}</small>
              </span>
              <LogOut size={17} className="side-text" />
            </button>
          </div>
        </aside>
        {mobile && (
          <button
            className="overlay"
            onClick={() => setMobile(false)}
            aria-label="Close navigation"
          />
        )}
        <div className="main-shell">
          <header className="topbar">
            <button
              className="icon-button mobile-menu"
              onClick={() => setMobile(true)}
              aria-label="Open navigation"
            >
              <Menu size={22} />
            </button>
            <button
              className="icon-button collapse-toggle"
              onClick={toggleSidebar}
              aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
              aria-expanded={!collapsed}
              title={collapsed ? "Expand sidebar" : "Collapse sidebar"}
            >
              {collapsed ? (
                <PanelLeftOpen size={20} />
              ) : (
                <PanelLeftClose size={20} />
              )}
            </button>
            <div className="breadcrumb">
              <span className="crumb-root">
                TrackPoint <span>/</span>{" "}
              </span>
              <strong>{section}</strong>
            </div>
            <div className="topbar-right">
              <span className={`connection ${live ? "connected" : ""}`}>
                <span className="dot" />
                {live ? "Live connected" : "Reconnecting · 15s refresh"}
              </span>
              <span className="topbar-divider" />
              <span className="today">
                {new Date().toLocaleDateString(undefined, {
                  month: "short",
                  day: "numeric",
                  year: "numeric",
                })}
              </span>
              {can(me, "asset.view") && (
                <Link
                  to="/alerts"
                  className={`alert-bell ${alertCount ? "has-alerts" : ""}`}
                  aria-label={
                    alertCount
                      ? `${alertCount} unseen asset alerts`
                      : "No unseen asset alerts"
                  }
                  title="Alerts"
                >
                  <Bell size={20} />
                  {alertCount > 0 && (
                    <span className="alert-badge">
                      {alertCount > 99 ? "99+" : alertCount}
                    </span>
                  )}
                </Link>
              )}
            </div>
          </header>
          <main>
            <Routes>
              <Route
                path="/"
                element={
                  <Guard permission="dashboard.view">
                    <Overview />
                  </Guard>
                }
              />
              <Route
                path="/floor"
                element={
                  <Guard permission="dashboard.view">
                    <Floor />
                  </Guard>
                }
              />
              <Route
                path="/assets"
                element={
                  <Guard permission="asset.view">
                    <Assets />
                  </Guard>
                }
              />
              <Route
                path="/assets/:id"
                element={
                  <Guard permission="asset.view">
                    <AssetDetail />
                  </Guard>
                }
              />
              <Route
                path="/readers"
                element={
                  <Guard permission="dashboard.view">
                    <Readers />
                  </Guard>
                }
              />
              <Route
                path="/alerts"
                element={
                  <Guard permission="asset.view">
                    <Alerts />
                  </Guard>
                }
              />
              <Route
                path="/reports"
                element={
                  <Guard permission="report.download">
                    <Reports />
                  </Guard>
                }
              />
              <Route
                path="/users"
                element={
                  <Guard permission="user.manage">
                    <Team />
                  </Guard>
                }
              />
              <Route
                path="/roles"
                element={
                  <Guard permission="role.manage">
                    <Roles />
                  </Guard>
                }
              />
              <Route
                path="/audit"
                element={
                  <Guard permission="audit.view">
                    <Audit />
                  </Guard>
                }
              />
              <Route
                path="*"
                element={
                  <Empty>
                    Page not found. <Link to="/">Return to overview</Link>.
                  </Empty>
                }
              />
            </Routes>
          </main>
          <footer className="footer">
            <span>
              <span className="dot" /> TRACKPOINT · DEVELOPMENT
            </span>
            <span>Built for a factory that keeps moving.</span>
          </footer>
        </div>
        {toast && (
          <div className="toast" role="status">
            <Check size={18} />
            {toast}
          </div>
        )}
      </div>
    </Context.Provider>
  );
}
