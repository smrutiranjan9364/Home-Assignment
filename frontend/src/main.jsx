import React, {
  useState,
  useEffect,
  useCallback,
  createContext,
  useContext,
  useRef,
  useSyncExternalStore,
} from "react";
import { createRoot } from "react-dom/client";
import {
  BrowserRouter,
  Routes,
  Route,
  NavLink,
  Link,
  useNavigate,
  useParams,
  useLocation,
} from "react-router-dom";
import {
  Radio,
  LayoutDashboard,
  Package,
  Activity,
  Bell,
  FileDown,
  Users,
  ShieldCheck,
  ScrollText,
  LogOut,
  Search,
  Plus,
  ArrowUpRight,
  ArrowRight,
  ChevronLeft,
  ChevronRight,
  X,
  Check,
  MapPin,
  Upload,
  Download,
  Wifi,
  WifiOff,
  RefreshCw,
  Menu,
  LockKeyhole,
  Boxes,
  Wrench,
  Monitor,
  PanelLeftClose,
  PanelLeftOpen,
  ChevronsLeft,
  ChevronsRight,
  ArrowUp,
  ArrowDown,
  ChevronsUpDown,
  Pencil,
  KeyRound,
  Unlock,
  UserCheck,
} from "lucide-react";
import { api, items, timeAgo } from "./api";
import "@fontsource-variable/inter";
import "./styles.css";

const Context = createContext();
const useApp = () => useContext(Context);
const can = (me, permission) => me?.permissions.includes(permission);
const dateTime = (value) => (value ? new Date(value).toLocaleString() : "—");
function useData(path, revision = 0) {
  const [data, setData] = useState(null),
    [error, setError] = useState(""),
    [loading, setLoading] = useState(true);
  useEffect(() => {
    let live = true;
    setError("");
    setLoading(true);
    api(path)
      .then((v) => {
        if (live) setData(v);
      })
      .catch((e) => {
        if (live) setError(e.message);
      })
      .finally(() => {
        if (live) setLoading(false);
      });
    return () => {
      live = false;
    };
  }, [path, revision]);
  return { data, error, loading };
}
function ErrorBox({ error }) {
  return error ? (
    <div className="error" role="alert">
      {error}
    </div>
  ) : null;
}
function Empty({ children = "Nothing here yet." }) {
  return (
    <div className="empty">
      <Package size={26} />
      <p>{children}</p>
    </div>
  );
}
function Badge({ children, tone = "" }) {
  return <span className={`badge ${tone}`}>{children}</span>;
}
function PageHeading({ eyebrow = "WORKSPACE", title, text, children }) {
  return (
    <div className="page-heading">
      <div>
        <div className="eyebrow">{eyebrow}</div>
        <h1>{title}</h1>
        <p>{text}</p>
      </div>
      <div className="heading-actions">{children}</div>
    </div>
  );
}
const FIELD_NAMES = { file: "a CSV file" };
function fieldLabel(control) {
  const label = control.closest("label");
  const text = label?.querySelector(".label-text")?.textContent || "";
  return text.replace("*", "").trim() || control.name || "This field";
}
function fieldMessage(control) {
  const v = control.validity,
    name = fieldLabel(control);
  if (v.valueMissing)
    return control.tagName === "SELECT"
      ? `Select ${name.toLowerCase()}`
      : control.type === "file"
        ? "Choose a CSV file"
        : `${name} is required`;
  if (v.typeMismatch)
    return control.type === "email"
      ? "Enter a valid email address"
      : `${name} is not valid`;
  if (v.tooShort)
    return `${name} must be at least ${control.minLength} characters`;
  if (v.tooLong)
    return `${name} must be at most ${control.maxLength} characters`;
  if (v.patternMismatch) return `${name} has an invalid format`;
  return control.validationMessage;
}
function clearField(control) {
  control.removeAttribute("aria-invalid");
  control.closest("label")?.removeAttribute("data-error");
}
/* Form with inline field validation: no browser bubbles, red messages under each field. */
function Form({ onSubmit, children, ...props }) {
  const ref = useRef();
  const [hasRequired, setHasRequired] = useState(false);
  useEffect(() => {
    setHasRequired(!!ref.current?.querySelector(".req"));
  });
  function validate(e) {
    const form = ref.current;
    let first = null;
    for (const control of form.elements) {
      if (!control.willValidate) continue;
      if (
        control.required &&
        control.type !== "file" &&
        control.type !== "checkbox" &&
        control.tagName !== "SELECT" &&
        !control.value.trim()
      )
        control.setCustomValidity(" ");
      else control.setCustomValidity("");
      if (control.checkValidity()) {
        clearField(control);
        continue;
      }
      first ||= control;
      const message = control.validity.customError
        ? `${fieldLabel(control)} is required`
        : fieldMessage(control);
      control.setAttribute("aria-invalid", "true");
      const label = control.closest("label");
      if (label) label.setAttribute("data-error", message);
    }
    if (first) {
      e.preventDefault();
      first.focus();
      if (!first.closest("label")) first.reportValidity();
      return false;
    }
    return true;
  }
  return (
    <form
      {...props}
      ref={ref}
      noValidate
      onInput={(e) => {
        e.target.setCustomValidity?.("");
        clearField(e.target);
      }}
      onChange={(e) => clearField(e.target)}
      onSubmit={(e) => {
        if (validate(e)) onSubmit?.(e);
        else e.preventDefault();
      }}
    >
      {hasRequired && (
        <p className="required-note">
          <i className="req" aria-hidden="true">
            *
          </i>{" "}
          Required field
        </p>
      )}
      {children}
    </form>
  );
}
function Modal({ title, children, onClose }) {
  const ref = useRef();
  useEffect(() => {
    const dialog = ref.current;
    dialog.showModal();
    dialog.querySelector("input:not([type=hidden]), select, textarea")?.focus();
    return () => dialog.close();
  }, []);
  return (
    <dialog
      ref={ref}
      onCancel={onClose}
      onClick={(e) => {
        if (e.target === ref.current) onClose();
      }}
    >
      <div className="modal-head">
        <h2>{title}</h2>
        <button className="icon-button" onClick={onClose} aria-label="Close">
          <X size={20} />
        </button>
      </div>
      {children}
    </dialog>
  );
}
const PAGE_SIZES = [10, 25, 50, 100];
const sizeListeners = new Set();
const readSize = () => {
  const n = Number(localStorage.getItem("trackpoint-page-size"));
  return PAGE_SIZES.includes(n) ? n : 10;
};
/* Rows-per-page preference shared by every table and remembered between visits. */
function usePageSize() {
  const size = useSyncExternalStore((cb) => {
    sizeListeners.add(cb);
    return () => sizeListeners.delete(cb);
  }, readSize);
  const setSize = (n) => {
    localStorage.setItem("trackpoint-page-size", String(n));
    sizeListeners.forEach((cb) => cb());
  };
  return [size, setSize];
}
function pageWindow(page, total) {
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
function Pagination({ data, page, setPage }) {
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
function SortTh({ label, field, sort, setSort, setPage }) {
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
function Guard({ permission, children }) {
  const { me } = useApp();
  return can(me, permission) ? (
    children
  ) : (
    <Empty>
      Access denied. Your role does not have permission to view this page.
    </Empty>
  );
}

function Login({ onLogin }) {
  const [username, setUsername] = useState(""),
    [password, setPassword] = useState(""),
    [error, setError] = useState(""),
    [busy, setBusy] = useState(false);
  async function submit(e) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      const result = await api("login/", {
        method: "POST",
        body: { username, password },
      });
      await onLogin();
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <div className="login">
      <div className="login-story">
        <Brand />
        <div>
          <div className="eyebrow">EVERY ASSET. ONE CLEAR PICTURE.</div>
          <h1>
            Know where.
            <br />
            Know now.
          </h1>
          <p>
            Connect your factory floor to a clearer view of the things that keep
            it moving.
          </p>
          <div className="signal-art">
            <div />
            <div />
            <div />
            <Radio size={56} />
            <span className="signal-label">STORES → SHOP FLOOR → DISPATCH</span>
          </div>
        </div>
        <span className="login-foot">
          TrackPoint / {import.meta.env.DEV ? "Local development workspace" : "RFID asset tracking"}
        </span>
      </div>
      <div className="login-form">
        <Form onSubmit={submit}>
          <Badge tone="green">
            <span className="dot" /> DEVELOPMENT
          </Badge>
          <h2>Welcome back.</h2>
          <p>Sign in to your asset workspace.</p>
          <label>
            <span className="label-text">
              Username
              <i className="req" aria-hidden="true">
                *
              </i>
            </span>
            <input
              autoComplete="username"
              required
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              placeholder="Your username"
            />
          </label>
          <label>
            <span className="label-text">
              Password
              <i className="req" aria-hidden="true">
                *
              </i>
            </span>
            <input
              type="password"
              autoComplete="current-password"
              required
              value={password}
              onChange={(e) => setPassword(e.target.value)}
            />
          </label>
          <ErrorBox error={error} />
          <button className="button primary full" disabled={busy}>
            {busy ? "Signing in…" : "Sign in to workspace"}
            <ArrowRight size={18} />
          </button>
          <div className="login-help">
            <LockKeyhole size={17} />
            <span>
              Use a seeded demo account and the password set in your local .env
              file.
            </span>
          </div>
        </Form>
      </div>
    </div>
  );
}
function Brand() {
  return (
    <div className="brand">
      <span className="brand-icon">
        <Radio size={24} />
      </span>
      <span className="side-text">
        trackpoint<span className="brand-dot">.</span>
      </span>
    </div>
  );
}
const navigation = [
  ["/", "Overview", LayoutDashboard, "dashboard.view"],
  ["/assets", "Assets", Package, "asset.view"],
  ["/readers", "Readers & zones", Radio, "dashboard.view"],
  ["/alerts", "Alerts", Bell, "asset.view"],
  ["/reports", "Reports", FileDown, "report.download"],
  ["/users", "Team members", Users, "user.manage"],
  ["/roles", "Roles & permissions", ShieldCheck, "role.manage"],
  ["/audit", "Audit log", ScrollText, "audit.view"],
];
const ADMIN_FROM = 5;
function App() {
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
    [toast, setToast] = useState("");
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
              <small>{import.meta.env.DEV ? "Local development" : "Live tracking"}</small>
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
function PasswordReset() {
  const { reloadMe } = useApp();
  const [error, setError] = useState(""),
    [busy, setBusy] = useState(false);
  async function submit(e) {
    e.preventDefault();
    const body = Object.fromEntries(new FormData(e.currentTarget));
    setBusy(true);
    try {
      await api("me/", { method: "POST", body });
      await reloadMe();
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <div className="reset">
      <Brand />
      <Form className="panel" onSubmit={submit}>
        <h1>Choose a new password</h1>
        <p>Your administrator requires a password change before continuing.</p>
        <label>
          <span className="label-text">
            Current password
            <i className="req" aria-hidden="true">
              *
            </i>
          </span>
          <input
            name="current_password"
            type="password"
            autoComplete="current-password"
            required
          />
        </label>
        <label>
          <span className="label-text">
            New password
            <i className="req" aria-hidden="true">
              *
            </i>
          </span>
          <input
            name="password"
            type="password"
            autoComplete="new-password"
            minLength={8}
            required
          />
        </label>
        <ErrorBox error={error} />
        <button className="button primary" disabled={busy}>
          Update password
        </button>
      </Form>
    </div>
  );
}
function AssetIcon({ category }) {
  const Icon =
    category === "Tools" ? Wrench : category === "Laptops" ? Monitor : Package;
  return (
    <span className={`asset-icon ${category?.toLowerCase()}`}>
      <Icon size={17} />
    </span>
  );
}
const ZONE_COLORS = ["#4f7fe8", "#dfa960", "#7cb4ad", "#9b87d6", "#d9798b"];
const hourLabel = (iso) =>
  `${String(new Date(iso).getHours()).padStart(2, "0")}:00`;
function HourlyChart({ revision }) {
  const { data, error } = useData("zones/hourly/", revision);
  if (error) return <ErrorBox error={error} />;
  if (!data) return null;
  const hours = data.hours,
    totals = hours.map((_, i) =>
      data.series.reduce((n, s) => n + s.data[i], 0),
    ),
    sum = totals.reduce((a, b) => a + b, 0),
    peak = Math.max(...totals, 0),
    top = Math.max(4, Math.ceil(peak / 4) * 4),
    ticks = [0, 1, 2, 3, 4].map((i) => (top / 4) * i);
  const L = 34,
    W = 720,
    H = 200,
    step = (W - L) / hours.length,
    bw = Math.min(18, step * 0.62),
    y = (n) => 10 + H - (n / top) * H;
  return (
    <section className="panel hourly-chart">
      <div className="panel-heading">
        <div>
          <h2>Movements per hour</h2>
          <p>Arrivals into each zone over the last 24 hours</p>
        </div>
        <div className="chart-legend">
          {data.series.map((s, si) => (
            <span key={s.zone}>
              <i style={{ background: ZONE_COLORS[si % ZONE_COLORS.length] }} />
              {s.name}
            </span>
          ))}
        </div>
      </div>
      <div className="chart-scroll">
        <div className="chart-body">
          <svg
            viewBox={`0 0 ${W} ${H + 34}`}
            role="img"
            aria-label="Stacked bar chart of movements per hour per zone"
          >
            {ticks.map((t) => (
              <g key={t}>
                <line x1={L} x2={W} y1={y(t)} y2={y(t)} className="grid" />
                <text x={L - 8} y={y(t) + 4} textAnchor="end" className="axis">
                  {t}
                </text>
              </g>
            ))}
            {hours.map((h, i) => {
              let base = 0;
              const x = L + i * step + (step - bw) / 2;
              return (
                <g key={h}>
                  <rect
                    x={L + i * step}
                    y="0"
                    width={step}
                    height={H}
                    className="hit"
                  >
                    <title>
                      {`${hourLabel(h)} · ${totals[i]} movement${totals[i] === 1 ? "" : "s"}\n` +
                        data.series
                          .map((s) => `${s.name}: ${s.data[i]}`)
                          .join("\n")}
                    </title>
                  </rect>
                  {data.series.map((s, si) => {
                    const n = s.data[i],
                      rect = n ? (
                        <rect
                          key={s.zone}
                          x={x}
                          y={y(base + n)}
                          width={bw}
                          height={y(base) - y(base + n)}
                          rx="2"
                          fill={ZONE_COLORS[si % ZONE_COLORS.length]}
                          pointerEvents="none"
                        />
                      ) : null;
                    base += n;
                    return rect;
                  })}
                  {i % 3 === 0 && (
                    <text
                      x={x + bw / 2}
                      y={H + 28}
                      textAnchor="middle"
                      className="axis"
                    >
                      {hourLabel(h)}
                    </text>
                  )}
                </g>
              );
            })}
          </svg>
          {!sum && (
            <div className="chart-empty">
              No movements in the last 24 hours. Arrivals appear here as readers
              see assets change zones.
            </div>
          )}
        </div>
      </div>
    </section>
  );
}

function Overview() {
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
      <ErrorBox error={zones.error || readers.error || alerts.error} />
      <div className="stats">
        <Stat
          title="Assets on the floor"
          value={zones.loading && !zones.data ? "—" : total}
          icon={Package}
          note="Across your visible zones"
        />
        <Stat
          title="Active zones"
          value={board.length}
          icon={Boxes}
          note="Connected work areas"
        />
        <Stat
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
        <Stat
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
              {!zone.assets.length && <Empty>No assets in this zone.</Empty>}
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
          {!devices.length && <Empty>No readers available.</Empty>}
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
            <Empty>All clear. No unseen asset alerts.</Empty>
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
function Stat({ title, value, icon: Icon, note, green, amber }) {
  return (
    <div className={`stat ${amber ? "stat-warning" : ""}`}>
      <div>
        <span>{title}</span>
        <Icon size={19} />
      </div>
      <strong>{value}</strong>
      <small className={green ? "success-text" : amber ? "amber-text" : ""}>
        {green && <span className="dot" />}
        {note}
      </small>
    </div>
  );
}
function AssetForm({ asset, onClose }) {
  const { me, refresh, toast } = useApp();
  const [error, setError] = useState(""),
    [busy, setBusy] = useState(false);
  async function submit(e) {
    e.preventDefault();
    const body = Object.fromEntries(new FormData(e.currentTarget));
    if (!asset)
      body.current_zone = body.current_zone ? Number(body.current_zone) : null;
    setBusy(true);
    try {
      await api(asset ? `assets/${asset.id}/` : "assets/", {
        method: asset ? "PATCH" : "POST",
        body,
      });
      refresh();
      toast(asset ? "Asset updated" : "Asset added");
      onClose();
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <Modal title={asset ? "Edit asset" : "Add an asset"} onClose={onClose}>
      <Form onSubmit={submit}>
        <div className="form-grid">
          <label>
            <span className="label-text">
              Asset name
              <i className="req" aria-hidden="true">
                *
              </i>
            </span>
            <input
              name="name"
              required
              maxLength={120}
              defaultValue={asset?.name}
            />
          </label>
          <label>
            <span className="label-text">
              RFID tag ID
              <i className="req" aria-hidden="true">
                *
              </i>
            </span>
            <input
              name="tag_id"
              required
              maxLength={80}
              defaultValue={asset?.tag_id}
              placeholder="TAG-0051"
            />
          </label>
          <label>
            <span className="label-text">
              Category
              <i className="req" aria-hidden="true">
                *
              </i>
            </span>
            <input
              name="category"
              aria-label="Category"
              list="categories"
              required
              maxLength={80}
              defaultValue={asset?.category}
            />
            <datalist id="categories">
              <option>Tools</option>
              <option>Gauges</option>
              <option>Laptops</option>
            </datalist>
          </label>
          <label>
            Assigned to
            <input
              name="assigned_to"
              maxLength={120}
              defaultValue={asset?.assigned_to}
            />
          </label>
          {!asset && (
            <label>
              <span className="label-text">
                Initial zone
                {me.scope !== "all" && (
                  <i className="req" aria-hidden="true">
                    *
                  </i>
                )}
              </span>
              <select name="current_zone" required={me.scope !== "all"}>
                <option value="">Unassigned</option>
                {me.zones.map((z) => (
                  <option key={z.id} value={z.id}>
                    {z.name}
                  </option>
                ))}
              </select>
            </label>
          )}
        </div>
        <ErrorBox error={error} />
        <div className="form-actions">
          <button type="button" className="button" onClick={onClose}>
            Cancel
          </button>
          <button className="button primary" disabled={busy}>
            {busy ? "Saving…" : "Save asset"}
          </button>
        </div>
      </Form>
    </Modal>
  );
}
function ImportForm({ onClose }) {
  const { refresh, toast } = useApp();
  const [error, setError] = useState(""),
    [busy, setBusy] = useState(false);
  async function submit(e) {
    e.preventDefault();
    setBusy(true);
    try {
      const result = await api("assets/import/", {
        method: "POST",
        body: new FormData(e.currentTarget),
      });
      refresh();
      toast(`${result.created} assets imported`);
      onClose();
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <Modal title="Import assets" onClose={onClose}>
      <Form onSubmit={submit}>
        <p>
          Upload a UTF-8 CSV with name, tag_id, category, assigned_to, and
          current_zone (zone ID). Required columns: name, tag_id, category.
        </p>
        <p>
          Up to 1,000 rows / 2 MB. The entire import is validated before any
          rows are saved.
        </p>
        <label>
          <span className="label-text">
            CSV file
            <i className="req" aria-hidden="true">
              *
            </i>
          </span>
          <input type="file" name="file" accept=".csv,text/csv" required />
        </label>
        <ErrorBox error={error} />
        <div className="form-actions">
          <button className="button primary" disabled={busy}>
            <Upload size={16} />
            {busy ? "Importing…" : "Import CSV"}
          </button>
        </div>
      </Form>
    </Modal>
  );
}
function Assets() {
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
        <ErrorBox error={error} />
        <div className="table-scroll">
          <table>
            <thead>
              <tr>
                <SortTh label="Asset / tag ID" field="name" {...sortProps} />
                <SortTh label="Category" field="category" {...sortProps} />
                <SortTh label="Location" field="zone" {...sortProps} />
                <SortTh
                  label="Assigned to"
                  field="assigned_to"
                  {...sortProps}
                />
                <SortTh label="Last seen" field="last_seen" {...sortProps} />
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
          <Empty>
            {loading ? "Loading assets…" : "No assets match your filters."}
          </Empty>
        )}
        <Pagination data={data} page={page} setPage={setPage} />
      </div>
      {modal === "create" && <AssetForm onClose={() => setModal(null)} />}{" "}
      {modal === "import" && <ImportForm onClose={() => setModal(null)} />}
    </>
  );
}
function AssetDetail() {
  const { id } = useParams(),
    navigate = useNavigate();
  const { me, revision, refresh, toast } = useApp();
  const asset = useData(`assets/${id}/?active=all`, revision),
    [page, setPage] = useState(1),
    [size] = usePageSize(),
    history = useData(
      `assets/${id}/movements/?page=${page}&page_size=${size}&active=all`,
      revision,
    );
  const [edit, setEdit] = useState(false),
    [error, setError] = useState(""),
    [busy, setBusy] = useState(false);
  const a = asset.data;
  async function perform(action, body) {
    setBusy(true);
    setError("");
    try {
      await api(`assets/${id}/${action}/?active=all`, { method: "POST", body });
      toast("Asset updated");
      refresh();
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }
  if (!a)
    return (
      <>
        <ErrorBox error={asset.error} />
        <Empty>
          {asset.loading
            ? "Loading asset…"
            : "Asset unavailable or outside your scope."}
        </Empty>
      </>
    );
  return (
    <>
      <Link className="back-link" to="/assets">
        <ChevronLeft size={16} />
        Back to assets
      </Link>
      <PageHeading
        eyebrow={a.tag_id}
        title={a.name}
        text={`${a.category} · Assigned to ${a.assigned_to || "no one"}`}
      >
        <button
          className="button"
          onClick={async () => {
            try {
              const r = await fetch(`/api/assets/${id}/label/?active=all`);
              if (!r.ok) throw new Error("Could not create label");
              const url = URL.createObjectURL(await r.blob());
              window.open(url, "_blank");
            } catch (e) {
              setError(e.message);
            }
          }}
        >
          <Download size={16} />
          QR label
        </button>
        {can(me, "asset.edit") && (
          <button className="button" onClick={() => setEdit(true)}>
            Edit asset
          </button>
        )}
        {can(me, "asset.deactivate") && a.active && (
          <button
            className="button danger"
            disabled={busy}
            onClick={() => {
              if (
                confirm(
                  "Deactivate this asset? Its movement history will be kept.",
                )
              )
                perform("deactivate");
            }}
          >
            Deactivate
          </button>
        )}
      </PageHeading>
      <ErrorBox error={error || asset.error || history.error} />
      <div className="detail-grid">
        <section className="panel">
          <h2>Current location</h2>
          <div className="detail-location">
            <MapPin size={30} />
            <h3>{a.zone_name || "Checked out / unassigned"}</h3>
            <Badge tone={a.unseen ? "amber" : "green"}>
              {a.unseen ? "Unseen" : a.active ? "Tracked" : "Inactive"}
            </Badge>
          </div>
          <p>Last seen: {dateTime(a.last_seen)}</p>
          {can(me, "asset.move") && a.active && (
            <Form
              onSubmit={(e) => {
                e.preventDefault();
                const zone = new FormData(e.currentTarget).get("zone");
                perform("move", { zone: zone ? Number(zone) : null });
              }}
            >
              <label>
                Manual check-in / check-out
                <select name="zone" defaultValue="">
                  <option value="">Check out of factory</option>
                  {me.zones.map((z) => (
                    <option value={z.id} key={z.id}>
                      {z.name}
                    </option>
                  ))}
                </select>
              </label>
              <button className="button primary" disabled={busy}>
                <MapPin size={16} />
                Update location
              </button>
            </Form>
          )}
          {a.unseen && can(me, "alert.acknowledge") && (
            <button
              className="button"
              disabled={busy || !!a.alert_acknowledged_at}
              onClick={() => perform("acknowledge")}
            >
              {a.alert_acknowledged_at
                ? "Alert acknowledged"
                : "Acknowledge alert"}
            </button>
          )}
        </section>
        <section className="panel">
          <h2>Movement timeline</h2>
          <p>RFID detections and manual check-ins in your scope.</p>
          <div className="timeline">
            {items(history.data).map((m) => (
              <div className="timeline-item" key={m.id}>
                <span className="timeline-dot" />
                <div>
                  <strong>
                    {m.from_zone_name || "Unassigned"} <ArrowRight size={14} />{" "}
                    {m.to_zone_name || "Checked out"}
                  </strong>
                  <small>{dateTime(m.timestamp)}</small>
                  <span>
                    {m.source === "rfid"
                      ? "Detected by RFID reader"
                      : `Moved by ${m.actor_name || "user"}`}
                  </span>
                </div>
              </div>
            ))}
          </div>
          {!items(history.data).length && (
            <Empty>No visible movements recorded yet.</Empty>
          )}
          <Pagination data={history.data} page={page} setPage={setPage} />
        </section>
      </div>
      {edit && <AssetForm asset={a} onClose={() => setEdit(false)} />}
    </>
  );
}
function UnseenSetting() {
  const { me, revision, toast } = useApp();
  const result = useData("settings/", revision);
  const [minutes, setMinutes] = useState(""),
    [error, setError] = useState(""),
    [busy, setBusy] = useState(false);
  const current = result.data?.unseen_seconds;
  useEffect(() => {
    if (current) setMinutes(String(Math.round((current / 60) * 100) / 100));
  }, [current]);
  const canEdit = can(me, "infrastructure.manage");
  async function save(e) {
    e.preventDefault();
    setError("");
    setBusy(true);
    try {
      await api("settings/", {
        method: "PUT",
        body: { unseen_seconds: Math.round(Number(minutes) * 60) },
      });
      toast("Unseen threshold saved");
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }
  if (!current) return null;
  return (
    <section className="panel" aria-label="Unseen threshold">
      <h2>Unseen alert threshold</h2>
      <p>
        An asset becomes "unseen" after this many minutes without a scan
        (default {Math.round(result.data.default_unseen_seconds / 60)}).
      </p>
      <ErrorBox error={error} />
      <form onSubmit={save} className="inline-form" noValidate>
        <label>
          Minutes
          <input
            type="number"
            min="0.5"
            step="0.5"
            value={minutes}
            disabled={!canEdit}
            onChange={(e) => setMinutes(e.target.value)}
          />
        </label>
        {canEdit && (
          <button className="button primary" disabled={busy}>
            Save threshold
          </button>
        )}
      </form>
    </section>
  );
}

function Readers() {
  const { me, revision, refresh, toast, reloadMe } = useApp();
  const readers = useData("readers/", revision),
    zones = useData("zones/", revision);
  const [modal, setModal] = useState(null),
    [error, setError] = useState(""),
    [busy, setBusy] = useState(false);
  async function submit(e) {
    e.preventDefault();
    const body = Object.fromEntries(new FormData(e.currentTarget));
    if (body.zone) body.zone = Number(body.zone);
    setBusy(true);
    try {
      await api(`${modal.kind}/${modal.item ? modal.item.id + "/" : ""}`, {
        method: modal.item ? "PATCH" : "POST",
        body,
      });
      refresh();
      await reloadMe();
      setModal(null);
      toast("Infrastructure saved");
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }
  function open(kind, item) {
    setError("");
    setModal({ kind, item });
  }
  return (
    <>
      <PageHeading
        title="Connected to the floor."
        text="Reader health is based on heartbeats. Readers go offline after 90 seconds of silence."
      >
        {can(me, "infrastructure.manage") && (
          <>
            <button className="button" onClick={() => open("zones")}>
              Add zone
            </button>
            <button className="button primary" onClick={() => open("readers")}>
              <Plus size={17} />
              Add reader
            </button>
          </>
        )}
      </PageHeading>
      <ErrorBox error={readers.error || zones.error} />
      <UnseenSetting />
      <div className="zone-grid">
        {items(readers.data).map((r) => (
          <section className="panel reader-card" key={r.id}>
            <span className={`reader-icon ${r.online ? "" : "offline"}`}>
              {r.online ? <Wifi size={28} /> : <WifiOff size={28} />}
            </span>
            <Badge tone={r.online ? "green" : "gray"}>
              {r.online ? "Online" : "Offline"}
            </Badge>
            <h2>{r.reader_id}</h2>
            <p>
              <MapPin size={15} />
              {r.zone_name}
            </p>
            <div className="reader-last">
              LAST HEARTBEAT<strong>{dateTime(r.last_heartbeat)}</strong>
            </div>
            {can(me, "infrastructure.manage") && (
              <button
                className="button full"
                onClick={() => open("readers", r)}
              >
                Edit reader
              </button>
            )}
          </section>
        ))}
      </div>
      <div className="section-title">
        <h2>Factory zones</h2>
      </div>
      <div className="panel">
        {items(zones.data).map((z) => (
          <div className="reader-row" key={z.id}>
            <Boxes size={20} />
            <div>
              <strong>{z.name}</strong>
              <small>Zone ID: {z.id}</small>
            </div>
            {can(me, "infrastructure.manage") && (
              <button className="button" onClick={() => open("zones", z)}>
                Edit
              </button>
            )}
          </div>
        ))}
      </div>
      {modal && (
        <Modal
          title={`${modal.item ? "Edit" : "Add"} ${modal.kind === "zones" ? "zone" : "reader"}`}
          onClose={() => setModal(null)}
        >
          <Form onSubmit={submit}>
            {modal.kind === "zones" ? (
              <label>
                <span className="label-text">
                  Zone name
                  <i className="req" aria-hidden="true">
                    *
                  </i>
                </span>
                <input
                  name="name"
                  defaultValue={modal.item?.name}
                  required
                  maxLength={80}
                />
              </label>
            ) : (
              <>
                <label>
                  <span className="label-text">
                    Reader ID
                    <i className="req" aria-hidden="true">
                      *
                    </i>
                  </span>
                  <input
                    name="reader_id"
                    defaultValue={modal.item?.reader_id}
                    required
                    maxLength={80}
                  />
                </label>
                <label>
                  <span className="label-text">
                    Zone
                    <i className="req" aria-hidden="true">
                      *
                    </i>
                  </span>
                  <select name="zone" defaultValue={modal.item?.zone} required>
                    {items(zones.data).map((z) => (
                      <option key={z.id} value={z.id}>
                        {z.name}
                      </option>
                    ))}
                  </select>
                </label>
              </>
            )}
            <ErrorBox error={error} />
            <div className="form-actions">
              <button className="button primary" disabled={busy}>
                Save
              </button>
            </div>
          </Form>
        </Modal>
      )}
    </>
  );
}
function Alerts() {
  const { me, revision, refresh, toast } = useApp();
  const [page, setPage] = useState(1),
    [error, setError] = useState(""),
    [busy, setBusy] = useState(null),
    [size] = usePageSize();
  const result = useData(
    `assets/?unseen=true&page=${page}&page_size=${size}`,
    revision,
  );
  async function acknowledge(id) {
    setBusy(id);
    try {
      await api(`assets/${id}/acknowledge/`, { method: "POST" });
      refresh();
      toast("Alert acknowledged");
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(null);
    }
  }
  return (
    <>
      <PageHeading
        title="Nothing out of sight."
        text="Assets that haven’t been detected within the configured unseen threshold."
      />
      <ErrorBox error={result.error || error} />
      <div className="panel">
        {items(result.data).map((a) => (
          <div className="alert-row" key={a.id}>
            <span className="alert-icon">
              <Bell size={20} />
            </span>
            <div>
              <Link to={`/assets/${a.id}`}>
                <strong>{a.name}</strong>
              </Link>
              <small>
                {a.tag_id} · {a.zone_name || "Unassigned"} · Last seen{" "}
                {timeAgo(a.last_seen)}
              </small>
            </div>
            {a.alert_acknowledged_at ? (
              <Badge tone="gray">Acknowledged</Badge>
            ) : can(me, "alert.acknowledge") ? (
              <button
                className="button"
                disabled={busy === a.id}
                onClick={() => acknowledge(a.id)}
              >
                Acknowledge
              </button>
            ) : (
              <Badge tone="amber">Unseen</Badge>
            )}
          </div>
        ))}
        {!items(result.data).length && (
          <Empty>
            {result.loading
              ? "Loading alerts…"
              : "All clear. No unseen assets."}
          </Empty>
        )}
        <Pagination data={result.data} page={page} setPage={setPage} />
      </div>
    </>
  );
}
function Reports() {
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
      <ErrorBox error={error || result.error} />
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
          <Empty>
            No scheduled reports yet. You can download any day above.
          </Empty>
        )}
        <Pagination data={result.data} page={page} setPage={setPage} />
      </div>
    </>
  );
}
function Team() {
  const { me, revision, refresh, toast } = useApp();
  const [page, setPage] = useState(1),
    [size] = usePageSize(),
    [search, setSearch] = useState(""),
    [roleFilter, setRoleFilter] = useState(""),
    [status, setStatus] = useState(""),
    result = useData(
      `users/?${new URLSearchParams({ page, page_size: size, search, role: roleFilter, status })}`,
      revision,
    ),
    stats = useData("users/summary/", revision),
    roles = useData("roles/", revision),
    [modal, setModal] = useState(null),
    [error, setError] = useState(""),
    [busy, setBusy] = useState(false);
  async function submit(e) {
    e.preventDefault();
    const form = new FormData(e.currentTarget),
      body = Object.fromEntries(form);
    body.role = Number(body.role);
    body.zones = form.getAll("zones").map(Number);
    if (modal.id) body.is_active = form.has("is_active");
    setBusy(true);
    try {
      await api(`users/${modal.id ? modal.id + "/" : ""}`, {
        method: modal.id ? "PATCH" : "POST",
        body,
      });
      setModal(null);
      refresh();
      toast("Team member saved");
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }
  async function control(id, action) {
    setBusy(true);
    try {
      await api(`users/${id}/controls/`, { method: "POST", body: { action } });
      refresh();
      toast("Account control applied");
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <>
      <PageHeading
        title="The people behind the moves."
        text="Manage accounts, roles, and zone assignments."
      >
        <button
          className="button primary"
          onClick={() => {
            setError("");
            setModal({});
          }}
        >
          <Plus size={17} />
          Add member
        </button>
      </PageHeading>
      <ErrorBox error={result.error || roles.error || (!modal && error)} />
      <div className="stats">
        <Stat
          title="Team members"
          value={stats.data?.total ?? "—"}
          icon={Users}
          note="Accounts in this workspace"
        />
        <Stat
          title="Active"
          value={stats.data?.active ?? "—"}
          icon={UserCheck}
          note="Able to sign in"
          green
        />
        <Stat
          title="Locked"
          value={stats.data?.locked ?? "—"}
          icon={LockKeyhole}
          note="After 5 failed sign-ins"
          amber={!!stats.data?.locked}
        />
        <Stat
          title="Password reset"
          value={stats.data?.reset ?? "—"}
          icon={KeyRound}
          note="Waiting for a new password"
          amber={!!stats.data?.reset}
        />
      </div>
      <div className="panel table-panel">
        <div className="table-toolbar">
          <div className="search-field">
            <Search size={18} />
            <input
              aria-label="Search members"
              placeholder="Search name, username, or email…"
              value={search}
              onChange={(e) => {
                setSearch(e.target.value);
                setPage(1);
              }}
            />
          </div>
          <select
            aria-label="Filter role"
            value={roleFilter}
            onChange={(e) => {
              setRoleFilter(e.target.value);
              setPage(1);
            }}
          >
            <option value="">All roles</option>
            {items(roles.data).map((r) => (
              <option key={r.id} value={r.id}>
                {r.name}
              </option>
            ))}
          </select>
          <select
            aria-label="Filter status"
            value={status}
            onChange={(e) => {
              setStatus(e.target.value);
              setPage(1);
            }}
          >
            <option value="">All statuses</option>
            <option value="active">Active</option>
            <option value="inactive">Inactive</option>
            <option value="locked">Locked</option>
            <option value="reset">Password reset pending</option>
          </select>
        </div>
        <div className="table-scroll">
          <table>
            <thead>
              <tr>
                <th>Member</th>
                <th>Role</th>
                <th>Zones</th>
                <th>Status</th>
                <th className="th-actions">Actions</th>
              </tr>
            </thead>
            <tbody>
              {items(result.data).map((u) => {
                const zoneNames = u.zones.map(
                    (id) => me.zones.find((z) => z.id === id)?.name || `#${id}`,
                  ),
                  allZones =
                    zoneNames.length > 0 &&
                    zoneNames.length === me.zones.length;
                return (
                  <tr key={u.id}>
                    <td className="cell-title">
                      <div className="member-cell">
                        <span className={`member-avatar tone-${u.id % 6}`}>
                          {(u.first_name || u.username)
                            .slice(0, 2)
                            .toUpperCase()}
                        </span>
                        <span>
                          <strong>
                            {u.first_name || u.username}
                            {u.id === me.id && <em className="you-tag">You</em>}
                          </strong>
                          <small>{u.email || `@${u.username}`}</small>
                        </span>
                      </div>
                    </td>
                    <td data-label="Role">
                      <span className={`role-pill tone-${u.role % 6}`}>
                        {u.role_name}
                      </span>
                    </td>
                    <td data-label="Zones">
                      <div className="chip-row">
                        {allZones ? (
                          <span className="chip all">All zones</span>
                        ) : zoneNames.length ? (
                          zoneNames.map((n) => (
                            <span className="chip" key={n}>
                              {n}
                            </span>
                          ))
                        ) : (
                          <span className="muted">—</span>
                        )}
                      </div>
                    </td>
                    <td data-label="Status">
                      <div className="status-stack">
                        <span
                          className={`status-pill ${
                            u.locked ? "amber" : u.is_active ? "green" : "gray"
                          }`}
                        >
                          <span className="dot" />
                          {u.locked
                            ? "Locked"
                            : u.is_active
                              ? "Active"
                              : "Inactive"}
                        </span>
                        {u.must_reset_password && (
                          <small>Password reset required</small>
                        )}
                      </div>
                    </td>
                    <td className="cell-action">
                      {u.id !== me.id ? (
                        <div className="row-actions icon-actions">
                          <button
                            className="icon-action"
                            title="Edit member"
                            aria-label={`Edit ${u.username}`}
                            onClick={() => {
                              setError("");
                              setModal(u);
                            }}
                          >
                            <Pencil size={16} />
                            <span>Edit</span>
                          </button>
                          {u.locked && (
                            <button
                              className="icon-action"
                              title="Unlock account"
                              aria-label={`Unlock ${u.username}`}
                              disabled={busy}
                              onClick={() => control(u.id, "unlock")}
                            >
                              <Unlock size={16} />
                              <span>Unlock</span>
                            </button>
                          )}
                          <button
                            className="icon-action"
                            title="Force password reset"
                            aria-label={`Force password reset for ${u.username}`}
                            disabled={busy}
                            onClick={() => {
                              if (
                                confirm(
                                  `Require ${u.username} to change their password?`,
                                )
                              )
                                control(u.id, "force_reset");
                            }}
                          >
                            <KeyRound size={16} />
                            <span>Reset</span>
                          </button>
                        </div>
                      ) : (
                        <span className="muted">—</span>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
        {!items(result.data).length && (
          <Empty>
            {result.loading
              ? "Loading members…"
              : "No members match your filters."}
          </Empty>
        )}
        <Pagination data={result.data} page={page} setPage={setPage} />
      </div>
      {modal && (
        <Modal
          title={modal.id ? "Edit member" : "Add member"}
          onClose={() => setModal(null)}
        >
          <Form onSubmit={submit}>
            <div className="form-grid">
              {!modal.id && (
                <>
                  <label>
                    <span className="label-text">
                      Username
                      <i className="req" aria-hidden="true">
                        *
                      </i>
                    </span>
                    <input name="username" required maxLength={150} />
                  </label>
                  <label>
                    <span className="label-text">
                      Temporary password
                      <i className="req" aria-hidden="true">
                        *
                      </i>
                    </span>
                    <input
                      name="password"
                      type="password"
                      autoComplete="new-password"
                      minLength={8}
                      required
                    />
                  </label>
                </>
              )}
              <label>
                Name
                <input name="first_name" defaultValue={modal.first_name} />
              </label>
              <label>
                Email
                <input type="email" name="email" defaultValue={modal.email} />
              </label>
              <label>
                <span className="label-text">
                  Role
                  <i className="req" aria-hidden="true">
                    *
                  </i>
                </span>
                <select name="role" defaultValue={modal.role || ""} required>
                  <option value="" disabled>
                    Select role
                  </option>
                  {items(roles.data)
                    .filter(
                      (r) =>
                        can(me, "role.manage") ||
                        (!r.protected &&
                          !r.permissions.includes("role.manage")),
                    )
                    .map((r) => (
                      <option key={r.id} value={r.id}>
                        {r.name}
                      </option>
                    ))}
                </select>
              </label>
            </div>
            <fieldset>
              <legend>Assigned zones</legend>
              {me.zones.map((z) => (
                <label className="checkbox" key={z.id}>
                  <input
                    name="zones"
                    type="checkbox"
                    value={z.id}
                    defaultChecked={modal.zones?.includes(z.id)}
                  />
                  {z.name}
                </label>
              ))}
            </fieldset>
            {modal.id && (
              <label className="checkbox">
                <input
                  name="is_active"
                  type="checkbox"
                  defaultChecked={modal.is_active}
                />
                Account active
              </label>
            )}
            <ErrorBox error={error} />
            <div className="form-actions">
              <button className="button primary" disabled={busy}>
                Save member
              </button>
            </div>
          </Form>
        </Modal>
      )}
    </>
  );
}
function Roles() {
  const { revision, refresh, toast } = useApp();
  const [page, setPage] = useState(1),
    result = useData(`roles/?page=${page}`, revision),
    catalog = useData("roles/catalog/", revision),
    [modal, setModal] = useState(null),
    [error, setError] = useState(""),
    [busy, setBusy] = useState(false);
  async function submit(e) {
    e.preventDefault();
    const form = new FormData(e.currentTarget),
      body = {
        name: form.get("name"),
        scope: form.get("scope"),
        permissions: form.getAll("permissions"),
      };
    setBusy(true);
    try {
      await api(`roles/${modal.id ? modal.id + "/" : ""}`, {
        method: modal.id ? "PATCH" : "POST",
        body,
      });
      refresh();
      toast("Role permissions saved");
      setModal(null);
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <>
      <PageHeading
        title="Access, with intention."
        text="Permissions are stored as data. Create a role without changing application code."
      >
        <button
          className="button primary"
          onClick={() => {
            setError("");
            setModal({});
          }}
        >
          <Plus size={17} />
          Create role
        </button>
      </PageHeading>
      <ErrorBox error={result.error || catalog.error} />
      <div className="role-grid">
        {items(result.data).map((r) => (
          <section className="panel role-card" key={r.id}>
            <ShieldCheck size={25} />
            <h2>{r.name}</h2>
            <Badge>{r.scope === "all" ? "All zones" : "Assigned zones"}</Badge>
            <p>{r.permissions.length} permissions enabled</p>
            <div className="permission-tags">
              {r.permissions.map((p) => (
                <span key={p}>{p}</span>
              ))}
            </div>
            <button
              className="button full"
              disabled={r.protected}
              onClick={() => {
                setError("");
                setModal(r);
              }}
            >
              {r.protected ? "Protected recovery role" : "Edit permissions"}
            </button>
          </section>
        ))}
      </div>
      <Pagination data={result.data} page={page} setPage={setPage} />
      {modal && (
        <Modal
          title={modal.id ? "Edit role" : "Create a custom role"}
          onClose={() => setModal(null)}
        >
          <Form onSubmit={submit}>
            <div className="form-grid">
              <label>
                <span className="label-text">
                  Role name
                  <i className="req" aria-hidden="true">
                    *
                  </i>
                </span>
                <input
                  name="name"
                  required
                  maxLength={80}
                  defaultValue={modal.name}
                />
              </label>
              <label>
                Data scope
                <select name="scope" defaultValue={modal.scope || "zones"}>
                  <option value="zones">Assigned zones only</option>
                  <option value="all">All zones</option>
                </select>
              </label>
            </div>
            <fieldset className="permissions-list">
              <legend>Permissions</legend>
              {items(catalog.data).map((p) => (
                <label className="checkbox" key={p.code}>
                  <input
                    type="checkbox"
                    name="permissions"
                    value={p.code}
                    defaultChecked={modal.permissions?.includes(p.code)}
                  />
                  <span>
                    <strong>{p.description}</strong>
                    <small>{p.code}</small>
                  </span>
                </label>
              ))}
            </fieldset>
            <ErrorBox error={error} />
            <div className="form-actions">
              <button className="button primary" disabled={busy}>
                Save role
              </button>
            </div>
          </Form>
        </Modal>
      )}
    </>
  );
}
function Audit() {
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
        <ErrorBox error={result.error} />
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
          <Empty>No matching audit entries.</Empty>
        )}
        <Pagination data={result.data} page={page} setPage={setPage} />
      </div>
    </>
  );
}

createRoot(document.getElementById("root")).render(
  <BrowserRouter>
    <App />
  </BrowserRouter>,
);
