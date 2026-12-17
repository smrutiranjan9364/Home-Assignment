import {
  Bell,
  FileDown,
  LayoutDashboard,
  Map as MapIcon,
  Package,
  Radio,
  ScrollText,
  ShieldCheck,
  Users,
} from "lucide-react";

/* [path, label, icon, required permission, hideFromSidebar]. Alerts live in the top-right bell, not the side menu. Entries from ADMIN_FROM on are shown under "Administration". */
export const navigation = [
  ["/", "Overview", LayoutDashboard, "dashboard.view"],
  ["/floor", "Live floor", MapIcon, "dashboard.view"],
  ["/assets", "Assets", Package, "asset.view"],
  ["/readers", "Readers & zones", Radio, "dashboard.view"],
  ["/alerts", "Alerts", Bell, "asset.view", true],
  ["/reports", "Reports", FileDown, "report.download"],
  ["/users", "Team members", Users, "user.manage"],
  ["/roles", "Roles & permissions", ShieldCheck, "role.manage"],
  ["/audit", "Audit log", ScrollText, "audit.view"],
];
export const ADMIN_FROM = 6;
