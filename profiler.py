"""
Data Quality Profiler
Interactive tool that profiles business data for completeness, validity,
duplicates, and freshness from CSV or SQL Server sources.

Author: Chad Harnish
Built with Claude Code
"""

import os
import re
import csv
import json
import argparse
import getpass
from datetime import datetime, timedelta
from dataclasses import dataclass, field
from typing import Optional

import pandas as pd

try:
    import pyodbc
    HAS_PYODBC = True
except ImportError:
    HAS_PYODBC = False

try:
    from Levenshtein import ratio as lev_ratio
    HAS_LEVENSHTEIN = True
except ImportError:
    HAS_LEVENSHTEIN = False


# ============================================================
# Column mapping
# ============================================================

DEFAULT_COLUMN_MAP = {
    "business_name": ["business_name", "company_name", "company", "name", "organization", "org_name", "account_name", "dba"],
    "address": ["address", "street", "address1", "street_address", "address_line_1", "addr"],
    "city": ["city", "town", "municipality"],
    "state": ["state", "st", "state_code", "province", "region"],
    "zip_code": ["zip", "zip_code", "zipcode", "postal_code", "postal", "zip5"],
    "phone": ["phone", "telephone", "phone_number", "main_phone", "business_phone", "tel"],
    "email": ["email", "email_address", "contact_email", "e_mail"],
    "website": ["website", "url", "web", "web_address", "homepage", "site_url"],
    "category": ["category", "type", "business_type", "industry", "sector", "classification"],
    "last_updated": ["last_updated", "updated_at", "modified_date", "last_modified", "date_modified", "updated"],
}

VALID_STATES = {
    "AL", "AK", "AZ", "AR", "CA", "CO", "CT", "DE", "FL", "GA",
    "HI", "ID", "IL", "IN", "IA", "KS", "KY", "LA", "ME", "MD",
    "MA", "MI", "MN", "MS", "MO", "MT", "NE", "NV", "NH", "NJ",
    "NM", "NY", "NC", "ND", "OH", "OK", "OR", "PA", "RI", "SC",
    "SD", "TN", "TX", "UT", "VT", "VA", "WA", "WV", "WI", "WY",
    "DC", "PR", "VI", "GU", "AS", "MP",
}


# ============================================================
# Data source connectors
# ============================================================

def connect_interactive() -> pd.DataFrame:
    """Prompt the user for data source and return a DataFrame."""
    print()
    print("DATA SOURCE SETUP")
    print("-" * 40)
    print("  1. CSV file")
    print("  2. SQL Server database")
    print("  3. Generate sample data (demo)")
    print()

    choice = input("Select source [1/2/3]: ").strip()

    if choice == "1":
        return connect_csv_interactive()
    elif choice == "2":
        return connect_db_interactive()
    elif choice == "3":
        return generate_sample_data()
    else:
        print("Invalid selection.")
        return pd.DataFrame()


def connect_csv_interactive() -> pd.DataFrame:
    """Prompt for CSV path and load it."""
    print()
    file_path = input("CSV file path: ").strip().strip('"')

    if not os.path.isfile(file_path):
        print(f"Error: File not found: {file_path}")
        return pd.DataFrame()

    try:
        df = pd.read_csv(file_path, dtype=str, keep_default_na=False)
        print(f"Loaded {len(df)} records with {len(df.columns)} columns.")
        return df
    except Exception as e:
        print(f"Error reading CSV: {e}")
        return pd.DataFrame()


def connect_db_interactive() -> pd.DataFrame:
    """Prompt for SQL Server connection details and load data."""
    if not HAS_PYODBC:
        print("Error: pyodbc is not installed. Run: pip install pyodbc")
        return pd.DataFrame()

    print()
    server = input("Server name (e.g., localhost\\SQLEXPRESS): ").strip()
    database = input("Database name: ").strip()
    table = input("Table or view name: ").strip()

    print()
    print("Authentication:")
    print("  1. Windows Authentication (trusted connection)")
    print("  2. SQL Server Authentication (username/password)")
    auth_choice = input("Select [1/2]: ").strip()

    if auth_choice == "2":
        username = input("Username: ").strip()
        password = getpass.getpass("Password: ")
        conn_str = (
            f"DRIVER={{ODBC Driver 17 for SQL Server}};"
            f"SERVER={server};"
            f"DATABASE={database};"
            f"UID={username};"
            f"PWD={password};"
        )
    else:
        conn_str = (
            f"DRIVER={{ODBC Driver 17 for SQL Server}};"
            f"SERVER={server};"
            f"DATABASE={database};"
            f"Trusted_Connection=yes;"
        )

    try:
        print(f"\nConnecting to {server}/{database}...")
        conn = pyodbc.connect(conn_str, timeout=10)
        query = f"SELECT * FROM [{table}]"
        df = pd.read_sql(query, conn, dtype=str)
        df = df.fillna("")
        conn.close()
        print(f"Loaded {len(df)} records with {len(df.columns)} columns.")
        return df
    except Exception as e:
        print(f"Connection error: {e}")
        return pd.DataFrame()


# ============================================================
# Column auto-mapping
# ============================================================

def auto_map_columns(df: pd.DataFrame) -> dict:
    """Auto-detect column mappings based on common naming conventions."""
    mapping = {}
    df_cols_lower = {col.lower().strip(): col for col in df.columns}

    for field_name, aliases in DEFAULT_COLUMN_MAP.items():
        matched = False
        for alias in aliases:
            if alias.lower() in df_cols_lower:
                mapping[field_name] = df_cols_lower[alias.lower()]
                matched = True
                break
        if not matched:
            mapping[field_name] = None

    return mapping


def confirm_mapping(df: pd.DataFrame, mapping: dict) -> dict:
    """Show the auto-detected mapping and let the user adjust."""
    print()
    print("COLUMN MAPPING (auto-detected)")
    print("-" * 40)

    available = list(df.columns)

    for field_name, col_name in mapping.items():
        status = col_name if col_name else "[not found]"
        print(f"  {field_name:<20} -> {status}")

    print()
    adjust = input("Adjust mappings? [y/N]: ").strip().lower()

    if adjust == "y":
        print()
        print(f"Available columns: {', '.join(available)}")
        print("(Press Enter to keep current mapping, type 'skip' to unmap)")
        print()
        for field_name in mapping:
            current = mapping[field_name] or "unmapped"
            new_val = input(f"  {field_name} [{current}]: ").strip()
            if new_val.lower() == "skip":
                mapping[field_name] = None
            elif new_val and new_val in available:
                mapping[field_name] = new_val
            elif new_val and new_val not in available:
                print(f"    '{new_val}' not found in columns, keeping {current}")

    return mapping


def apply_mapping(df: pd.DataFrame, mapping: dict) -> pd.DataFrame:
    """Rename columns according to the mapping."""
    rename_map = {}
    for field_name, col_name in mapping.items():
        if col_name and col_name in df.columns:
            rename_map[col_name] = field_name

    result = df.rename(columns=rename_map)
    return result


# ============================================================
# Validation functions
# ============================================================

def validate_email(value: str) -> bool:
    """RFC-compliant email format check."""
    if not value or not value.strip():
        return False
    pattern = r'^[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}$'
    return bool(re.match(pattern, value.strip()))


def validate_phone(value: str) -> bool:
    """Check for a valid US phone number (10 digits after stripping formatting)."""
    if not value or not value.strip():
        return False
    digits = re.sub(r'\D', '', value.strip())
    if digits.startswith('1') and len(digits) == 11:
        digits = digits[1:]
    return len(digits) == 10


def normalize_phone(value: str) -> str:
    """Normalize phone to (XXX) XXX-XXXX format."""
    if not value:
        return ""
    digits = re.sub(r'\D', '', value.strip())
    if digits.startswith('1') and len(digits) == 11:
        digits = digits[1:]
    if len(digits) == 10:
        return f"({digits[:3]}) {digits[3:6]}-{digits[6:]}"
    return value.strip()


def validate_zip(value: str) -> bool:
    """Check for valid US ZIP code (5-digit or ZIP+4)."""
    if not value or not value.strip():
        return False
    return bool(re.match(r'^\d{5}(-\d{4})?$', value.strip()))


def validate_state(value: str) -> bool:
    """Check for valid US state abbreviation."""
    if not value or not value.strip():
        return False
    return value.strip().upper() in VALID_STATES


def validate_url(value: str) -> bool:
    """Basic URL format validation."""
    if not value or not value.strip():
        return False
    pattern = r'^(https?://)?[a-zA-Z0-9][a-zA-Z0-9\-]*(\.[a-zA-Z]{2,})+(/.*)?$'
    return bool(re.match(pattern, value.strip()))


# ============================================================
# Quality analysis
# ============================================================

@dataclass
class RecordQuality:
    """Quality assessment for a single record."""
    index: int
    completeness_score: float = 0.0
    validity_score: float = 0.0
    freshness_score: float = 0.0
    overall_score: float = 0.0
    missing_fields: list = field(default_factory=list)
    invalid_fields: list = field(default_factory=list)
    days_since_update: Optional[int] = None


def analyze_completeness(df: pd.DataFrame) -> dict:
    """Analyze field-level and record-level completeness."""
    core_fields = ["business_name", "address", "city", "state", "zip_code", "phone", "email"]
    available_fields = [f for f in core_fields if f in df.columns]

    field_stats = {}
    for col in available_fields:
        filled = df[col].apply(lambda x: bool(str(x).strip())).sum()
        field_stats[col] = {
            "filled": int(filled),
            "empty": int(len(df) - filled),
            "completeness_pct": round(filled / max(len(df), 1) * 100, 1),
        }

    return field_stats


def analyze_validity(df: pd.DataFrame) -> dict:
    """Run validation checks on mapped fields."""
    checks = {}

    if "email" in df.columns:
        has_email = df["email"].apply(lambda x: bool(str(x).strip()))
        valid_email = df["email"].apply(validate_email)
        checks["email"] = {
            "total_present": int(has_email.sum()),
            "valid": int(valid_email.sum()),
            "invalid": int(has_email.sum() - valid_email.sum()),
            "validity_pct": round(valid_email.sum() / max(has_email.sum(), 1) * 100, 1),
        }

    if "phone" in df.columns:
        has_phone = df["phone"].apply(lambda x: bool(str(x).strip()))
        valid_phone = df["phone"].apply(validate_phone)
        checks["phone"] = {
            "total_present": int(has_phone.sum()),
            "valid": int(valid_phone.sum()),
            "invalid": int(has_phone.sum() - valid_phone.sum()),
            "validity_pct": round(valid_phone.sum() / max(has_phone.sum(), 1) * 100, 1),
        }

    if "zip_code" in df.columns:
        has_zip = df["zip_code"].apply(lambda x: bool(str(x).strip()))
        valid_zip = df["zip_code"].apply(validate_zip)
        checks["zip_code"] = {
            "total_present": int(has_zip.sum()),
            "valid": int(valid_zip.sum()),
            "invalid": int(has_zip.sum() - valid_zip.sum()),
            "validity_pct": round(valid_zip.sum() / max(has_zip.sum(), 1) * 100, 1),
        }

    if "state" in df.columns:
        has_state = df["state"].apply(lambda x: bool(str(x).strip()))
        valid_state = df["state"].apply(validate_state)
        checks["state"] = {
            "total_present": int(has_state.sum()),
            "valid": int(valid_state.sum()),
            "invalid": int(has_state.sum() - valid_state.sum()),
            "validity_pct": round(valid_state.sum() / max(has_state.sum(), 1) * 100, 1),
        }

    if "website" in df.columns:
        has_web = df["website"].apply(lambda x: bool(str(x).strip()))
        valid_web = df["website"].apply(validate_url)
        checks["website"] = {
            "total_present": int(has_web.sum()),
            "valid": int(valid_web.sum()),
            "invalid": int(has_web.sum() - valid_web.sum()),
            "validity_pct": round(valid_web.sum() / max(has_web.sum(), 1) * 100, 1),
        }

    return checks


def analyze_freshness(df: pd.DataFrame) -> dict:
    """Analyze data freshness based on last_updated timestamps."""
    if "last_updated" not in df.columns:
        return {"available": False}

    now = datetime.now()
    ages = []

    for val in df["last_updated"]:
        if not str(val).strip():
            ages.append(None)
            continue
        for fmt in ["%Y-%m-%d", "%m/%d/%Y", "%Y-%m-%d %H:%M:%S", "%m/%d/%Y %H:%M"]:
            try:
                dt = datetime.strptime(str(val).strip(), fmt)
                ages.append((now - dt).days)
                break
            except ValueError:
                continue
        else:
            ages.append(None)

    valid_ages = [a for a in ages if a is not None]
    no_timestamp = ages.count(None)

    if not valid_ages:
        return {
            "available": True,
            "no_timestamp": no_timestamp,
            "parseable": 0,
        }

    return {
        "available": True,
        "total_records": len(ages),
        "no_timestamp": no_timestamp,
        "parseable": len(valid_ages),
        "within_30_days": sum(1 for a in valid_ages if a <= 30),
        "within_90_days": sum(1 for a in valid_ages if a <= 90),
        "within_180_days": sum(1 for a in valid_ages if a <= 180),
        "within_365_days": sum(1 for a in valid_ages if a <= 365),
        "older_than_365": sum(1 for a in valid_ages if a > 365),
        "avg_age_days": round(sum(valid_ages) / len(valid_ages)),
        "max_age_days": max(valid_ages),
    }


def find_duplicates(df: pd.DataFrame, threshold: float = 0.85) -> list:
    """Find potential duplicate records using fuzzy name matching."""
    if "business_name" not in df.columns:
        return []

    if not HAS_LEVENSHTEIN:
        print("  Note: Install python-Levenshtein for fuzzy duplicate detection.")
        print("        Run: pip install python-Levenshtein")
        print("        Falling back to exact match only.")
        # Exact match fallback
        dupes = []
        seen = {}
        for i, row in df.iterrows():
            name = str(row.get("business_name", "")).strip().lower()
            if not name:
                continue
            if name in seen:
                dupes.append({
                    "record_a": seen[name],
                    "record_b": int(i),
                    "name_a": name,
                    "name_b": name,
                    "similarity": 1.0,
                    "match_type": "exact",
                })
            else:
                seen[name] = int(i)
        return dupes

    names = []
    for i, row in df.iterrows():
        name = str(row.get("business_name", "")).strip().lower()
        names.append((int(i), name))

    # Filter out empty names
    names = [(i, n) for i, n in names if n]

    dupes = []
    checked = set()

    for idx_a in range(len(names)):
        i_a, name_a = names[idx_a]
        for idx_b in range(idx_a + 1, len(names)):
            i_b, name_b = names[idx_b]

            pair_key = (i_a, i_b)
            if pair_key in checked:
                continue
            checked.add(pair_key)

            similarity = lev_ratio(name_a, name_b)
            if similarity >= threshold:
                match_type = "exact" if similarity == 1.0 else "fuzzy"

                # Boost confidence if address also matches
                addr_sim = 0.0
                if "address" in df.columns:
                    addr_a = str(df.at[i_a, "address"]).strip().lower() if i_a in df.index else ""
                    addr_b = str(df.at[i_b, "address"]).strip().lower() if i_b in df.index else ""
                    if addr_a and addr_b:
                        addr_sim = lev_ratio(addr_a, addr_b)

                dupes.append({
                    "record_a": i_a,
                    "record_b": i_b,
                    "name_a": name_a,
                    "name_b": name_b,
                    "similarity": round(similarity, 3),
                    "address_similarity": round(addr_sim, 3),
                    "match_type": match_type,
                })

    return sorted(dupes, key=lambda x: x["similarity"], reverse=True)


def score_records(df: pd.DataFrame) -> list:
    """Calculate a per-record quality score (0-100)."""
    core_fields = ["business_name", "address", "city", "state", "zip_code", "phone", "email"]
    available = [f for f in core_fields if f in df.columns]
    validators = {
        "email": validate_email,
        "phone": validate_phone,
        "zip_code": validate_zip,
        "state": validate_state,
        "website": validate_url,
    }

    records = []
    for i, row in df.iterrows():
        rq = RecordQuality(index=int(i))

        # Completeness (60% of score)
        filled = 0
        for col in available:
            val = str(row.get(col, "")).strip()
            if val:
                filled += 1
            else:
                rq.missing_fields.append(col)
        rq.completeness_score = (filled / max(len(available), 1)) * 60

        # Validity (30% of score)
        valid_checks = 0
        total_checks = 0
        for col, validator in validators.items():
            if col in df.columns and str(row.get(col, "")).strip():
                total_checks += 1
                if validator(str(row[col])):
                    valid_checks += 1
                else:
                    rq.invalid_fields.append(col)
        rq.validity_score = (valid_checks / max(total_checks, 1)) * 30

        # Freshness (10% of score)
        if "last_updated" in df.columns and str(row.get("last_updated", "")).strip():
            for fmt in ["%Y-%m-%d", "%m/%d/%Y", "%Y-%m-%d %H:%M:%S", "%m/%d/%Y %H:%M"]:
                try:
                    dt = datetime.strptime(str(row["last_updated"]).strip(), fmt)
                    rq.days_since_update = (datetime.now() - dt).days
                    if rq.days_since_update <= 90:
                        rq.freshness_score = 10
                    elif rq.days_since_update <= 365:
                        rq.freshness_score = 6
                    else:
                        rq.freshness_score = 2
                    break
                except ValueError:
                    continue
        else:
            rq.freshness_score = 0

        rq.overall_score = round(rq.completeness_score + rq.validity_score + rq.freshness_score, 1)
        records.append(rq)

    return records


# ============================================================
# Report generation
# ============================================================

def print_report(df, completeness, validity, freshness, duplicates, record_scores):
    """Print the full quality report to console."""
    print()
    print("=" * 60)
    print("DATA QUALITY PROFILER REPORT")
    print("=" * 60)
    print(f"  Records analyzed:     {len(df):,}")
    print(f"  Columns detected:     {len(df.columns)}")
    print()

    # Completeness
    print("FIELD COMPLETENESS")
    print("-" * 40)
    for field_name, stats in completeness.items():
        bar_len = int(stats["completeness_pct"] / 5)
        bar = "#" * bar_len + "." * (20 - bar_len)
        print(f"  {field_name:<18} [{bar}] {stats['completeness_pct']:>5.1f}%  ({stats['filled']}/{stats['filled'] + stats['empty']})")
    print()

    # Validity
    print("FIELD VALIDITY")
    print("-" * 40)
    for field_name, stats in validity.items():
        print(f"  {field_name:<18} {stats['valid']}/{stats['total_present']} valid ({stats['validity_pct']}%)")
        if stats["invalid"] > 0:
            print(f"  {'':18} {stats['invalid']} invalid records need attention")
    print()

    # Freshness
    if freshness.get("available") and freshness.get("parseable", 0) > 0:
        print("DATA FRESHNESS")
        print("-" * 40)
        print(f"  Records with timestamp:  {freshness['parseable']}/{freshness['total_records']}")
        if freshness.get("no_timestamp", 0) > 0:
            print(f"  Missing timestamp:       {freshness['no_timestamp']}")
        print(f"  Updated within 30 days:  {freshness.get('within_30_days', 0)}")
        print(f"  Updated within 90 days:  {freshness.get('within_90_days', 0)}")
        print(f"  Updated within 1 year:   {freshness.get('within_365_days', 0)}")
        print(f"  Older than 1 year:       {freshness.get('older_than_365', 0)}")
        print(f"  Average age:             {freshness.get('avg_age_days', 'N/A')} days")
        print()

    # Duplicates
    print("DUPLICATE DETECTION")
    print("-" * 40)
    if duplicates:
        print(f"  Potential duplicates found: {len(duplicates)}")
        for d in duplicates[:10]:
            conf = f"{d['similarity'] * 100:.0f}%"
            print(f"    [{conf}] \"{d['name_a']}\" <-> \"{d['name_b']}\"  (rows {d['record_a']}, {d['record_b']})")
        if len(duplicates) > 10:
            print(f"    ... and {len(duplicates) - 10} more")
    else:
        print("  No duplicates detected.")
    print()

    # Record quality distribution
    scores = [r.overall_score for r in record_scores]
    excellent = sum(1 for s in scores if s >= 80)
    good = sum(1 for s in scores if 60 <= s < 80)
    fair = sum(1 for s in scores if 40 <= s < 60)
    poor = sum(1 for s in scores if s < 40)
    avg_score = sum(scores) / max(len(scores), 1)

    print("RECORD QUALITY DISTRIBUTION")
    print("-" * 40)
    print(f"  Average quality score:   {avg_score:.1f}/100")
    print(f"  Excellent (80-100):      {excellent} records")
    print(f"  Good (60-79):            {good} records")
    print(f"  Fair (40-59):            {fair} records")
    print(f"  Poor (0-39):             {poor} records")
    print()

    # Bottom 5 records
    worst = sorted(record_scores, key=lambda r: r.overall_score)[:5]
    if worst:
        print("LOWEST QUALITY RECORDS (bottom 5)")
        print("-" * 40)
        for rq in worst:
            name = ""
            if "business_name" in df.columns and rq.index in df.index:
                name = str(df.at[rq.index, "business_name"])[:40]
            missing = ", ".join(rq.missing_fields) if rq.missing_fields else "none"
            invalid = ", ".join(rq.invalid_fields) if rq.invalid_fields else "none"
            print(f"  Row {rq.index}: {name:<40} Score: {rq.overall_score}/100")
            print(f"    Missing: {missing}")
            print(f"    Invalid: {invalid}")
        print()


def write_csv_report(df, record_scores, output_path):
    """Write per-record quality scores to CSV."""
    with open(output_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow([
            "row_index", "business_name", "overall_score",
            "completeness_score", "validity_score", "freshness_score",
            "missing_fields", "invalid_fields", "days_since_update",
        ])
        for rq in sorted(record_scores, key=lambda r: r.overall_score):
            name = ""
            if "business_name" in df.columns and rq.index in df.index:
                name = str(df.at[rq.index, "business_name"])
            writer.writerow([
                rq.index, name, rq.overall_score,
                round(rq.completeness_score, 1),
                round(rq.validity_score, 1),
                round(rq.freshness_score, 1),
                "; ".join(rq.missing_fields),
                "; ".join(rq.invalid_fields),
                rq.days_since_update if rq.days_since_update is not None else "",
            ])
    print(f"CSV report written to: {output_path}")


# ============================================================
# Sample data generator
# ============================================================

def generate_sample_data() -> pd.DataFrame:
    """Generate a realistic sample business dataset with intentional quality issues."""
    import random
    random.seed(42)

    businesses = [
        ("Lancaster Brewing Company", "302 N Plum St", "Lancaster", "PA", "17602", "(717) 391-6258", "info@lancasterbrewing.com", "www.lancasterbrewing.com", "Restaurant"),
        ("Central Market", "23 N Market St", "Lancaster", "PA", "17603", "717-735-6890", "info@centralmarketlancaster.com", "centralmarketlancaster.com", "Market"),
        ("Strasburg Rail Road", "301 Gap Rd", "Ronks", "PA", "17572", "717-687-7522", "info@strasburgrailroad.com", "https://www.strasburgrailroad.com", "Attraction"),
        ("Kitchen Kettle Village", "3529 Old Philadelphia Pike", "Intercourse", "PA", "17534", "(717) 768-8261", "info@kitchenkettle.com", "www.kitchenkettle.com", "Shopping"),
        ("Fulton Theatre", "12 N Prince St", "Lancaster", "PA", "17603", "717.397.7425", "boxoffice@thefulton.org", "https://thefulton.org", "Entertainment"),
        # Records with quality issues
        ("Lancster Brewing Co", "302 N Plum St", "Lancaster", "PA", "17602", "(717) 391-6258", "info@lancasterbrewing.com", "", "Restaurant"),  # Duplicate (typo in name)
        ("", "45 Main St", "Lititz", "PA", "17543", "7175551234", "", "", "Retail"),  # Missing name, email, website
        ("Good N Plenty Restaurant", "", "", "", "", "717-394-7111", "goodnplenty@email", "www.goodnplenty.com", "Restaurant"),  # Missing address, bad email
        ("Dutch Wonderland", "2249 Lincoln Hwy E", "Lancaster", "XX", "1760", "(717) 291-1888", "info@dutchwonderland.com", "dutchwonderland.com", "Attraction"),  # Bad state, bad zip
        ("Bird-in-Hand Bakery", "542 Gibbons Rd", "Bird In Hand", "PA", "17505", "not-a-phone", "bakery@birdinhand.com", "ftp://invalid", "Bakery"),  # Bad phone, bad URL
        ("Amish Farm and House", "2395 Covered Bridge Dr", "Lancaster", "PA", "17602", "", "", "", "Attraction"),  # Missing phone, email, website
        ("Landis Valley Museum", "2451 Kissel Hill Rd", "Lancaster", "PA", "17601", "(717) 569-0401", "landisvalley@pa.gov", "www.landisvalleymuseum.org", "Museum"),
        ("Rock Lititz", "201 Rock Lititz Blvd", "Lititz", "PA", "17543", "717-626-1800", "info@rocklititz.com", "https://rocklititz.com", "Venue"),
        ("Clipper Magazine Stadium", "650 N Prince St", "Lancaster", "PA", "17603", "717-509-4487", "info@lancasterbarnstormers.com", "www.lancasterbarnstormers.com", "Sports"),
        ("Tanger Outlets", "311 Stanley K Tanger Blvd", "Lancaster", "PA", "17602", "(717) 392-7260", "", "www.tangeroutlet.com/lancaster", "Shopping"),  # Missing email
        ("Sight & Sound Theatres", "300 Hartman Bridge Rd", "Ronks", "PA", "17572", "800-377-1277", "info@sight-sound.com", "https://www.sight-sound.com", "Entertainment"),
        ("Cherry Crest Farm", "150 Cherry Hill Rd", "Ronks", "PA", "17572", "(717) 687-6843", "info@cherrycrestfarm.com", "www.cherrycrestfarm.com", "Attraction"),
        ("Isaac's Deli", "44 N Queen St", "Lancaster", "PA", "17603", "717.394.5544", "feedback@isaacsdeli.com", "isaacsdeli.com", "Restaurant"),
        ("Lititz Springs Park", "", "Lititz", "PA", "17543", "", "", "", "Park"),  # Missing address, phone, email, website
        ("Wolf Sanctuary", "465 Speedwell Forge Rd", "Lititz", "PA", "17543", "717-626-4617", "info@wolfsanctuarypa.com", "https://wolfsanctuarypa.com", "Attraction"),
    ]

    dates = []
    base = datetime(2024, 6, 1)
    for i in range(len(businesses)):
        if i % 5 == 0:
            dates.append("")  # Some missing dates
        elif i % 3 == 0:
            dates.append((base - timedelta(days=random.randint(400, 800))).strftime("%Y-%m-%d"))
        else:
            dates.append((base - timedelta(days=random.randint(10, 200))).strftime("%Y-%m-%d"))

    df = pd.DataFrame(businesses, columns=[
        "business_name", "address", "city", "state", "zip_code",
        "phone", "email", "website", "category",
    ])
    df["last_updated"] = dates[:len(df)]

    print(f"Generated {len(df)} sample business records with intentional quality issues.")
    return df


# ============================================================
# Main
# ============================================================

def main():
    parser = argparse.ArgumentParser(
        description="Data Quality Profiler: Analyze business data for completeness, validity, duplicates, and freshness.",
    )
    parser.add_argument("--csv", help="Path to CSV file (skips interactive prompt)")
    parser.add_argument("--server", help="SQL Server name (skips interactive prompt)")
    parser.add_argument("--database", help="SQL Server database name")
    parser.add_argument("--table", help="SQL Server table or view name")
    parser.add_argument("--user", help="SQL Server username (omit for Windows Auth)")
    parser.add_argument("--output", "-o", help="Output file path (.csv or .json)")
    parser.add_argument("--generate-samples", action="store_true", help="Generate sample data for demo")
    parser.add_argument("--duplicate-threshold", type=float, default=0.85, help="Fuzzy match threshold (0-1, default 0.85)")
    args = parser.parse_args()

    # Load data
    if args.generate_samples:
        df = generate_sample_data()
    elif args.csv:
        if not os.path.isfile(args.csv):
            print(f"Error: File not found: {args.csv}")
            return
        df = pd.read_csv(args.csv, dtype=str, keep_default_na=False)
        print(f"Loaded {len(df)} records from {args.csv}")
    elif args.server and args.database and args.table:
        if not HAS_PYODBC:
            print("Error: pyodbc is not installed. Run: pip install pyodbc")
            return
        if args.user:
            password = getpass.getpass(f"Password for {args.user}: ")
            conn_str = f"DRIVER={{ODBC Driver 17 for SQL Server}};SERVER={args.server};DATABASE={args.database};UID={args.user};PWD={password};"
        else:
            conn_str = f"DRIVER={{ODBC Driver 17 for SQL Server}};SERVER={args.server};DATABASE={args.database};Trusted_Connection=yes;"
        try:
            conn = pyodbc.connect(conn_str, timeout=10)
            df = pd.read_sql(f"SELECT * FROM [{args.table}]", conn, dtype=str).fillna("")
            conn.close()
            print(f"Loaded {len(df)} records from {args.server}/{args.database}/{args.table}")
        except Exception as e:
            print(f"Connection error: {e}")
            return
    else:
        df = connect_interactive()

    if df.empty:
        print("No data to analyze.")
        return

    # Map columns
    mapping = auto_map_columns(df)

    # Only show interactive mapping if not in CLI mode
    if not (args.csv or args.server or args.generate_samples):
        mapping = confirm_mapping(df, mapping)

    df = apply_mapping(df, mapping)

    # Run analysis
    print()
    print("Analyzing data quality...")

    completeness = analyze_completeness(df)
    validity = analyze_validity(df)
    freshness = analyze_freshness(df)

    print("  Detecting duplicates...")
    duplicates = find_duplicates(df, threshold=args.duplicate_threshold)

    print("  Scoring records...")
    record_scores = score_records(df)

    # Output
    print_report(df, completeness, validity, freshness, duplicates, record_scores)

    if args.output:
        ext = os.path.splitext(args.output)[1].lower()
        if ext == ".csv":
            write_csv_report(df, record_scores, args.output)
        elif ext == ".json":
            data = {
                "summary": {
                    "total_records": len(df),
                    "avg_quality_score": round(sum(r.overall_score for r in record_scores) / max(len(record_scores), 1), 1),
                    "duplicate_count": len(duplicates),
                },
                "completeness": completeness,
                "validity": validity,
                "freshness": freshness,
                "duplicates": duplicates[:50],
            }
            with open(args.output, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2)
            print(f"JSON report written to: {args.output}")


if __name__ == "__main__":
    main()
