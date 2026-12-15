import { Radio } from "lucide-react";

export function Brand() {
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
