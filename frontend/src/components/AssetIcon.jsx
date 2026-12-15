import { Monitor, Package, Wrench } from "lucide-react";

export function AssetIcon({ category }) {
  const Icon =
    category === "Tools" ? Wrench : category === "Laptops" ? Monitor : Package;
  return (
    <span className={`asset-icon ${category?.toLowerCase()}`}>
      <Icon size={17} />
    </span>
  );
}
