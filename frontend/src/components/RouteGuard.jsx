import { useApp } from "../context";
import { can } from "../utils";
import { Empty } from "./Empty";

export function Guard({ permission, children }) {
  const { me } = useApp();
  return can(me, permission) ? (
    children
  ) : (
    <Empty>
      Access denied. Your role does not have permission to view this page.
    </Empty>
  );
}
