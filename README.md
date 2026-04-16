# Data Quality Profiler

An interactive Python tool that profiles business data for completeness, validity, duplicates, and freshness. Connects to a SQL Server database or reads from a CSV file, then generates a comprehensive quality report with per-record scoring.

Built from real-world experience integrating CRM, ERP, and member directory data across 200+ client environments.

## What It Does

**Interactive Setup**
- Prompts for data source: CSV file or SQL Server database
- For databases: collects server, database name, and credentials (with option for Windows Authentication)
- For CSV: collects file path
- Auto-detects column mappings or lets you specify them

**Completeness Analysis**
- Scores each record on required field coverage (name, address, phone, email, website)
- Identifies partially complete records (e.g., has city but no zip)
- Aggregates completeness by field and by record

**Validation Checks**
- Email format validation (RFC-compliant regex)
- Phone number format detection and normalization
- ZIP code format validation (5-digit and ZIP+4)
- State abbreviation validation
- Website URL format validation

**Duplicate Detection**
- Fuzzy matching on business name (Levenshtein distance)
- Address similarity scoring
- Phone number normalization before comparison
- Clusters potential duplicates with confidence scores

**Freshness Analysis**
- Staleness detection based on last-updated timestamps
- Age distribution (updated within 30/90/180/365 days)
- Flags records with no update timestamp

**Output**
- Console summary with quality scorecard
- Per-record quality scores (0-100)
- Detailed CSV report with all findings
- JSON output for integration with other tools

## Requirements

```
pip install pandas pyodbc python-Levenshtein
```

## Usage

```bash
# Interactive mode (prompts for source)
python profiler.py

# Direct CSV mode
python profiler.py --csv businesses.csv

# Direct database mode
python profiler.py --server SQLSERVER01 --database ClientDB --table Businesses

# Generate sample data for demo
python profiler.py --generate-samples
```

## Built With

Developed with Claude Code as the primary development environment.
