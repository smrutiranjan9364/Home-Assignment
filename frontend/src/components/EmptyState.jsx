import { Package } from "lucide-react";

export function EmptyState({ children = "Nothing here yet." }) {
  return (
    <div className="empty">
      <Package size={26} />
      <p>{children}</p>
    </div>
  );
}
