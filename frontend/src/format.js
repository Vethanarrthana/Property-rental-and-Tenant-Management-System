export const inr = (v) =>
  new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR", maximumFractionDigits: 2 })
    .format(Number(v))
    .replace(/\.00$/, "");

export const FACILITY_LABELS = {
  parking: "Parking", water_supply: "Water supply", power_backup: "Power backup", lift: "Lift",
  security: "Security", gym: "Gym", wifi: "Wi-Fi", furnished: "Furnished",
};
export const TYPE_LABELS = {
  house: "House", apartment_building: "Apartment building", commercial: "Commercial", pg: "PG / hostel",
};
export const STATUS_LABELS = { available: "Available", occupied: "Occupied", maintenance: "Under maintenance" };

// ---- dates (the API sends plain YYYY-MM-DD; parse as local dates to avoid timezone drift) ----
const parse = (iso) => { const [y, m, d] = iso.split("-").map(Number); return new Date(y, m - 1, d); };
const toIso = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
export const todayIso = () => toIso(new Date());
export const fmtDate = (iso) => iso ? parse(iso).toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" }) : "";
export const addDaysIso = (iso, n) => { const d = parse(iso); d.setDate(d.getDate() + n); return toIso(d); };
/** One year after a start date, minus a day (1 Nov 2026 -> 31 Oct 2027). */
export const oneYearTerm = (iso) => { const d = parse(iso); d.setFullYear(d.getFullYear() + 1); d.setDate(d.getDate() - 1); return toIso(d); };
export const escalate = (rent, pct) => (Number(rent) * (1 + Number(pct || 0) / 100)).toFixed(2).replace(/\.00$/, "");

export const AGREEMENT_LABELS = { active: "Active", expired: "Expired", renewed: "Renewed", terminated: "Ended early" };
export const homeFor = (user) => (user?.role === "tenant" ? "/my-home" : "/dashboard");

export const monthIso = (d = new Date()) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}`;
export const fmtMonth = (iso) => parse(iso).toLocaleDateString("en-IN", { month: "short", year: "numeric" });
export const CHARGE_LABELS = { rent: "Rent", late_fee: "Late fee", utility: "Utility", other: "Other" };
export const METHOD_LABELS = { cash: "Cash", upi: "UPI", bank: "Bank transfer", cheque: "Cheque", deposit: "From deposit" };

export const REQUEST_STATUS = {
  open: "Open", assigned: "Assigned", in_progress: "In progress", resolved: "Resolved", closed: "Closed", reopened: "Reopened",
};
export const PRIORITY_LABELS = { low: "Low", medium: "Medium", high: "High" };
export const CATEGORY_LABELS = {
  plumbing: "Plumbing", electrical: "Electrical", water: "Water supply", appliance: "Appliance",
  structural: "Structural", pest: "Pest control", cleaning: "Cleaning", other: "Other",
};
export const DEPOSIT_KIND = { received: "Received", deduction: "Deduction", refund: "Refund" };
export const DEPOSIT_STATUS = {
  proposed: "Proposed", disputed: "Disputed", approved: "Applied", rejected: "Rejected", final: "Final",
};

export const EXPENSE_LABELS = {
  property_tax: "Property tax", utilities: "Utilities", insurance: "Insurance", legal: "Legal", cleaning: "Cleaning",
  other: "Other", maintenance: "Repairs",
};
export const ACTION_LABELS = {
  "user.register": "Registered", "user.update_profile": "Updated profile", "user.change_password": "Changed password",
  "property.create": "Added property", "property.update": "Edited property", "property.archive": "Archived property",
  "unit.create": "Added unit", "unit.update": "Edited unit", "unit.archive": "Archived unit",
  "tenant.create": "Added tenant", "tenant.invite": "Sent invite", "tenancy.move_in": "Moved tenant in",
  "tenancy.move_out": "Moved tenant out", "tenancy.rent_start": "Changed rent start", "agreement.renew": "Renewed agreement",
  "agreement.update": "Edited agreement", "charge.create": "Added charge", "charge.void": "Voided charge",
  "charge.late_fee": "Added late fee", "payment.create": "Recorded payment", "payment.void": "Voided payment",
  "vendor.create": "Added vendor", "maintenance.create": "Logged repair", "maintenance.assign": "Assigned vendor",
  "maintenance.status": "Updated repair", "maintenance.close": "Closed repair", "maintenance.update": "Updated repair",
  "deposit.received": "Deposit received", "deposit.propose": "Proposed deduction", "deposit.resolve": "Resolved deduction",
  "deposit.refund": "Refunded deposit", "expense.create": "Added expense", "expense.update": "Edited expense",
};
