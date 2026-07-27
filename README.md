<p align="center">
  <h1 align="center">⚡ Network Switch Provisioning Engine</h1>
  <p align="center">
    Automated Day-0 / Day-1 provisioning for enterprise network switches.<br/>
    Push validated, template-driven configurations with built-in safety nets.
  </p>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/python-3.10%2B-blue?style=flat-square&logo=python&logoColor=white" alt="Python 3.10+"/>
  <img src="https://img.shields.io/badge/netmiko-SSH%2FSerial-green?style=flat-square" alt="Netmiko"/>
  <img src="https://img.shields.io/badge/jinja2-templates-orange?style=flat-square" alt="Jinja2"/>
  <img src="https://img.shields.io/badge/pydantic-validation-red?style=flat-square" alt="Pydantic"/>
  <img src="https://img.shields.io/badge/license-MIT-lightgrey?style=flat-square" alt="MIT License"/>
</p>

---

## Overview

A production-grade Python engine that automates the provisioning of Cisco IOS (and extensible to Arista EOS) network switches. It separates **data**, **templates**, and **execution** into clean, testable layers — so you never hand-type a VLAN config at 2 AM again.

```
[ Inventory YAML ]  ──►  [ Jinja2 Templates ]  ──►  [ Execution Engine ]
                                                            │
                                                            ▼
                                                     [ Target Switch ]
                                                            │
                                                            ▼
                                                  [ Health Check & Audit ]
```

### Key Capabilities

| Feature | Description |
|---|---|
| **Template-Driven Configs** | Jinja2 templates for Day-0 (baseline) and Day-1 (operational) provisioning |
| **Pydantic Validation** | Strict schema validation for IPs, subnets, VLANs (1–4094), and hostnames |
| **Secret Management** | Credentials resolved via environment variables, HashiCorp Vault, or interactive prompt — never stored in YAML |
| **Live Config Diffing** | Fetches running-config, normalizes it, and shows a colorized unified diff before any change |
| **Two-Layer Guardrails** | Regex-based lexical checks + `ciscoconfparse2` structural analysis to block destructive commands |
| **Auto-Rollback** | Timed reload safety net (`reload in 5`) with separate-socket health check verification |
| **Pre-Change Backups** | Mandatory running-config snapshot before every push, with retention pruning |
| **Parallel Orchestration** | Multi-device provisioning via `ThreadPoolExecutor` with partial-failure isolation |
| **Mock Mode** | Full end-to-end testing without live hardware |
| **Rich CLI** | Beautiful terminal output with syntax highlighting, diff coloring, progress spinners, and summary tables |

---

## Project Structure

```
N project/
├── inventory/
│   ├── switches.yaml          # Device inventory (hostnames, IPs, VLANs, credential refs)
│   └── schema.py              # Pydantic models & validators
├── secrets/
│   └── .env.example           # Template for credential environment variables
├── templates/
│   ├── base/
│   │   ├── vendor_profile.py  # Vendor abstraction (Cisco IOS, Arista EOS stub)
│   │   └── vendor_base.py.j2  # Shared Jinja2 macros
│   ├── cisco_ios/
│   │   ├── day0.j2            # Day-0 baseline (hostname, SSH, VLANs, mgmt interface)
│   │   └── day1.j2            # Day-1 operational (port assignments, STP, security)
│   └── arista_eos/
│       └── day0.j2            # Arista EOS stub (scaffolded for extension)
├── core/
│   ├── credentials.py         # Secret resolution (env / vault / prompt fallback)
│   ├── loader.py              # YAML loading + Pydantic validation + Jinja2 rendering
│   ├── backup.py              # Pre-change snapshots, retention pruning, restore
│   ├── diff_engine.py         # Config normalization + unified diff + no-op detection
│   ├── guardrails.py          # Layer 1 (regex) + Layer 2 (structural) safety checks
│   ├── execution.py           # Netmiko SSH/Serial engine + mock mode + health check + rollback
│   └── orchestrator.py        # Multi-device parallel execution + partial-failure handling
├── backups/                   # Timestamped running-config snapshots (gitignored)
├── tests/                     # Pytest suite (schema, guardrails, diff, execution, orchestrator)
├── cli.py                     # Typer + Rich CLI entry point
├── requirements.txt           # Python dependencies
├── .env                       # Local credentials (gitignored)
└── .gitignore
```

---

## Quick Start

### 1. Prerequisites

- **Python 3.10+** installed
- Network switches accessible via SSH, or use `--mock` mode for testing

### 2. Install Dependencies

```bash
pip install -r requirements.txt
```

### 3. Configure Credentials

Copy the example file and fill in your credentials:

```bash
cp secrets/.env.example .env
```

Edit `.env`:

```env
SWPROV_CORE_SWITCHES_ADMIN_USER=netadmin
SWPROV_CORE_SWITCHES_ADMIN_PASS=YourSecurePassword!
```

> **Note:** The `.env` file is gitignored and never committed. Credentials are loaded as `SecretStr` — they won't leak into logs, tracebacks, or CLI output.

### 4. Define Your Inventory

Edit `inventory/switches.yaml` to add your switches:

```yaml
switches:
  - hostname: SW-ACCESS-01
    platform: cisco_ios
    management_ip: 192.168.10.50
    subnet_mask: 255.255.255.0
    default_gateway: 192.168.10.1
    domain_name: company.local
    credential_ref: core_switches_admin
    vlan_list:
      - id: 10
        name: DATA
      - id: 20
        name: VOICE
      - id: 99
        name: MANAGEMENT
```

### 5. Run It

```bash
# Preview the rendered configuration + guardrail checks
python cli.py preview --inventory inventory/switches.yaml

# See what would change on the live device (mock mode)
python cli.py diff --inventory inventory/switches.yaml --mock

# Deploy to switches (mock mode — no real hardware needed)
python cli.py deploy --inventory inventory/switches.yaml --mock

# Deploy to REAL switches
python cli.py deploy --inventory inventory/switches.yaml --live
```

---

## CLI Reference

### `preview` — Render & Inspect Configuration

```bash
python cli.py preview --inventory inventory/switches.yaml [--device HOSTNAME] [--day-stage day0|day1]
```

Renders the Jinja2 template with your inventory data and runs all guardrail checks. No connection to any device is made.

### `diff` — Compare Live vs. Target Configuration

```bash
python cli.py diff --inventory inventory/switches.yaml [--device HOSTNAME] [--mock|--live]
```

Fetches the current running-config from the switch (or a mock), normalizes both configs, and shows a colorized unified diff. If configs match, reports "No-Op" and skips the device.

### `deploy` — Push Configuration to Switches

```bash
python cli.py deploy --inventory inventory/switches.yaml [OPTIONS]
```

| Option | Default | Description |
|---|---|---|
| `--mock / --live` | `--mock` | Mock mode for testing, or live Netmiko execution |
| `--device HOSTNAME` | all | Target a single device |
| `--parallel N` | 3 | Number of concurrent worker threads |
| `--sequential` | off | Force one-at-a-time execution |
| `--fail-fast` | off | Stop entire batch on first failure |
| `--day-stage` | `day0` | Provisioning stage: `day0` or `day1` |
| `--secrets-backend` | `env` | Credential source: `env` or `vault` |

**Safety sequence per device:**
1. Pre-change backup saved to `backups/`
2. Guardrails validated (BLOCK violations abort the device)
3. Live diff checked (no-op = skip)
4. Timed reload armed (`reload in 5`)
5. Config pushed via Netmiko
6. **Separate SSH socket** opened for health check (`show ip interface brief` + `show ip ssh`)
7. On success → `write memory` + cancel reload. On failure → auto-revert via reload timer.

### `backup` — On-Demand Config Backup

```bash
python cli.py backup --inventory inventory/switches.yaml [--device HOSTNAME] [--mock|--live]
```

Fetches and saves the running-config to `backups/{hostname}_{timestamp}_manual.cfg`.

### `restore` — Restore from Backup

```bash
python cli.py restore --device HOSTNAME --from backups/FILENAME.cfg [--mock|--live]
```

Pushes a previously saved backup file back to the switch, with the same safety sequence (backup → push → health check).

---

## Safety Mechanisms

### Two-Layer Guardrails

| Layer | Method | Catches |
|---|---|---|
| **Layer 1 — Lexical** | Regex pattern matching | `no ip routing`, cleartext `password` (should be `secret`), `reload now`, `shutdown` on mgmt interface |
| **Layer 2 — Structural** | `ciscoconfparse2` block parsing | `shutdown` inside management VLAN block (regardless of file position), `switchport access vlan X` referencing undefined VLANs |

Violations are classified as **BLOCK** (stops deployment for that device) or **WARN** (displayed but does not stop deployment).

### Auto-Rollback

```
┌─────────────┐     ┌───────────────┐     ┌──────────────────┐     ┌──────────────┐
│ Arm timed   │────►│ Push config   │────►│ New SSH socket   │────►│ Health check │
│ reload in 5 │     │ via Netmiko   │     │ for health check │     │ passed?      │
└─────────────┘     └───────────────┘     └──────────────────┘     └──────┬───────┘
                                                                     YES │    NO
                                                                         ▼     ▼
                                                                   write mem  let timer
                                                                   + cancel   fire →
                                                                   reload     auto revert
```

---

## Adding a New Switch

1. Add the device entry to `inventory/switches.yaml`
2. Ensure the `credential_ref` matches your `.env` variables:
   - If `credential_ref: branch_switches`, then set `SWPROV_BRANCH_SWITCHES_USER` and `SWPROV_BRANCH_SWITCHES_PASS` in `.env`
3. Run `python cli.py preview` to verify the rendered config looks correct
4. Run `python cli.py deploy --device NEW-SWITCH-01 --live`

---

## Multi-Vendor Support

The engine uses a `VendorProfile` abstraction to support multiple platforms. Currently implemented:

| Platform | Status | `platform` value |
|---|---|---|
| Cisco IOS | ✅ Fully implemented | `cisco_ios` |
| Arista EOS | 🔧 Scaffolded (stub template) | `arista_eos` |

To add a new vendor:
1. Create a template directory under `templates/<vendor>/` with `day0.j2` and `day1.j2`
2. Add a `VendorProfile` dataclass in `templates/base/vendor_profile.py`
3. Register it in the `VENDOR_PROFILES` dictionary
4. Add the platform literal to the `SwitchConfig.platform` field in `inventory/schema.py`

---

## Running Tests

```bash
pytest -v
```

```
tests/test_schema.py          — Pydantic validation, SecretStr masking, IP/VLAN bounds
tests/test_guardrails.py      — Regex + structural guardrail rules (BLOCK & WARN)
tests/test_diff_engine.py     — Config normalization, diff output, no-op detection
tests/test_execution_mock.py  — Mock deploy → health check → confirm / rollback
tests/test_orchestrator.py    — Parallel batch execution, partial-failure isolation
```

---

## Tech Stack

| Component | Library | Purpose |
|---|---|---|
| Language | Python 3.10+ | Core development |
| Connection | Netmiko / PySerial | SSH and Serial/Console communication |
| Templating | Jinja2 | Dynamic CLI config generation |
| Validation | Pydantic | Strict input schema enforcement |
| Safety | ciscoconfparse2 | Structural config analysis |
| Secrets | python-dotenv / hvac | Environment & Vault credential loading |
| CLI | Typer + Rich | Terminal UI with syntax highlighting |
| Testing | Pytest | Automated test suite |

---

## License

MIT License — see [LICENSE](LICENSE) for details.
