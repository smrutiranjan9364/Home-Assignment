import { useApp } from "../context/AppContext";
import { can } from "../lib/utils";
import { EmptyState } from "./EmptyState";

export function RouteGuard({ permission, children }) {
  const { me } = useApp();
  return can(me, permission) ? (
    children
  ) : (
    <EmptyState>
      Access denied. Your role does not have permission to view this page.
    </EmptyState>
  );
}
