"""
Database schema for the Property Rental & Tenant Management System.

Design rules
- Money is NUMERIC(12,2). Never float.
- Timestamps are timezone-aware UTC. The UI converts to IST for display.
- Financial rows (payments, charges, deposit transactions) are append-only:
  corrections are made by voiding/reversing, never by editing or deleting.
- Every owner-owned table carries owner_id so one helper can scope all queries.
"""
from datetime import datetime, timezone
from sqlalchemy import Index, CheckConstraint, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import JSONB
from .extensions import db


def utcnow():
    return datetime.now(timezone.utc)


class TimestampMixin:
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = db.Column(db.DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


# --------------------------------------------------------------------------
# Users
# --------------------------------------------------------------------------
class User(TimestampMixin, db.Model):
    __tablename__ = "users"
    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(255), nullable=False, unique=True)
    password_hash = db.Column(db.String(255), nullable=False)
    full_name = db.Column(db.String(120), nullable=False)
    phone = db.Column(db.String(20))
    role = db.Column(db.String(10), nullable=False)  # owner | tenant | admin
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    token_version = db.Column(db.Integer, nullable=False, default=0)  # bump to revoke tokens
    last_login_at = db.Column(db.DateTime(timezone=True))

    __table_args__ = (
        CheckConstraint("role IN ('owner','tenant','admin')", name="ck_users_role"),
    )


# --------------------------------------------------------------------------
# Properties and units
# --------------------------------------------------------------------------
class Property(TimestampMixin, db.Model):
    __tablename__ = "properties"
    id = db.Column(db.Integer, primary_key=True)
    owner_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    name = db.Column(db.String(120), nullable=False)
    address_line = db.Column(db.String(255), nullable=False)
    city = db.Column(db.String(80), nullable=False)
    state = db.Column(db.String(80), nullable=False)
    pincode = db.Column(db.String(10), nullable=False)
    property_type = db.Column(db.String(30), nullable=False)  # house | apartment_building | commercial | pg
    description = db.Column(db.Text)
    is_archived = db.Column(db.Boolean, nullable=False, default=False)

    units = db.relationship("Unit", back_populates="property", lazy="dynamic")


class Unit(TimestampMixin, db.Model):
    __tablename__ = "units"
    id = db.Column(db.Integer, primary_key=True)
    owner_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    property_id = db.Column(db.Integer, db.ForeignKey("properties.id"), nullable=False, index=True)
    label = db.Column(db.String(60), nullable=False)  # "Whole house", "Flat 2B"
    bedrooms = db.Column(db.Integer, nullable=False, default=1)
    bathrooms = db.Column(db.Integer, nullable=False, default=1)
    area_sqft = db.Column(db.Integer)
    monthly_rent = db.Column(db.Numeric(12, 2), nullable=False)
    security_deposit = db.Column(db.Numeric(12, 2), nullable=False, default=0)
    facilities = db.Column(JSONB, nullable=False, default=list)  # ["parking","water"]
    status = db.Column(db.String(20), nullable=False, default="available")  # available | occupied | maintenance
    is_archived = db.Column(db.Boolean, nullable=False, default=False)

    property = db.relationship("Property", back_populates="units")

    __table_args__ = (
        CheckConstraint("monthly_rent >= 0", name="ck_units_rent_nonneg"),
        CheckConstraint("security_deposit >= 0", name="ck_units_deposit_nonneg"),
        CheckConstraint("status IN ('available','occupied','maintenance')", name="ck_units_status"),
        UniqueConstraint("property_id", "label", name="uq_units_property_label"),
    )


# --------------------------------------------------------------------------
# Tenants, tenancies, agreements
# --------------------------------------------------------------------------
class Tenant(TimestampMixin, db.Model):
    """A tenant record owned by one owner. user_id is NULL until the tenant claims an invite."""
    __tablename__ = "tenants"
    id = db.Column(db.Integer, primary_key=True)
    owner_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), index=True)
    full_name = db.Column(db.String(120), nullable=False)
    phone = db.Column(db.String(20), nullable=False)
    email = db.Column(db.String(255))
    emergency_contact_name = db.Column(db.String(120))
    emergency_contact_phone = db.Column(db.String(20))
    invite_token_hash = db.Column(db.String(64), unique=True)
    invite_expires_at = db.Column(db.DateTime(timezone=True))
    is_archived = db.Column(db.Boolean, nullable=False, default=False)

    __table_args__ = (
        # a user account can be linked to at most one tenant record per owner
        UniqueConstraint("owner_id", "user_id", name="uq_tenants_owner_user"),
    )


class Tenancy(TimestampMixin, db.Model):
    __tablename__ = "tenancies"
    id = db.Column(db.Integer, primary_key=True)
    owner_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    unit_id = db.Column(db.Integer, db.ForeignKey("units.id"), nullable=False, index=True)
    tenant_id = db.Column(db.Integer, db.ForeignKey("tenants.id"), nullable=False, index=True)
    move_in_date = db.Column(db.Date, nullable=False)
    move_out_date = db.Column(db.Date)
    # Rent is charged from this date (defaults to move_in_date). Lets owners start tracking an existing tenant now
    # instead of back-billing months that were handled outside the system.
    billing_start_date = db.Column(db.Date)
    status = db.Column(db.String(10), nullable=False, default="active")  # active | ended

    __table_args__ = (
        CheckConstraint("status IN ('active','ended')", name="ck_tenancies_status"),
        CheckConstraint("move_out_date IS NULL OR move_out_date >= move_in_date", name="ck_tenancies_dates"),
        # Only one active tenancy per unit
        Index("uq_tenancies_one_active_per_unit", "unit_id", unique=True, postgresql_where=text("status = 'active'")),
    )


class RentalAgreement(TimestampMixin, db.Model):
    __tablename__ = "rental_agreements"
    id = db.Column(db.Integer, primary_key=True)
    owner_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    tenancy_id = db.Column(db.Integer, db.ForeignKey("tenancies.id"), nullable=False, index=True)
    start_date = db.Column(db.Date, nullable=False)
    end_date = db.Column(db.Date, nullable=False)
    monthly_rent = db.Column(db.Numeric(12, 2), nullable=False)
    security_deposit = db.Column(db.Numeric(12, 2), nullable=False, default=0)
    rent_due_day = db.Column(db.Integer, nullable=False, default=5)
    notice_period_days = db.Column(db.Integer, nullable=False, default=30)
    escalation_percent = db.Column(db.Numeric(5, 2), nullable=False, default=0)  # yearly rent hike
    late_fee_per_day = db.Column(db.Numeric(12, 2), nullable=False, default=0)
    grace_days = db.Column(db.Integer, nullable=False, default=0)
    status = db.Column(db.String(12), nullable=False, default="active")  # active | expired | renewed | terminated
    renewed_from_id = db.Column(db.Integer, db.ForeignKey("rental_agreements.id"))
    document_id = db.Column(db.Integer, db.ForeignKey("documents.id"))
    notes = db.Column(db.Text)

    __table_args__ = (
        CheckConstraint("end_date > start_date", name="ck_agreements_dates"),
        CheckConstraint("monthly_rent >= 0 AND security_deposit >= 0", name="ck_agreements_money"),
        CheckConstraint("rent_due_day BETWEEN 1 AND 28", name="ck_agreements_due_day"),
        CheckConstraint("status IN ('active','expired','renewed','terminated')", name="ck_agreements_status"),
        # A tenancy has at most one active agreement at a time
        Index("uq_agreements_one_active_per_tenancy", "tenancy_id", unique=True,
              postgresql_where=text("status = 'active'")),
    )


# --------------------------------------------------------------------------
# Rent: charges, payments, allocations
# --------------------------------------------------------------------------
class RentCharge(TimestampMixin, db.Model):
    __tablename__ = "rent_charges"
    id = db.Column(db.Integer, primary_key=True)
    owner_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    tenancy_id = db.Column(db.Integer, db.ForeignKey("tenancies.id"), nullable=False, index=True)
    period_month = db.Column(db.Date, nullable=False)  # always the 1st of the month
    charge_type = db.Column(db.String(12), nullable=False, default="rent")  # rent | late_fee | utility | other
    description = db.Column(db.String(255))
    amount = db.Column(db.Numeric(12, 2), nullable=False)
    due_date = db.Column(db.Date, nullable=False)
    is_void = db.Column(db.Boolean, nullable=False, default=False)
    void_reason = db.Column(db.String(255))

    allocations = db.relationship("PaymentAllocation", back_populates="charge", lazy="dynamic")

    __table_args__ = (
        CheckConstraint("amount > 0", name="ck_charges_amount_pos"),
        CheckConstraint("charge_type IN ('rent','late_fee','utility','other')", name="ck_charges_type"),
        CheckConstraint("EXTRACT(DAY FROM period_month) = 1", name="ck_charges_period_first"),
        # A monthly rent charge can never be generated twice for a tenancy
        Index(
            "uq_charges_one_rent_per_month", "tenancy_id", "period_month", unique=True,
            postgresql_where=text("charge_type = 'rent' AND is_void = false"),
        ),
        # ...and a month carries at most one late-fee charge
        Index(
            "uq_charges_one_late_fee_per_month", "tenancy_id", "period_month", unique=True,
            postgresql_where=text("charge_type = 'late_fee' AND is_void = false"),
        ),
    )


class RentPayment(TimestampMixin, db.Model):
    __tablename__ = "rent_payments"
    id = db.Column(db.Integer, primary_key=True)
    owner_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    tenancy_id = db.Column(db.Integer, db.ForeignKey("tenancies.id"), nullable=False, index=True)
    amount = db.Column(db.Numeric(12, 2), nullable=False)
    paid_on = db.Column(db.Date, nullable=False)
    method = db.Column(db.String(12), nullable=False)  # cash | upi | bank | cheque
    reference = db.Column(db.String(80))  # UPI txn id, cheque no, etc.
    receipt_number = db.Column(db.String(30), nullable=False, unique=True)
    recorded_by = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    is_void = db.Column(db.Boolean, nullable=False, default=False)
    void_reason = db.Column(db.String(255))
    voided_at = db.Column(db.DateTime(timezone=True))

    allocations = db.relationship("PaymentAllocation", back_populates="payment", lazy="dynamic")

    __table_args__ = (
        CheckConstraint("amount > 0", name="ck_payments_amount_pos"),
        CheckConstraint("method IN ('cash','upi','bank','cheque','deposit')", name="ck_payments_method"),
    )


class PaymentAllocation(db.Model):
    """Splits a payment across one or more charges (partial payments, arrears, advances)."""
    __tablename__ = "payment_allocations"
    id = db.Column(db.Integer, primary_key=True)
    payment_id = db.Column(db.Integer, db.ForeignKey("rent_payments.id"), nullable=False, index=True)
    charge_id = db.Column(db.Integer, db.ForeignKey("rent_charges.id"), nullable=False, index=True)
    amount = db.Column(db.Numeric(12, 2), nullable=False)

    payment = db.relationship("RentPayment", back_populates="allocations")
    charge = db.relationship("RentCharge", back_populates="allocations")

    __table_args__ = (
        CheckConstraint("amount > 0", name="ck_alloc_amount_pos"),
        UniqueConstraint("payment_id", "charge_id", name="uq_alloc_payment_charge"),
    )


# --------------------------------------------------------------------------
# Maintenance
# --------------------------------------------------------------------------
class Vendor(TimestampMixin, db.Model):
    __tablename__ = "vendors"
    id = db.Column(db.Integer, primary_key=True)
    owner_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    name = db.Column(db.String(120), nullable=False)
    phone = db.Column(db.String(20), nullable=False)
    trade = db.Column(db.String(40), nullable=False)  # plumber, electrician...
    is_archived = db.Column(db.Boolean, nullable=False, default=False)


class MaintenanceRequest(TimestampMixin, db.Model):
    __tablename__ = "maintenance_requests"
    id = db.Column(db.Integer, primary_key=True)
    owner_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    unit_id = db.Column(db.Integer, db.ForeignKey("units.id"), nullable=False, index=True)
    tenant_id = db.Column(db.Integer, db.ForeignKey("tenants.id"), index=True)
    raised_by = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    category = db.Column(db.String(30), nullable=False)
    title = db.Column(db.String(150), nullable=False)
    description = db.Column(db.Text, nullable=False)
    priority = db.Column(db.String(8), nullable=False, default="medium")  # low | medium | high
    status = db.Column(db.String(12), nullable=False, default="open")
    vendor_id = db.Column(db.Integer, db.ForeignKey("vendors.id"))
    cost = db.Column(db.Numeric(12, 2))
    resolved_at = db.Column(db.DateTime(timezone=True))
    closed_at = db.Column(db.DateTime(timezone=True))

    updates = db.relationship("MaintenanceUpdate", back_populates="request", lazy="dynamic")

    __table_args__ = (
        CheckConstraint("priority IN ('low','medium','high')", name="ck_maint_priority"),
        CheckConstraint(
            "status IN ('open','assigned','in_progress','resolved','closed','reopened')", name="ck_maint_status"
        ),
        CheckConstraint("cost IS NULL OR cost >= 0", name="ck_maint_cost"),
    )


class MaintenanceUpdate(db.Model):
    __tablename__ = "maintenance_updates"
    id = db.Column(db.Integer, primary_key=True)
    request_id = db.Column(db.Integer, db.ForeignKey("maintenance_requests.id"), nullable=False, index=True)
    author_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    status_from = db.Column(db.String(12))
    status_to = db.Column(db.String(12))
    note = db.Column(db.Text)
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)

    request = db.relationship("MaintenanceRequest", back_populates="updates")


# --------------------------------------------------------------------------
# Deposits, expenses, notifications, documents, audit
# --------------------------------------------------------------------------
class DepositTransaction(db.Model):
    """Append-only ledger. Proposed deductions are separate from approved ones and from the actual refund."""
    __tablename__ = "deposit_transactions"
    id = db.Column(db.Integer, primary_key=True)
    owner_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    tenancy_id = db.Column(db.Integer, db.ForeignKey("tenancies.id"), nullable=False, index=True)
    kind = db.Column(db.String(12), nullable=False)  # received | deduction | refund
    status = db.Column(db.String(10), nullable=False, default="final")  # proposed | approved | disputed | rejected | final
    amount = db.Column(db.Numeric(12, 2), nullable=False)
    reason = db.Column(db.String(255))
    created_by = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)

    __table_args__ = (
        CheckConstraint("amount > 0", name="ck_deposit_amount_pos"),
        CheckConstraint("kind IN ('received','deduction','refund')", name="ck_deposit_kind"),
        CheckConstraint(
            "status IN ('proposed','approved','disputed','rejected','final')", name="ck_deposit_status"
        ),
    )


class Expense(TimestampMixin, db.Model):
    __tablename__ = "expenses"
    id = db.Column(db.Integer, primary_key=True)
    owner_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    property_id = db.Column(db.Integer, db.ForeignKey("properties.id"), nullable=False, index=True)
    unit_id = db.Column(db.Integer, db.ForeignKey("units.id"))
    maintenance_request_id = db.Column(db.Integer, db.ForeignKey("maintenance_requests.id"))
    category = db.Column(db.String(30), nullable=False)
    amount = db.Column(db.Numeric(12, 2), nullable=False)
    spent_on = db.Column(db.Date, nullable=False)
    note = db.Column(db.String(255))

    __table_args__ = (CheckConstraint("amount > 0", name="ck_expenses_amount_pos"),)


class Notification(db.Model):
    __tablename__ = "notifications"
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    kind = db.Column(db.String(30), nullable=False)
    message = db.Column(db.String(255), nullable=False)
    link = db.Column(db.String(255))
    dedupe_key = db.Column(db.String(120))  # makes scheduled jobs idempotent
    is_read = db.Column(db.Boolean, nullable=False, default=False)
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)

    __table_args__ = (UniqueConstraint("user_id", "dedupe_key", name="uq_notifications_dedupe"),)


class Document(db.Model):
    """Reference to a privately stored file. Files are served only via short-lived signed URLs."""
    __tablename__ = "documents"
    id = db.Column(db.Integer, primary_key=True)
    owner_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    storage_key = db.Column(db.String(255), nullable=False, unique=True)
    original_name = db.Column(db.String(255), nullable=False)
    content_type = db.Column(db.String(80), nullable=False)
    size_bytes = db.Column(db.Integer, nullable=False)
    kind = db.Column(db.String(20), nullable=False)  # agreement | tenant_id | photo | receipt | other
    uploaded_by = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)


class AuditLog(db.Model):
    __tablename__ = "audit_logs"
    id = db.Column(db.Integer, primary_key=True)
    actor_id = db.Column(db.Integer, db.ForeignKey("users.id"), index=True)
    action = db.Column(db.String(60), nullable=False)  # e.g. payment.void
    entity = db.Column(db.String(40), nullable=False)
    entity_id = db.Column(db.Integer)
    detail = db.Column(JSONB)
    ip = db.Column(db.String(45))
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False, index=True)
