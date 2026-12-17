export function StatCard({ title, value, icon: Icon, note, green, amber }) {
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
