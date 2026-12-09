# Applying the Phase 1 control-plane migration

## Prerequisites

- PowerShell 7 or Windows PowerShell 5.1.
- PostgreSQL client tools (`psql`) available on `PATH`.
- A PostgreSQL connection URI with a role allowed to create the `sti_control` schema, tables, functions, triggers, indexes, and grants.

Set `DATABASE_URL` in the process environment or in the ignored root `.env` file. The script reads only that key; it does not execute or dot-source `.env`. Use a URI of this form and percent-encode reserved characters in username/password:

```text
postgresql://postgres:<database-password>@<db-host>:5432/postgres?sslmode=require
```

Do not pass a Supabase API key as `DATABASE_URL`; this must be the PostgreSQL connection URI.

## Run

From the repository root:

```powershell
.\scripts\apply-phase1-migration.ps1
```

The script prints the database name and host, checks that `sti_control` does not already exist, then asks you to type `APPLY`. To skip the interactive prompt after reviewing the target:

```powershell
.\scripts\apply-phase1-migration.ps1 -Yes
```

The direct `psql` script is intentionally one-shot and does not maintain Supabase CLI migration history. It refuses to run when the `sti_control` schema already exists. Use Supabase CLI migration tracking instead if/when this repository is initialized for that workflow. The down script in `rollback/` drops the schema and all its data; use it only on an empty/local environment.
