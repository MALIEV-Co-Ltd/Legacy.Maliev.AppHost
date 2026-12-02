# Legacy.Maliev.AppHost

Local-only .NET 11 Aspire orchestration for the MALIEV legacy migration. It models the shared
runtime that will eventually run in the existing GKE cluster, without creating or changing any
cloud resource.

The .NET 11 candidate still requires an owner-qualified cross-platform Aspire bundle
and an approved compatible dependency graph. Runtime verification remains owner-held;
the bundle and graph have not yet been accepted.

## Current topology

- PostgreSQL 18 with all 23 retained legacy database names preserved exactly (Log excluded) and a separate `Auth` database
  for refresh sessions and single-use account-action tokens. Application traffic passes through a
  resource-bounded PgBouncer 1.25.2 container using the same transaction-pool limits as the dormant
  CloudNativePG Pooler; migration and bootstrap jobs keep direct PostgreSQL connections.
- Authenticated Redis 8.4.
- Ephemeral RSA-3072 service-auth key material, independent random `legacy-web` and
  `legacy-intranet` credentials, and a short-lived
  Web data-protection certificate generated for every local run. They are never persisted or read
  from production Secret Manager.
- `Legacy.Maliev.CountryService` wired to PostgreSQL, Redis, auth, health checks, telemetry, and
  resource limits using the same configuration keys as the dormant GitOps manifests.
- `Legacy.Maliev.DocumentService` wired as a stateless JWT-protected QuestPDF workload with health
  checks, Scalar, telemetry, and a 192 MiB managed-heap ceiling. It intentionally has no database,
  Redis, storage, or migration dependency.
- `Legacy.Maliev.AuthService` wired to its isolated PostgreSQL runtime database, separate customer
  and employee identity databases, five total migration jobs, ephemeral signing key, and
  least-privilege `legacy-web` client. Disposable synthetic customer and employee identities prove
  the post-copy PostgreSQL login path locally; they are never sourced from or deployed to production.
- `Legacy.Maliev.CustomerService` wired to its preserved `Customer` PostgreSQL database, migration
  job, Redis cache, JWT trust, and AuthService boundary.
- `Legacy.Maliev.EmployeeService`, `Legacy.Maliev.CatalogService`, and
  `Legacy.Maliev.ProcurementService` wired to their preserved PostgreSQL databases, isolated
  migration jobs, Redis caches, JWT trust, health checks, Scalar, telemetry, and bounded heaps.
  Supplier and purchase-order databases remain separate.
- `Legacy.Maliev.FileService` wired to the preserved `Upload` database and JWT boundary. Local
  verification checks startup and authorization without uploading an object; real upload tests use
  ADC/Workload Identity and the configured ClamAV scanner rather than stored service-account keys.
- `Legacy.Maliev.NotificationService` wired with JWT trust and a development-only placeholder Brevo
  credential. The local verifier never sends email, so it cannot contact the production provider.
- `Legacy.Maliev.CareerService` and `Legacy.Maliev.ContactService` wired to their preserved
  `JobOffers` and `Message` databases, isolated migrations, Redis, JWT trust, health checks, and
  bounded heaps. Career reads stay public; Contact message reads require permission and Web has
  create-only access.
- `Legacy.Maliev.AccountingService` wired as a standalone protected historical-record API over the
  separate `Payment`, `Invoice`, and `Receipt` databases. Its independent ephemeral machine identity
  receives exactly seven wildcard-free permissions for Document, File, Notification, Customer, and
  Employee receipt-orchestration boundaries. It remains disconnected from Web, Intranet, Omise/Opn,
  and every payment-execution workflow.
- `Legacy.Maliev.Web` wired to Auth, Customer, Notification, Country, Career, Contact, Document, Redis, encrypted
  server-side sessions, and the ephemeral `legacy-web` credential. Public account surfaces can be
  exercised locally; reCAPTCHA-protected signup submission remains fail closed without local ADC.
- `Legacy.Maliev.Intranet` wired independently to Auth, Customer, Employee, Catalog, Procurement,
  Order, Document, File, Notification, and Redis. Its short-lived machine JWT has an exact
  wildcard-free permission list, while the browser receives only an opaque HttpOnly employee
  session cookie backed by Redis.
- The local `legacy-web` service identity includes only the CustomerService customer read/update
  and address create/update permissions required by the authenticated Member address page. Web
  derives the customer database ID from the Auth-issued token, stores it in the encrypted
  server-side session, and reloads owned record IDs before writes; the browser cannot select
  another customer or receive the service token.
- Member profile validation additionally grants only company create/update/delete. The Web BFF
  reloads the owned customer and nested company ID before any operation; no company identifier is
  accepted from the browser. Company read is not granted because the customer response already
  contains the owned company projection.
- A fail-closed environment policy that prevents unrelated machine credentials from reaching
  Aspire resources or appearing in the dashboard.

The AppHost is a functional local mirror, not a nested Kubernetes cluster. CloudNativePG
replication, persistent volumes, pod disruption budgets, anti-affinity, network policies,
Workload Identity, External Secrets, ingress, and Argo reconciliation remain Kubernetes/GitOps
concerns. They will be validated separately before the one future deployment to the existing
cluster and `maliev-legacy` namespace.

## Prerequisites

- .NET SDK 11.0.100 (selected by `global.json`); CI also installs SDK 10.0.404.
- Docker Desktop
- `kubectl` (used only with Aspire DCP's generated temporary local kubeconfig)
- Sibling repositories at `B:\maliev-legacy\Legacy.Maliev.AuthService`,
  `B:\maliev-legacy\Legacy.Maliev.CountryService`, `B:\maliev-legacy\Legacy.Maliev.CustomerService`,
  `B:\maliev-legacy\Legacy.Maliev.DocumentService`, `B:\maliev-legacy\Legacy.Maliev.EmployeeService`,
  `B:\maliev-legacy\Legacy.Maliev.CatalogService`, `B:\maliev-legacy\Legacy.Maliev.ProcurementService`,
  `B:\maliev-legacy\Legacy.Maliev.FileService`, `B:\maliev-legacy\Legacy.Maliev.NotificationService`,
  `B:\maliev-legacy\Legacy.Maliev.CareerService`, `B:\maliev-legacy\Legacy.Maliev.ContactService`,
  `B:\maliev-legacy\Legacy.Maliev.AccountingService`, `B:\maliev-legacy\Legacy.Maliev.Web`,
  `B:\maliev-legacy\Legacy.Maliev.Intranet`,
  `B:\maliev-legacy\Legacy.Maliev.ServiceDefaults`, and
  `B:\maliev-legacy\Legacy.Maliev.CompatibilityContracts`.

## Verify locally

From PowerShell:

```powershell
$evidence = Join-Path $PWD 'temp\owner-review\local-stack.json'
$commit = (git rev-parse HEAD).Trim()
.\scripts\verify-local-stack.ps1 -EvidencePath $evidence
.\scripts\test-local-verification-evidence.ps1 -EvidencePath $evidence -ExpectedCommit $commit
```

Run the verifier from a committed, clean AppHost worktree. It fails before the build when
tracked, staged, or untracked source changes are present; the controlled owner-review JSON
path above is ignored so the evidence artifact itself does not invalidate a later rerun.

The verifier also requires a clean, named-branch `Legacy.Maliev.Web` checkout. Set
`$env:MalievWorkspaceRoot` when reviewing isolated sibling worktrees; otherwise it resolves the
normal `B:\maliev-legacy` sibling layout. Legacy Web is assigned disposable port `15088` by default so
the existing `5088` listener is never stopped, reused, or replaced during review. Override it only
with another free local port via `-LegacyWebPort`.

The command builds the solution, creates fresh local-only passwords, starts the Aspire stack,
polls resource health, verifies all nineteen migrations and all sixteen services, proves synthetic
customer and employee PostgreSQL login, confirms the anonymous Country/Web surfaces and protected
service boundaries, renders the seeded Career listing through Web, persists a Contact request with
the create-only Web identity, keeps Accounting frontend-disconnected, validates the exact Intranet
service-token permissions, signs into the
Intranet, exercises Dashboard plus Customer/Employee/Material/Supplier/Order/PurchaseOrder pages,
checks all 23
preserved database names plus the isolated Auth runtime database, proves a real Country query
through PgBouncer, rejects ambient credential
leakage, and removes the local containers in `finally` even when validation fails.

The verifier writes the evidence path at startup and replaces it atomically with a terminal
`passed` or `failed` artifact after cleanup. The artifact records only controlled stage/category
values, the exact AppHost commit, timestamps, completed stages, cleanup disposition, and the
fail-closed local/no-cost constraints. It never retains exception text, credentials, tokens,
cookies, connection strings, provider responses, or temporary runtime paths. Attach the terminal
JSON artifact to AppHost issue #33 and link it from Project #2; an absent, `running`, malformed, or
failed artifact is rejected by the validation script and is not release evidence.

For source-backed SQL Server-to-PostgreSQL shadow parity, prepare the signed v2 receipt described in
[`docs/postgres-migration-evidence.md`](docs/postgres-migration-evidence.md) and run
`scripts/verify-postgres-migration-evidence.ps1` with the complete database inventory,
owner-approved `-RequiredAsOfUtc` cutoff, trusted P-256 public key, and expected key ID. The gate
also requires the raw SHA-256 of an independently owner-approved plan/source/inventory baseline.
It accepts distinct source and target schema hashes only when both are bound to that externally
approved mapping plan and all row/content/foreign-key/sequence reconciliations pass. This is a read-only evidence
gate for databases and cloud systems; its only write is the mandatory local one-time consumption
ledger that rejects run/evidence/lease replay. It never authorizes cutover or writes to GKE/production.

For interactive development, set the three `Parameters__legacy-*` environment variables to
local-only values and run:

```powershell
dotnet run --project .\Legacy.Maliev.AppHost\Legacy.Maliev.AppHost.csproj --launch-profile http
```

The dashboard is served at `http://localhost:15888`. Do not reuse production credentials for
local parameters.

### Exact migrated PostgreSQL snapshot review

For a local review that exercises the migrated production-shaped data instead of the synthetic
seed rows, use the guarded persistent review launcher:

```powershell
dotnet build .\Legacy.Maliev.AppHost\Legacy.Maliev.AppHost.csproj -c Release --nologo
.\scripts\start-local-review-aspire.ps1 `
  -SnapshotDirectory 'C:\Users\<you>\AppData\Local\MALIEV\legacy-postgres-snapshots\gke-<timestamp>' `
  -SnapshotEncryptionKeyFile 'C:\Users\<you>\AppData\Local\MALIEV\keys\snapshot.key' `
  -SnapshotId '<exact-migration-run-id>'
```

The review launcher has no empty-database or local-fixture fallback. It validates and authenticates
the exact snapshot before starting Aspire, always sets `LEGACY_LOCAL_FIXTURES=false`, and exits
without creating a host process when the snapshot, manifest, snapshot id, encryption key, or
exact-23 preflight is missing or invalid. This keeps credential and migration verification tied to
the production-derived shadow copy rather than `local.employee@maliev.test`.

The snapshot directory must contain the authenticated schema-version-2 manifest and all 23 encrypted
`*.dump.aes256` archives produced by the read-only PostgreSQL export from `legacy-postgres-main`.
Each migration runner loads the 32-byte base64 root key from the external file reference, derives
domain-separated encryption and manifest-authentication keys with HKDF-SHA256, authenticates the
canonical exact-23 manifest, and rejects a stale snapshot id before using any entry. It opens each
ciphertext once as an owner-only non-link file, hashes and decrypts that same handle, validates the
plaintext length and SHA-256,
then restores it with `pg_restore --clean --if-exists --single-transaction`. Verified plaintext is
deleted on success, failure, or cancellation. Keep the key file outside Git and the snapshot
directory; never pass key bytes in an argument, environment variable, manifest, or log.

The five preserved stores without an extracted service migration runner (ContactRequest,
Currency, both data-protection-key databases, and LocationData) are restored by
dedicated snapshot resources as well. The Auth refresh
session database remains local-only and is migrated normally, so local sign-in state cannot write
to GKE.

This mode is deliberately local and fail-closed: it never calls `kubectl` or an application/data
production endpoint. It may read the consolidated `maliev-legacy-secrets` bundle through the
owner's active `gcloud` session solely to project the Maps browser key in memory; the value is never
printed or written. The source archives remain outside Git. The restored identity hashes are
the migrated hashes, so an owner may test an existing credential against the local Intranet BFF
without the launcher logging or transmitting the password. Treat the snapshot directory as
sensitive production-derived data and do not copy it into a repository or share it.

Synthetic `@maliev.test` identities are excluded by default so this review remains an exact copy.
They may be added only for a deliberately isolated fixture test by passing
`-IncludeLocalFixtures`; never use that switch for owner parity review.

The dashboard URL and dynamic Web/Intranet endpoints are printed by Aspire. Use the `/web/liveness`,
`/web/readiness`, `/intranet-bff/liveness`, `/intranet-bff/readiness`, `/auth/liveness`, and
`/auth/readiness` endpoints for the health gate. This mode does not change GKE or the current
production workload.

### PostgreSQL connection boundary

The local resource `legacy-postgres-pooler-rw` mirrors the prepared CloudNativePG Pooler name and
uses transaction pooling with `default_pool_size=3`, `max_client_conn=200`, `min_pool_size=0`,
`reserve_pool_size=1`, and `server_idle_timeout=60`. Retained APIs receive pooled connection strings;
each Npgsql client pool is capped at ten connections so the nineteen application connection strings
cannot exceed the pooler's 200-client ceiling in aggregate. All nineteen migration connection strings
still reference the direct disposable PostgreSQL resource.
The verifier executes `select current_database()` through PgBouncer after the service workflows.
This local topology does not apply the dormant manifests or change GKE.

Run the disposable direct/session/transaction comparison with:

```powershell
.\scripts\benchmark-postgres-pooling.ps1
```

The script rotates target order across three rounds, attributes PostgreSQL backends to the target
container address, validates transaction-scoped operations, measures pooler restart recovery, writes
machine-readable output under the ignored `temp` directory, and always removes its containers and
network. See [the recorded local baseline](docs/postgres-pooling-baseline.md) for results, the observed
20-client saturation boundary, and the remaining CloudNativePG validation gates.

### Redis protocol compatibility

The local Redis resource is Redis 8.4 with password authentication. AppHost explicitly appends
`protocol=resp3` to every retained API, Intranet compatibility host, and Intranet BFF connection.
`Legacy.Maliev.Web` receives the same discovery connection but deliberately overrides it to RESP2 in
its own startup configuration until the owner approves that separate compatibility cutover.

Run the focused authenticated protocol, shared-cache, Lua lease, encrypted session, and data-protection
key-reload suite with:

```powershell
dotnet test .\Legacy.Maliev.AppHost.Tests\Legacy.Maliev.AppHost.Tests.csproj `
  -c Release `
  --filter FullyQualifiedName~RedisResp3CompatibilityTests
```

The suite uses a disposable password-protected `redis:8.4-alpine` Testcontainer. It does not connect to,
modify, publish, or deploy anything in GKE.

## Zero-cost boundary

This repository contains no deployment workflow, cloud identity permission, `gcloud` operation,
Argo synchronization, or cluster mutation. Nothing here creates a node pool, Cloud SQL instance,
load balancer, disk, or any other billable Google Cloud resource.

## Owner review release gate

Use the [fail-closed owner review checklist](docs/owner-review-checklist.md) before any production
release decision. Its machine-readable evidence package freezes completed migration evidence and
keeps Instant Quotation, FileService, Google malware/measurement/search, CloudNativePG capacity and
recovery, rollback, and explicit owner approval as unresolved gates. Cutover remains 0% until every
gate has direct evidence and the owner records approval in AppHost issue #33.

## Deterministic Legacy Web Aspire review

Start Legacy Web through the guarded script so Aspire builds an exact clean source checkout, records the
repository, branch, and commit in the dashboard environment and Web response headers, restores the latest
validated migrated snapshot for existing employee credentials, and refuses to reuse an occupied port. The
launcher fails closed when no snapshot containing `manifest.json` exists under
`%LOCALAPPDATA%\MALIEV\legacy-postgres-snapshots`; use `-SnapshotDirectory` to select another approved
snapshot explicitly. Before reporting preflight success it uses the production snapshot reader to authenticate
the v2 manifest, exact-23 inventory, snapshot ID, and MAC with the external key file, then immediately zeroes
the loaded key bytes. It never enables synthetic identities in this owner-review path. For a non-disruptive
replacement review while the existing listener remains on `5088`, use:

```powershell
.\scripts\start-current-web.ps1 `
  -WebRepositoryRoot B:\maliev-legacy\Legacy.Maliev.Web\.worktrees\issue-154-build-identity `
  -SnapshotDirectory 'C:\Users\<you>\AppData\Local\MALIEV\legacy-postgres-snapshots\<exact-migration-run-id>' `
  -SnapshotEncryptionKeyFile 'C:\Users\<you>\AppData\Local\MALIEV\keys\snapshot.key' `
  -SnapshotId '<exact-migration-run-id>' `
  -WebPort 5188
```

Verify `/web/liveness`, `/web/readiness`, `/web/build-identity`, `/about?culture=en`,
`/about?culture=th`, and `/InstantQuotation/3D-Printing` against the Aspire Web resource URL. The identity
response and `X-Maliev-Build-Commit` header must equal the exact commit printed before startup.

For the owner-coordinated `5088` cutover, first compile and inspect the current owner without changing it:

```powershell
.\scripts\start-current-web.ps1 `
  -WebRepositoryRoot B:\maliev-legacy\Legacy.Maliev.Web `
  -SnapshotDirectory 'C:\Users\<you>\AppData\Local\MALIEV\legacy-postgres-snapshots\<exact-migration-run-id>' `
  -SnapshotEncryptionKeyFile 'C:\Users\<you>\AppData\Local\MALIEV\keys\snapshot.key' `
  -SnapshotId '<exact-migration-run-id>' `
  -WebPort 5088 `
  -PreflightOnly
```

If the port is occupied, the script reports PID, parent PID, executable, command line, and creation time only
after the replacement has compiled. It does not terminate the process. Once the owner has coordinated the
handoff and the port is free, rerun without `-PreflightOnly`. Production and GKE are not changed by this flow.
