export const can = (me, permission) => me?.permissions.includes(permission);
export const dateTime = (value) =>
  value ? new Date(value).toLocaleString() : "—";
