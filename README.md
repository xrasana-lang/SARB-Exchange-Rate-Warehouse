# Macro-Economic & SARB Exchange Rate Warehouse

A data engineering project that ingests South African macro-economic data
(USD/ZAR exchange rates, prime lending rate, CPI) from the South African
Reserve Bank into a PostgreSQL warehouse.

## Goals
- Incremental ingestion
- Idempotent loads (safe to re-run)
- Data quality testing
- Historical tracking of revised values (SCD Type 2)

## Status
Work in progress.
