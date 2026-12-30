# Test stand-ins by kind of system

Options per tier: **in-process** (a library inside the tests), **local process** (a binary or package on the
machine), **container** (needs Docker or Podman). Names are starting points: check each is maintained and fits
the project's language before using it. "Proves" and "does not prove" are what to tell the user.

## Directory: LDAP and Active Directory

- In-process: Python `ldap3` with the `MOCK_SYNC` client strategy; Java UnboundID LDAP SDK
  `InMemoryDirectoryServer`; for other languages look for an in-memory LDAP server in the test ecosystem.
- Local process: GLAuth (single binary, config file of users and groups); OpenLDAP `slapd` from the system
  packages with a config directory under `.af-env/`.
- Real AD protocol (Kerberos, NTLM, AD schema and attributes such as `sAMAccountName`, `memberOf`, nested groups
  with the in-chain matching rule, password policies, LDAPS on 636): a Samba AD domain controller — in a
  container, or provisioned with `samba-tool domain provision` on a Linux host (needs root: a VM or a host the
  user provides). Create users and groups with `samba-tool user add`, `samba-tool group addmembers`.
- Windows-only behaviour (group policy, ADFS, Exchange attributes): a Windows Server evaluation VM the user
  provides; otherwise DECLARED.
- Proves: bind, search filters, attribute mapping, group logic, TLS handling against the fake's certificate.
  An in-memory LDAP does not prove AD-specific behaviour.

## Relational databases

- In-process: SQLite where the project's queries are portable (often they are not: say so).
- Local process: the database server already installed (`initdb -D .af-env/pg && pg_ctl -D .af-env/pg -o
  "-p 54329 -k .af-env/pg" start`; MySQL/MariaDB with `--datadir` under `.af-env/`); embedded-database
  libraries in some ecosystems.
- Container: the official images (`postgres`, `mysql`, `mariadb`) at the version the project targets.
- Proves: migrations, queries, constraints, transactions on that engine and version.

## Cache and key-value

- In-process: `fakeredis` (Python), `ioredis-mock` (Node), or the project's own memory backend.
- Local process: `redis-server --port 6390 --dir .af-env/redis` (or Valkey).
- Container: official `redis` / `valkey` images.

## Mail

- In-process: `aiosmtpd` (`python -m aiosmtpd -n -l 127.0.0.1:1025`) capturing messages; the framework's test
  mail backend.
- Local process or container: Mailpit (SMTP plus a web UI and an API to read what was sent).
- Proves: messages sent, recipients, content, attachments; not deliverability.

## Object storage and cloud APIs

- In-process: `moto` (Python, also `moto_server` as a local endpoint).
- Local process or container: MinIO for S3-compatible storage; LocalStack for wider AWS emulation.
- Proves: the SDK calls and the bucket or object logic; not IAM policies of the real account.

## HTTP APIs of third parties

- From an OpenAPI spec: Prism mock server (`npx @stoplight/prism-cli mock spec.yaml`).
- In-process: the HTTP mocking library the project uses (`msw`, `nock`, `responses`, `respx`, WireMock in JVM
  tests); record real-shaped responses from the vendor's docs, never from production calls.
- Vendor sandboxes (payments, messaging): only with test-mode keys the user provides in `.env.test`.
- Proves: request shapes, error handling, retries; not the vendor's real behaviour or limits.

## Single sign-on (OAuth 2 / OIDC / SAML)

- Local process or container: a mock OIDC provider (e.g. `mock-oauth2-server`), Dex, or Keycloak with a test
  realm, test clients and users.
- Proves: redirects, token validation, claims mapping, logout; not the real tenant's configuration.

## Queues and streams

- Local process or container: RabbitMQ, NATS, Redpanda (Kafka-compatible single binary), or the broker's
  in-memory test mode.

## SSH and SFTP hosts

- Local process: `sshd` on a high port with a host key and an `authorized_keys` generated under `.af-env/ssh/`
  (`/usr/sbin/sshd -D -f .af-env/ssh/sshd_config`), or an SFTP server library in the tests.
- Container: an SSH/SFTP server image with a generated key.
- Proves: connection, authentication by key, file transfer, the commands the app runs.

## Browsers and UIs

- Playwright (or the project's end-to-end tool) against the app running locally; screenshots read back to check
  layout.
