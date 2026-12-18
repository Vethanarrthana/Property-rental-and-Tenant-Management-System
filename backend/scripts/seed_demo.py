"""Fill an owner account with demo data: one example of every kind of input the app accepts.

It signs in to the RUNNING backend and uses the same API as the website, so every record passes the app's
own validation. Nothing is written to the database directly.

Usage (backend must be running on port 5000):
    cd backend
    python scripts/seed_demo.py --email you@example.com

The password is asked for at the prompt (it is not shown and not saved). To use another server:
    python scripts/seed_demo.py --email you@example.com --api http://localhost:5000

Safe to run twice: if the demo properties are already there, it stops without adding anything.
All demo names start with "Demo" so you can tell them from your own records.
"""
import argparse
import getpass
import json
import os
import sys
import urllib.error
import urllib.request
from datetime import date, datetime, timedelta, timezone

IST = timezone(timedelta(hours=5, minutes=30))  # same "today" the server uses
TODAY = datetime.now(IST).date()


# ---- tiny HTTP client --------------------------------------------------------------
class Api:
    def __init__(self, base):
        self.base, self.token = base.rstrip("/"), None

    def call(self, method, path, body=None):
        req = urllib.request.Request(
            self.base + path, method=method, data=json.dumps(body).encode() if body is not None else None,
            headers={"Content-Type": "application/json", **({"Authorization": f"Bearer {self.token}"} if self.token else {})})
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                return json.loads(r.read() or "null")
        except urllib.error.HTTPError as e:
            detail = {}
            try:
                detail = json.loads(e.read() or "{}")
            except ValueError:
                pass
            err = detail.get("error", {})
            fields = err.get("fields")
            raise RuntimeError(f"{method} {path} -> {e.code}: {err.get('message', 'error')} {fields or ''}".strip())
        except urllib.error.URLError as e:
            raise SystemExit(f"Cannot reach the backend at {self.base}. Is it running? ({e.reason})")

    get = lambda self, p: self.call("GET", p)
    post = lambda self, p, b=None: self.call("POST", p, b if b is not None else {})
    patch = lambda self, p, b: self.call("PATCH", p, b)


# ---- date helpers (all relative to today, so overdue / expiring examples stay true whenever you run it) ----
def first_of_month(d):
    return d.replace(day=1)


def months_ago(n):
    d = first_of_month(TODAY)
    for _ in range(n):
        d = first_of_month(d - timedelta(days=1))
    return d


def iso(d):
    return d.isoformat()


def clamp(d):
    """A date inside the past: never later than today."""
    return min(d, TODAY)


ok_count, fail_count = 0, 0


def step(label, fn):
    """Run one step; report it; keep going if it fails so one problem does not stop the rest."""
    global ok_count, fail_count
    try:
        result = fn()
        ok_count += 1
        print(f"  ok   {label}")
        return result
    except RuntimeError as e:
        fail_count += 1
        print(f"  FAIL {label}\n       {e}")
        return None


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--email", required=True)
    ap.add_argument("--api", default="http://localhost:5000")
    args = ap.parse_args()
    password = os.environ.get("DEMO_PASSWORD") or getpass.getpass(f"Password for {args.email}: ")

    api = Api(args.api)
    try:
        tokens = api.post("/api/auth/login", {"email": args.email, "password": password})
    except RuntimeError as e:
        raise SystemExit(f"Sign-in failed: {e}")
    api.token = tokens["access_token"]
    if tokens["user"]["role"] != "owner":
        raise SystemExit("This account is not an owner account. Sign in with an owner account.")
    print(f"Signed in as {tokens['user']['full_name']}. Today is {TODAY:%d %b %Y} (India).\n")

    existing = {p["name"] for p in api.get("/api/properties?per_page=100")["items"]}
    if "Demo Lake View Apartments" in existing:
        print("Demo data is already in this account. Nothing was added.")
        return

    # ------------------------------------------------------------------ properties and units
    print("Properties and units")
    lake = step("Apartment building with 4 flats", lambda: api.post("/api/properties", {
        "name": "Demo Lake View Apartments", "address_line": "5 Park Road, Race Course", "city": "Coimbatore",
        "state": "Tamil Nadu", "pincode": "641018", "property_type": "apartment_building",
        "description": "Four flats near the park. Parking and lift.",
        "units": [
            {"label": "A1", "bedrooms": 2, "bathrooms": 2, "area_sqft": 950, "monthly_rent": "9000", "security_deposit": "45000",
             "facilities": ["parking", "lift", "water_supply"]},
            {"label": "A2", "bedrooms": 2, "bathrooms": 1, "area_sqft": 900, "monthly_rent": "9500", "security_deposit": "47500",
             "facilities": ["parking", "lift"]},
            {"label": "A3", "bedrooms": 3, "bathrooms": 2, "area_sqft": 1200, "monthly_rent": "10000", "security_deposit": "50000",
             "facilities": ["parking", "lift", "power_backup", "security"]},
            {"label": "A4", "bedrooms": 1, "bathrooms": 1, "area_sqft": 600, "monthly_rent": "6500", "security_deposit": "26000",
             "facilities": ["lift"]},
        ]}))
    pg = step("PG with 3 rooms", lambda: api.post("/api/properties", {
        "name": "Demo Student PG", "address_line": "22 College Road", "city": "Coimbatore", "state": "Tamil Nadu",
        "pincode": "641014", "property_type": "pg",
        "units": [{"label": "R1", "bedrooms": 1, "bathrooms": 1, "monthly_rent": "4500", "security_deposit": "9000", "facilities": ["wifi", "furnished"]},
                  {"label": "R2", "bedrooms": 1, "bathrooms": 1, "monthly_rent": "4500", "security_deposit": "9000", "facilities": ["wifi", "furnished"]},
                  {"label": "R3", "bedrooms": 1, "bathrooms": 1, "monthly_rent": "5000", "security_deposit": "10000", "facilities": ["wifi"]}]}))
    shop = step("Commercial shop", lambda: api.post("/api/properties", {
        "name": "Demo Corner Shop", "address_line": "1 Market Street", "city": "Coimbatore", "state": "Tamil Nadu",
        "pincode": "641001", "property_type": "commercial",
        "units": [{"label": "Whole property", "bedrooms": 0, "bathrooms": 1, "area_sqft": 700, "monthly_rent": "25000",
                   "security_deposit": "100000", "facilities": ["security", "power_backup"]}]}))
    cottage = step("House (for a tenant who moves out)", lambda: api.post("/api/properties", {
        "name": "Demo Old Cottage", "address_line": "9 Temple Road", "city": "Erode", "state": "Tamil Nadu",
        "pincode": "638001", "property_type": "house",
        "units": [{"label": "Whole house", "bedrooms": 2, "bathrooms": 1, "monthly_rent": "7000", "security_deposit": "30000"}]}))
    plot = step("A property to archive", lambda: api.post("/api/properties", {
        "name": "Demo Archived Plot", "address_line": "Survey 14", "city": "Salem", "state": "Tamil Nadu",
        "pincode": "636001", "property_type": "house",
        "units": [{"label": "Whole house", "monthly_rent": "5000", "security_deposit": "10000"}]}))
    if not all([lake, pg, shop, cottage, plot]):
        raise SystemExit("\nCould not create the properties, so the rest cannot continue. See the errors above.")

    unit = {u["label"]: u["id"] for u in lake["property"]["units"]}
    room = {u["label"]: u["id"] for u in pg["property"]["units"]}
    shop_unit = shop["property"]["units"][0]["id"]
    cottage_unit = cottage["property"]["units"][0]["id"]
    step("Mark flat A4 under maintenance", lambda: api.patch(f"/api/units/{unit['A4']}", {"status": "maintenance"}))
    step("Archive the plot", lambda: api.post(f"/api/properties/{plot['property']['id']}/archive"))
    step("Edit a property's details", lambda: api.patch(f"/api/properties/{lake['property']['id']}", {"description": "Four flats near the park. Parking, lift and 24-hour water."}))

    # ------------------------------------------------------------------ tenants
    print("\nTenants")
    def tenant(name, phone, **extra):
        r = step(f"Tenant {name}", lambda: api.post("/api/tenants", {"full_name": name, "phone": phone, **extra}))
        return r["tenant"]["id"] if r else None

    meena = tenant("Demo Meena Raj", "9000800001", email="meena.raj@example.com",
                   emergency_contact_name="Raj Kumar", emergency_contact_phone="9000800101")
    karthik = tenant("Demo Karthik S", "9000800002", email="karthik.s@example.com")
    divya = tenant("Demo Divya P", "9000800003", emergency_contact_name="Padma P", emergency_contact_phone="9000800103")
    arun = tenant("Demo Arun K", "9000800004")
    bhavya = tenant("Demo Bhavya L", "9000800005")
    sharma = tenant("Demo Sharma Traders", "9000800006", email="sharma.traders@example.com")
    ramesh = tenant("Demo Ramesh T", "9000800007")
    sunita = tenant("Demo Sunita M", "9000800008")
    tenant("Demo Priya N (not yet in a unit)", "9000800009")

    # ------------------------------------------------------------------ move-ins (agreements)
    print("\nMove-ins and agreements")
    def move_in(label, unit_id, tenant_id, move_in_date, end_date, rent, deposit, **kw):
        body = {"unit_id": unit_id, "tenant_id": tenant_id, "move_in_date": iso(move_in_date),
                "deposit_received": str(kw.pop("deposit_received", deposit)),
                "agreement": {"end_date": iso(end_date), "monthly_rent": str(rent), "security_deposit": str(deposit),
                              "rent_due_day": kw.pop("due_day", 5), "notice_period_days": kw.pop("notice", 30),
                              "escalation_percent": str(kw.pop("escalation", 5)), "late_fee_per_day": str(kw.pop("late_fee", 0)),
                              "grace_days": kw.pop("grace", 0), "notes": kw.pop("notes", None)}}
        body.update(kw)
        r = step(label, lambda: api.post("/api/tenancies", body))
        return r["tenancy"]["id"] if r else None

    t_meena = move_in("Meena in A1: 3 months ago, late fee rules", unit["A1"], meena, months_ago(3), months_ago(3) + timedelta(days=364),
                      9000, 45000, due_day=5, late_fee=40, grace=2, notes="Pets not allowed. Two-wheeler parking only.")
    t_karthik = move_in("Karthik in A2: 2 months ago, due on the 1st", unit["A2"], karthik, months_ago(2), months_ago(2) + timedelta(days=364),
                        9500, 47500, due_day=1, escalation=0, notice=60)
    t_divya = move_in("Divya in A3: mid-month (part-month rent), ends in 40 days", unit["A3"], divya, TODAY - timedelta(days=9),
                      TODAY + timedelta(days=40), 10000, 50000, due_day=10, escalation=8, late_fee=100, grace=3,
                      deposit_received=25000, notes="Half of the deposit paid so far. Balance due next month.")
    t_arun = move_in("Arun in PG room R1: 2 months ago", room["R1"], arun, months_ago(2), months_ago(2) + timedelta(days=179),
                     4500, 9000, due_day=7, escalation=0, notice=15)
    t_bhavya = move_in("Bhavya in R2: moved in 5 months ago, rent tracked from this month", room["R2"], bhavya, months_ago(5),
                       months_ago(5) + timedelta(days=364), 4500, 9000, due_day=7, escalation=0,
                       rent_start_date=iso(first_of_month(TODAY)))
    t_sharma = move_in("Sharma Traders in the shop: 3 months ago, 10% yearly increase", shop_unit, sharma, months_ago(3),
                       months_ago(3) + timedelta(days=364), 25000, 100000, due_day=10, escalation=10, late_fee=200, grace=5, notice=90)
    t_ramesh = move_in("Ramesh in Old Cottage (will move out)", cottage_unit, ramesh, months_ago(4), months_ago(4) + timedelta(days=364),
                       7000, 30000, due_day=5, escalation=5)
    t_sunita = move_in("Sunita in PG room R3 (will move out)", room["R3"], sunita, months_ago(3), months_ago(3) + timedelta(days=179),
                       5000, 10000, due_day=5, escalation=0)

    # ------------------------------------------------------------------ payments
    print("\nPayments")
    def pay(label, tenancy, amount, when, method, reference=None, charge_id=None):
        if not tenancy:
            return None
        r = step(label, lambda: api.post("/api/payments", {"tenancy_id": tenancy, "amount": str(amount), "paid_on": iso(clamp(when)),
                                                           "method": method, "reference": reference, "charge_id": charge_id}))
        return r["payment"] if r else None

    # Meena: pays two months in full, a third only partly, and the latest month not at all (overdue + partial)
    pay("Meena pays month 1 by UPI", t_meena, 9000, months_ago(3) + timedelta(days=3), "upi", "UPI 410022331")
    pay("Meena pays month 2 by cash", t_meena, 9000, months_ago(2) + timedelta(days=4), "cash")
    pay("Meena pays only part of month 3", t_meena, 4000, months_ago(1) + timedelta(days=19), "bank", "NEFT 88231")
    # Karthik: always on time, then pays ahead (advance credit)
    pay("Karthik pays month 1 (cheque)", t_karthik, 9500, months_ago(2), "cheque", "Cheque 004512")
    pay("Karthik pays month 2", t_karthik, 9500, months_ago(1), "upi", "UPI 410099812")
    pay("Karthik pays this month plus 5,000 extra (advance credit)", t_karthik, 14500, first_of_month(TODAY), "upi", "UPI 410118877")
    # Divya: a part payment, then a mistaken one that is voided
    divya_pay = pay("Divya pays part of her first month", t_divya, 3000, TODAY - timedelta(days=8), "upi", "UPI 410130004")
    wrong = pay("Divya: a payment entered by mistake", t_divya, 1000, TODAY - timedelta(days=7), "cash")
    if wrong:
        step("Void the mistaken payment (with a reason)", lambda: api.post(f"/api/payments/{wrong['id']}/void", {"reason": "Entered twice by mistake"}))
    # Arun pays on time; Sharma pays in full each month by bank transfer
    pay("Arun pays month 1", t_arun, 4500, months_ago(2) + timedelta(days=5), "upi", "UPI 410044556")
    pay("Arun pays month 2", t_arun, 4500, months_ago(1) + timedelta(days=5), "upi", "UPI 410077889")
    for k in (3, 2, 1):
        pay(f"Sharma pays rent {k} months ago", t_sharma, 25000, months_ago(k) + timedelta(days=8), "bank", f"RTGS 7700{k}")
    # Ramesh pays two months, then stops; Sunita pays two of three months
    pay("Ramesh pays month 1", t_ramesh, 7000, months_ago(4) + timedelta(days=3), "cash")
    pay("Ramesh pays month 2", t_ramesh, 7000, months_ago(3) + timedelta(days=3), "cash")
    pay("Sunita pays month 1", t_sunita, 5000, months_ago(3) + timedelta(days=2), "upi", "UPI 410021100")
    pay("Sunita pays month 2", t_sunita, 5000, months_ago(2) + timedelta(days=2), "upi", "UPI 410021101")

    # ------------------------------------------------------------------ extra charges, late fee, waiver
    print("\nCharges")
    if t_meena:
        step("Utility charge for Meena (electricity)", lambda: api.post("/api/charges", {
            "tenancy_id": t_meena, "charge_type": "utility", "amount": "850", "due_date": iso(clamp(TODAY - timedelta(days=3))),
            "description": "Electricity bill, previous month"}))
        ledger = api.get(f"/api/tenancies/{t_meena}/ledger")
        overdue_rent = [c for c in ledger["charges"] if c["charge_type"] == "rent" and not c["is_void"] and c["is_overdue"]
                        and float(c["accrued_late_fee"]) > 0]
        if overdue_rent:
            step("Add the late fee to Meena's overdue rent", lambda: api.post(f"/api/charges/{overdue_rent[0]['id']}/late-fee"))
    if t_karthik:
        step("Other charge for Karthik (parking sticker)", lambda: api.post("/api/charges", {
            "tenancy_id": t_karthik, "charge_type": "other", "amount": "500", "due_date": iso(clamp(TODAY - timedelta(days=1))),
            "description": "Parking sticker"}))
    if t_arun:
        waived = step("A charge to waive (late key return)", lambda: api.post("/api/charges", {
            "tenancy_id": t_arun, "charge_type": "other", "amount": "300", "due_date": iso(TODAY), "description": "Late key return"}))
        if waived:
            step("Waive it (void with a reason)", lambda: api.post(f"/api/charges/{waived['charge']['id']}/void", {"reason": "Waived by owner"}))

    # ------------------------------------------------------------------ agreement changes
    print("\nAgreement changes")
    if t_sharma:
        ten = api.get(f"/api/tenancies/{t_sharma}")["tenancy"]
        current = next(a for a in ten["agreements"] if a["status"] == "active")
        step("Renew Sharma Traders (rent rises 10%)", lambda: api.post(f"/api/agreements/{current['id']}/renew",
                                                                      {"end_date": iso(date.fromisoformat(current["end_date"]) + timedelta(days=365))}))
    if t_karthik:
        ag = next(a for a in api.get(f"/api/tenancies/{t_karthik}")["tenancy"]["agreements"] if a["status"] == "active")
        step("Edit Karthik's agreement terms", lambda: api.patch(f"/api/agreements/{ag['id']}", {"grace_days": 2, "late_fee_per_day": "30",
                                                                                                 "notes": "Rent can be paid by UPI to the owner's number."}))

    # ------------------------------------------------------------------ deposit top-up
    print("\nDeposit")
    if t_divya:
        step("Divya pays the rest of her deposit", lambda: api.post(f"/api/tenancies/{t_divya}/deposit/received",
                                                                 {"amount": "25000", "reason": "Balance of security deposit"}))

    # ------------------------------------------------------------------ vendors and repairs
    print("\nVendors and repairs")
    def vendor(name, phone, trade):
        r = step(f"Vendor {name}", lambda: api.post("/api/vendors", {"name": name, "phone": phone, "trade": trade}))
        return r["vendor"]["id"] if r else None

    v_plumb = vendor("Demo Ravi Plumbing", "9811100001", "Plumber")
    v_elec = vendor("Demo Spark Electricals", "9811100002", "Electrician")
    v_cool = vendor("Demo CoolAir Services", "9811100003", "AC and appliances")
    vendor("Demo Old Vendor (archive me)", "9811100004", "Carpenter")

    def repair(label, unit_id, tenant_id, category, title, description, priority="medium"):
        r = step(label, lambda: api.post("/api/maintenance", {"unit_id": unit_id, "tenant_id": tenant_id, "category": category,
                                                              "title": title, "description": description, "priority": priority}))
        return r["request"]["id"] if r else None

    def move(rid, status, note=None):
        if rid:
            step(f"   -> {status.replace('_', ' ')}", lambda: api.post(f"/api/maintenance/{rid}/status", {"status": status, "note": note}))

    def assign(rid, vendor_id):
        if rid and vendor_id:
            step("   -> assign vendor", lambda: api.post(f"/api/maintenance/{rid}/assign", {"vendor_id": vendor_id}))

    r1 = repair("Open: kitchen tap leaking (high)", unit["A1"], meena, "plumbing", "Kitchen tap leaking",
                "Water drips under the sink every morning.", "high")
    r2 = repair("Assigned: noisy ceiling fan", unit["A2"], karthik, "electrical", "Ceiling fan is noisy", "The bedroom fan rattles at high speed.")
    assign(r2, v_elec)
    r3 = repair("In progress: shop shutter stuck", shop_unit, sharma, "structural", "Shutter lock stuck", "The rolling shutter does not lock.", "high")
    assign(r3, v_elec); move(r3, "in_progress", "Technician visited, part ordered")
    r4 = repair("Resolved with cost: AC not cooling", unit["A3"], divya, "appliance", "AC not cooling", "The bedroom AC runs but does not cool.")
    assign(r4, v_cool); move(r4, "in_progress"); move(r4, "resolved", "Gas refilled, filter cleaned")
    if r4:
        step("   -> record cost 1,800", lambda: api.patch(f"/api/maintenance/{r4}", {"cost": "1800"}))
    r5 = repair("Closed: water heater replaced", room["R1"], arun, "appliance", "Water heater not working", "No hot water since Monday.")
    assign(r5, v_plumb); move(r5, "in_progress"); move(r5, "resolved", "Replaced the heater")
    if r5:
        step("   -> record cost 3,500", lambda: api.patch(f"/api/maintenance/{r5}", {"cost": "3500"}))
        step("   -> close", lambda: api.post(f"/api/maintenance/{r5}/close"))
    r6 = repair("Reopened: window latch broke again", unit["A2"], karthik, "structural", "Window latch broken", "The living room window will not stay shut.")
    assign(r6, v_plumb); move(r6, "resolved", "Latch repaired")
    move(r6, "reopened", "The latch broke again after two days")
    old = api.get("/api/vendors?per_page=100")["items"]
    spare = next((v for v in old if v["name"] == "Demo Old Vendor (archive me)"), None)
    if spare:
        step("Archive the spare vendor", lambda: api.post(f"/api/vendors/{spare['id']}/archive"))

    # ------------------------------------------------------------------ move-outs and deposits
    print("\nMove-outs and deposit settlement")
    if t_ramesh:
        step("Ramesh moves out 10 days ago", lambda: api.post(f"/api/tenancies/{t_ramesh}/end", {"move_out_date": iso(TODAY - timedelta(days=10))}))
        step("Propose a damage deduction (broken window)", lambda: api.post(f"/api/tenancies/{t_ramesh}/deposit/deductions",
                                                                         {"amount": "2000", "reason": "Broken bedroom window"}))
        owed = float(api.get(f"/api/tenancies/{t_ramesh}/ledger")["balance"]["outstanding"])
        if owed > 0:
            step("Propose deducting his unpaid rent", lambda: api.post(f"/api/tenancies/{t_ramesh}/deposit/outstanding-rent"))
        for tx in api.get(f"/api/tenancies/{t_ramesh}/deposit")["transactions"]:
            if tx["kind"] == "deduction" and tx["status"] == "proposed":
                step(f"Apply deduction: {tx['reason']}", lambda tx=tx: api.post(f"/api/deposit-transactions/{tx['id']}/resolve",
                                                                               {"decision": "approve", "note": "Checked with photos"}))
        summary = api.get(f"/api/tenancies/{t_ramesh}/deposit")["summary"]
        if float(summary["held"]) > 0:
            step(f"Refund the rest of Ramesh's deposit ({summary['held']})", lambda: api.post(
                f"/api/tenancies/{t_ramesh}/deposit/refund", {"amount": summary["held"], "reason": "Final settlement"}))
    if t_sunita:
        step("Sunita moves out 15 days ago", lambda: api.post(f"/api/tenancies/{t_sunita}/end", {"move_out_date": iso(TODAY - timedelta(days=15))}))
        step("Propose a cleaning deduction (left PENDING for you to apply or reject)", lambda: api.post(
            f"/api/tenancies/{t_sunita}/deposit/deductions", {"amount": "1500", "reason": "Cleaning charges"}))

    # ------------------------------------------------------------------ expenses
    print("\nExpenses")
    pid = {"lake": lake["property"]["id"], "pg": pg["property"]["id"], "shop": shop["property"]["id"]}
    for label, prop, cat, amount, when, note in [
        ("Property tax", "lake", "property_tax", 12000, months_ago(2) + timedelta(days=2), "Half-year property tax"),
        ("Common-area electricity", "lake", "utilities", 2350, months_ago(1) + timedelta(days=9), "Lift and corridor lights"),
        ("Building insurance", "shop", "insurance", 4800, months_ago(3) + timedelta(days=14), "Annual premium"),
        ("Cleaning contract", "pg", "cleaning", 900, TODAY - timedelta(days=4), "Monthly deep clean"),
        ("Legal fees", "shop", "legal", 1500, months_ago(1) + timedelta(days=2), "Agreement drafting"),
    ]:
        step(f"Expense: {label}", lambda prop=prop, cat=cat, amount=amount, when=when, note=note: api.post("/api/expenses", {
            "property_id": pid[prop], "category": cat, "amount": str(amount), "spent_on": iso(clamp(when)), "note": note}))

    # ------------------------------------------------------------------ invite
    print("\nTenant invite")
    invite_url = None
    if meena:
        r = step("Create an invite link for Meena (so you can see the tenant side)", lambda: api.post(f"/api/tenants/{meena}/invite"))
        invite_url = r["invite_url"] if r else None

    # ------------------------------------------------------------------ summary
    print(f"\nDone: {ok_count} steps succeeded, {fail_count} failed.")
    try:
        d = api.get("/api/dashboard")
        print(f"\nDashboard now shows: {d['units']['occupied']} of {d['units']['total']} units occupied ({d['occupancy_percent']}%), "
              f"overdue Rs {d['overdue']['amount']} in {d['overdue']['count']} charges, {d['open_repairs']['count']} open repairs, "
              f"{len(d['expiring_agreements'])} agreement(s) ending within 60 days.")
    except RuntimeError:
        pass
    if invite_url:
        print("\nTo see the TENANT side: open this link in a private/incognito window and create a password.")
        print("It works once and expires in 7 days:")
        print(f"  {invite_url}")


if __name__ == "__main__":
    main()
