"""Input validation (marshmallow). Output shaping lives in serializers.py."""
import re
from decimal import Decimal

from marshmallow import Schema, ValidationError, fields, pre_load, validate, validates, validates_schema

from .security import validate_password_strength

PHONE_RE = re.compile(r"^\+?[\d][\d\s\-]{6,18}$")
PROPERTY_TYPES = ("house", "apartment_building", "commercial", "pg")
FACILITIES = ("parking", "water_supply", "power_backup", "lift", "security", "gym", "wifi", "furnished")
MONEY_MAX = Decimal("99999999.99")


def money(**kw):
    return fields.Decimal(places=2, validate=validate.Range(min=Decimal("0"), max=MONEY_MAX), **kw)


def phone_validator(value):
    if not PHONE_RE.match(value):
        raise ValidationError("Enter a valid phone number.")


class BaseSchema(Schema):
    @pre_load
    def _strip(self, data, **kwargs):
        if not isinstance(data, dict):
            return data
        return {k: (v.strip() if isinstance(v, str) else v) for k, v in data.items()}


# ---- auth ----------------------------------------------------------------
class RegisterSchema(BaseSchema):
    email = fields.Email(required=True, validate=validate.Length(max=255))
    password = fields.String(required=True)
    full_name = fields.String(required=True, validate=validate.Length(min=2, max=120))
    phone = fields.String(required=True, validate=phone_validator)

    @pre_load
    def _lower_email(self, data, **kwargs):
        if isinstance(data, dict) and isinstance(data.get("email"), str):
            data["email"] = data["email"].lower()
        return data

    @validates("password")
    def _pw(self, value, **kwargs):
        msg = validate_password_strength(value)
        if msg:
            raise ValidationError(msg)


class LoginSchema(BaseSchema):
    email = fields.String(required=True)
    password = fields.String(required=True)


class ProfileSchema(BaseSchema):
    full_name = fields.String(validate=validate.Length(min=2, max=120))
    phone = fields.String(validate=phone_validator)


class ChangePasswordSchema(BaseSchema):
    current_password = fields.String(required=True)
    new_password = fields.String(required=True)

    @validates("new_password")
    def _pw(self, value, **kwargs):
        msg = validate_password_strength(value)
        if msg:
            raise ValidationError(msg)


class ForgotPasswordSchema(BaseSchema):
    email = fields.String(required=True)


class ResetPasswordSchema(BaseSchema):
    token = fields.String(required=True)
    password = fields.String(required=True)

    @validates("password")
    def _pw(self, value, **kwargs):
        msg = validate_password_strength(value)
        if msg:
            raise ValidationError(msg)


# ---- units ---------------------------------------------------------------
class UnitSchema(BaseSchema):
    label = fields.String(required=True, validate=validate.Length(min=1, max=60))
    bedrooms = fields.Integer(load_default=1, validate=validate.Range(min=0, max=20))
    bathrooms = fields.Integer(load_default=1, validate=validate.Range(min=0, max=20))
    area_sqft = fields.Integer(allow_none=True, validate=validate.Range(min=1, max=1000000))
    monthly_rent = money(required=True)
    security_deposit = money(load_default=Decimal("0"))
    facilities = fields.List(fields.String(validate=validate.OneOf(FACILITIES)), load_default=list)
    status = fields.String(validate=validate.OneOf(("available", "maintenance", "occupied")))


class UnitUpdateSchema(BaseSchema):
    """Partial update: every field optional, no defaults applied."""
    label = fields.String(validate=validate.Length(min=1, max=60))
    bedrooms = fields.Integer(validate=validate.Range(min=0, max=20))
    bathrooms = fields.Integer(validate=validate.Range(min=0, max=20))
    area_sqft = fields.Integer(allow_none=True, validate=validate.Range(min=1, max=1000000))
    monthly_rent = money()
    security_deposit = money()
    facilities = fields.List(fields.String(validate=validate.OneOf(FACILITIES)))
    status = fields.String(validate=validate.OneOf(("available", "maintenance", "occupied")))


# ---- properties ----------------------------------------------------------
class PropertySchema(BaseSchema):
    name = fields.String(required=True, validate=validate.Length(min=2, max=120))
    address_line = fields.String(required=True, validate=validate.Length(min=3, max=255))
    city = fields.String(required=True, validate=validate.Length(min=2, max=80))
    state = fields.String(required=True, validate=validate.Length(min=2, max=80))
    pincode = fields.String(required=True, validate=validate.Regexp(r"^\d{6}$", error="Enter a 6-digit pincode."))
    property_type = fields.String(required=True, validate=validate.OneOf(PROPERTY_TYPES))
    description = fields.String(allow_none=True, validate=validate.Length(max=2000))
    units = fields.List(fields.Nested(UnitSchema), validate=validate.Length(max=200))


class PropertyUpdateSchema(BaseSchema):
    name = fields.String(validate=validate.Length(min=2, max=120))
    address_line = fields.String(validate=validate.Length(min=3, max=255))
    city = fields.String(validate=validate.Length(min=2, max=80))
    state = fields.String(validate=validate.Length(min=2, max=80))
    pincode = fields.String(validate=validate.Regexp(r"^\d{6}$", error="Enter a 6-digit pincode."))
    property_type = fields.String(validate=validate.OneOf(PROPERTY_TYPES))
    description = fields.String(allow_none=True, validate=validate.Length(max=2000))


# ---- tenants -------------------------------------------------------------
class TenantSchema(BaseSchema):
    full_name = fields.String(required=True, validate=validate.Length(min=2, max=120))
    phone = fields.String(required=True, validate=phone_validator)
    email = fields.Email(allow_none=True, validate=validate.Length(max=255))
    emergency_contact_name = fields.String(allow_none=True, validate=validate.Length(max=120))
    emergency_contact_phone = fields.String(allow_none=True, validate=phone_validator)

    @pre_load
    def _blank_to_none(self, data, **kwargs):
        if isinstance(data, dict):
            for k in ("email", "emergency_contact_name", "emergency_contact_phone"):
                if data.get(k) == "":
                    data[k] = None
        return data


class TenantUpdateSchema(TenantSchema):
    def __init__(self, *args, **kwargs):
        kwargs["partial"] = True
        super().__init__(*args, **kwargs)


class InviteAcceptSchema(BaseSchema):
    token = fields.String(required=True)
    email = fields.Email(required=True, validate=validate.Length(max=255))
    password = fields.String(required=True)

    @pre_load
    def _lower_email(self, data, **kwargs):
        if isinstance(data, dict) and isinstance(data.get("email"), str):
            data["email"] = data["email"].lower()
        return data

    @validates("password")
    def _pw(self, value, **kwargs):
        msg = validate_password_strength(value)
        if msg:
            raise ValidationError(msg)


class InviteClaimSchema(BaseSchema):
    token = fields.String(required=True)


# ---- tenancies and agreements ---------------------------------------------
PERCENT = fields.Decimal(places=2, validate=validate.Range(min=Decimal("0"), max=Decimal("100")))


class NewAgreementSchema(BaseSchema):
    """Agreement terms supplied at move-in. The start date is the move-in date."""
    end_date = fields.Date(required=True)
    monthly_rent = money(required=True)
    security_deposit = money(load_default=Decimal("0"))
    rent_due_day = fields.Integer(load_default=5, validate=validate.Range(min=1, max=28))
    notice_period_days = fields.Integer(load_default=30, validate=validate.Range(min=0, max=365))
    escalation_percent = fields.Decimal(places=2, load_default=Decimal("0"),
                                        validate=validate.Range(min=Decimal("0"), max=Decimal("100")))
    late_fee_per_day = money(load_default=Decimal("0"))
    grace_days = fields.Integer(load_default=0, validate=validate.Range(min=0, max=30))
    notes = fields.String(allow_none=True, validate=validate.Length(max=1000))


class MoveInSchema(BaseSchema):
    unit_id = fields.Integer(required=True)
    tenant_id = fields.Integer(required=True)
    move_in_date = fields.Date(required=True)
    agreement = fields.Nested(NewAgreementSchema, required=True)
    deposit_received = money(load_default=Decimal("0"))
    rent_start_date = fields.Date()  # defaults to the move-in date

    @validates_schema
    def _dates(self, data, **kwargs):
        if data.get("rent_start_date") and data.get("move_in_date") and data["rent_start_date"] < data["move_in_date"]:
            raise ValidationError({"rent_start_date": ["Rent cannot start before the move-in date."]})
        ag = data.get("agreement")
        if ag and data.get("move_in_date") and ag["end_date"] <= data["move_in_date"]:
            raise ValidationError({"agreement": {"end_date": ["End date must be after the move-in date."]}})


class EndTenancySchema(BaseSchema):
    move_out_date = fields.Date(required=True)


class AgreementUpdateSchema(BaseSchema):
    """Only terms that do not change the money already owed. Rent and dates change through renewal."""
    rent_due_day = fields.Integer(validate=validate.Range(min=1, max=28))
    notice_period_days = fields.Integer(validate=validate.Range(min=0, max=365))
    late_fee_per_day = money()
    grace_days = fields.Integer(validate=validate.Range(min=0, max=30))
    escalation_percent = PERCENT
    notes = fields.String(allow_none=True, validate=validate.Length(max=1000))


class RenewSchema(BaseSchema):
    start_date = fields.Date()  # defaults to the day after the current agreement ends
    end_date = fields.Date(required=True)
    monthly_rent = money()  # defaults to the current rent plus the escalation percentage
    security_deposit = money()
    rent_due_day = fields.Integer(validate=validate.Range(min=1, max=28))
    notice_period_days = fields.Integer(validate=validate.Range(min=0, max=365))
    escalation_percent = PERCENT
    late_fee_per_day = money()
    grace_days = fields.Integer(validate=validate.Range(min=0, max=30))
    notes = fields.String(allow_none=True, validate=validate.Length(max=1000))


# ---- rent and payments -----------------------------------------------------
def positive_money(**kw):
    return fields.Decimal(places=2, validate=validate.Range(min=Decimal("0.01"), max=MONEY_MAX), **kw)


class PaymentSchema(BaseSchema):
    tenancy_id = fields.Integer(required=True)
    amount = positive_money(required=True)
    paid_on = fields.Date(required=True)
    method = fields.String(required=True, validate=validate.OneOf(("cash", "upi", "bank", "cheque")))
    reference = fields.String(allow_none=True, validate=validate.Length(max=80))
    charge_id = fields.Integer(allow_none=True)  # pay this charge first


class VoidSchema(BaseSchema):
    reason = fields.String(required=True, validate=validate.Length(min=3, max=255))


class ManualChargeSchema(BaseSchema):
    tenancy_id = fields.Integer(required=True)
    charge_type = fields.String(required=True, validate=validate.OneOf(("utility", "other")))
    amount = positive_money(required=True)
    due_date = fields.Date(required=True)
    description = fields.String(required=True, validate=validate.Length(min=2, max=255))


class RentStartSchema(BaseSchema):
    rent_start_date = fields.Date(required=True)


# ---- vendors and maintenance ----------------------------------------------
CATEGORIES = ("plumbing", "electrical", "water", "appliance", "structural", "pest", "cleaning", "other")
STATUSES = ("open", "assigned", "in_progress", "resolved", "closed", "reopened")


class VendorSchema(BaseSchema):
    name = fields.String(required=True, validate=validate.Length(min=2, max=120))
    phone = fields.String(required=True, validate=phone_validator)
    trade = fields.String(required=True, validate=validate.Length(min=2, max=40))


class VendorUpdateSchema(VendorSchema):
    def __init__(self, *args, **kwargs):
        kwargs["partial"] = True
        super().__init__(*args, **kwargs)


class MaintenanceCreateSchema(BaseSchema):
    unit_id = fields.Integer(required=True)
    tenant_id = fields.Integer(allow_none=True)
    category = fields.String(required=True, validate=validate.OneOf(CATEGORIES))
    title = fields.String(required=True, validate=validate.Length(min=3, max=150))
    description = fields.String(required=True, validate=validate.Length(min=5, max=2000))
    priority = fields.String(load_default="medium", validate=validate.OneOf(("low", "medium", "high")))


class TenantRequestSchema(BaseSchema):
    """What a tenant can submit. The unit is their own active tenancy, so no unit_id is taken."""
    unit_id = fields.Integer(allow_none=True)
    category = fields.String(required=True, validate=validate.OneOf(CATEGORIES))
    title = fields.String(required=True, validate=validate.Length(min=3, max=150))
    description = fields.String(required=True, validate=validate.Length(min=5, max=2000))
    priority = fields.String(load_default="medium", validate=validate.OneOf(("low", "medium", "high")))


class MaintenanceStatusSchema(BaseSchema):
    status = fields.String(required=True, validate=validate.OneOf(("assigned", "in_progress", "resolved", "reopened")))
    note = fields.String(allow_none=True, validate=validate.Length(max=1000))


class AssignSchema(BaseSchema):
    vendor_id = fields.Integer(required=True)
    note = fields.String(allow_none=True, validate=validate.Length(max=1000))


class MaintenanceUpdateSchema(BaseSchema):
    priority = fields.String(validate=validate.OneOf(("low", "medium", "high")))
    cost = money(allow_none=True)
    note = fields.String(allow_none=True, validate=validate.Length(max=1000))


class NoteSchema(BaseSchema):
    note = fields.String(required=True, validate=validate.Length(min=3, max=1000))


# ---- deposits ---------------------------------------------------------------
class DepositAmountSchema(BaseSchema):
    amount = positive_money(required=True)
    reason = fields.String(required=True, validate=validate.Length(min=3, max=255))


class RefundSchema(BaseSchema):
    amount = positive_money(required=True)
    reason = fields.String(load_default="Deposit refunded", validate=validate.Length(min=3, max=255))


class DepositResolveSchema(BaseSchema):
    decision = fields.String(required=True, validate=validate.OneOf(("approve", "reject")))
    note = fields.String(allow_none=True, validate=validate.Length(max=1000))


class DisputeSchema(BaseSchema):
    reason = fields.String(required=True, validate=validate.Length(min=5, max=1000))


# ---- expenses and reports ------------------------------------------------------
EXPENSE_CATEGORIES = ("property_tax", "utilities", "insurance", "legal", "cleaning", "other")


class ExpenseSchema(BaseSchema):
    property_id = fields.Integer(required=True)
    unit_id = fields.Integer(allow_none=True)
    category = fields.String(required=True, validate=validate.OneOf(EXPENSE_CATEGORIES))
    amount = positive_money(required=True)
    spent_on = fields.Date(required=True)
    note = fields.String(allow_none=True, validate=validate.Length(max=255))


class ExpenseUpdateSchema(BaseSchema):
    category = fields.String(validate=validate.OneOf(EXPENSE_CATEGORIES))
    amount = positive_money()
    spent_on = fields.Date()
    note = fields.String(allow_none=True, validate=validate.Length(max=255))
