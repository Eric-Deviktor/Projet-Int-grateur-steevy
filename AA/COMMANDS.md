# AgriSmart AA — Command Reference

Complete list of all available CLI commands, their flags, and behaviour.
Commands marked **[BULK]** operate on multiple items at once and require confirmation before executing.

---

## Table of Contents

1. [Setup & Diagnostics](#1-setup--diagnostics)
2. [Actuators](#2-actuators)
3. [Sensors](#3-sensors)
4. [Alerts](#4-alerts)
5. [Thresholds](#5-thresholds)
6. [Users](#6-users)
7. [Exports](#7-exports)
8. [Scripts](#8-scripts)
9. [Universal Flags](#9-universal-flags)
10. [Batch Script File Format](#10-batch-script-file-format)

---

## 1. Setup & Diagnostics

### `agrismart config`
Interactive wizard that sets your server URL, email, and password.
Writes the credentials to `AA/.env`. Tests the connection before saving.
Run this once on first install, or any time your credentials change.

**No flags.**

---

### `agrismart ping`
Checks whether the backend server is reachable and measures the response time.
Displays a clear error message if the server is down or the URL is wrong.

**No flags.**

**Example output:**
```
OK — Server reachable at http://192.168.1.114:8000  (42 ms)
```

---

### `agrismart version`
Displays the CLI version, the configured server URL, and the logged-in email.

**No flags.**

**Example output:**
```
AgriSmart AA — CLI v1.0.0
Server : http://192.168.1.114:8000
User   : admin_cli@gmail.com
```

---

## 2. Actuators

### `agrismart actuator list`
Lists all actuators with their ID, name, type, and current status (ON / OFF).

| Flag | Description |
|------|-------------|
| `--json` | Output the result as JSON instead of a table |

---

### `agrismart actuator turn-on --id <uuid>`
Turns on a single actuator identified by its UUID.
The action is recorded in the database with `source = cli`.

| Flag | Required | Description |
|------|----------|-------------|
| `--id <uuid>` | Yes | UUID of the actuator to turn on |
| `--notes "text"` | No | Optional note recorded with the action |
| `--dry-run` | No | Preview what would happen without making any change |

**Example:**
```
agrismart actuator turn-on --id a1b2c3d4-... --notes "Irrigation cycle start"
```

---

### `agrismart actuator turn-on --all` **[BULK]**
Turns on all actuators, or all actuators of a specific type.
Asks for confirmation before executing. Use `--yes` to skip.

| Flag | Required | Description |
|------|----------|-------------|
| `--all` | Yes | Target all actuators |
| `--type <type>` | No | Restrict to one type: `pump`, `ventilation`, or `lighting` |
| `--notes "text"` | No | Note recorded with every action |
| `--dry-run` | No | Preview which actuators would be affected, without executing |
| `--yes` / `-y` | No | Skip the confirmation prompt |

**Examples:**
```
agrismart actuator turn-on --all
agrismart actuator turn-on --all --type pump
agrismart actuator turn-on --all --type lighting --dry-run
agrismart actuator turn-on --all --yes
```

---

### `agrismart actuator turn-off --id <uuid>`
Turns off a single actuator.

| Flag | Required | Description |
|------|----------|-------------|
| `--id <uuid>` | Yes | UUID of the actuator to turn off |
| `--notes "text"` | No | Optional note |
| `--dry-run` | No | Preview without executing |

---

### `agrismart actuator turn-off --all` **[BULK]**
Turns off all actuators, or all actuators of a specific type.

| Flag | Required | Description |
|------|----------|-------------|
| `--all` | Yes | Target all actuators |
| `--type <type>` | No | `pump`, `ventilation`, or `lighting` |
| `--notes "text"` | No | Note recorded with every action |
| `--dry-run` | No | Preview without executing |
| `--yes` / `-y` | No | Skip confirmation |

**Examples:**
```
agrismart actuator turn-off --all
agrismart actuator turn-off --all --type ventilation --yes
agrismart actuator turn-off --all --dry-run
```

---

## 3. Sensors

### `agrismart sensor list`
Lists all sensors with their ID, name, type, unit, and active state.

| Flag | Description |
|------|-------------|
| `--json` | Output as JSON |

---

### `agrismart sensor latest --type <type>`
Shows the most recent reading for the specified sensor type.

| Flag | Required | Description |
|------|----------|-------------|
| `--type <type>` | Yes | One of: `humidity`, `air_humidity`, `temperature`, `co2`, `luminosity`, `water_level` |
| `--json` | No | Output as JSON |

**Example:**
```
agrismart sensor latest --type temperature
agrismart sensor latest --type co2 --json
```

---

### `agrismart sensor history --type <type>`
Shows the reading history for a sensor type, with optional date and row filters.

| Flag | Required | Description |
|------|----------|-------------|
| `--type <type>` | Yes | Sensor type (see values above) |
| `--from YYYY-MM-DD` | No | Start date filter |
| `--to YYYY-MM-DD` | No | End date filter |
| `--limit N` | No | Maximum number of rows to display |
| `--json` | No | Output as JSON |

**Examples:**
```
agrismart sensor history --type humidity
agrismart sensor history --type co2 --from 2025-01-01 --to 2025-01-31
agrismart sensor history --type water_level --limit 50 --json
```

---

## 4. Alerts

### `agrismart alert list`
Lists alerts with optional filters on severity and date range.

| Flag | Required | Description |
|------|----------|-------------|
| `--severity <level>` | No | Filter by `high`, `medium`, or `low` |
| `--from YYYY-MM-DD` | No | Start date filter |
| `--to YYYY-MM-DD` | No | End date filter |
| `--json` | No | Output as JSON |

**Examples:**
```
agrismart alert list
agrismart alert list --severity high
agrismart alert list --severity medium --from 2025-01-01
agrismart alert list --json
```

---

### `agrismart alert ack --id <uuid>`
Acknowledges a single alert by its UUID.

| Flag | Required | Description |
|------|----------|-------------|
| `--id <uuid>` | Yes | UUID of the alert to acknowledge |
| `--dry-run` | No | Preview without executing |

---

### `agrismart alert ack --all` **[BULK]**
Acknowledges all unacknowledged alerts, optionally filtered by severity.
Asks for confirmation before executing.

| Flag | Required | Description |
|------|----------|-------------|
| `--all` | Yes | Target all unacknowledged alerts |
| `--severity <level>` | No | Restrict to `high`, `medium`, or `low` |
| `--dry-run` | No | Preview which alerts would be acknowledged |
| `--yes` / `-y` | No | Skip confirmation |

**Examples:**
```
agrismart alert ack --all
agrismart alert ack --all --severity high
agrismart alert ack --all --severity high --dry-run
agrismart alert ack --all --yes
```

---

## 5. Thresholds

### `agrismart threshold list`
Lists all configured alert thresholds (min and max per sensor type).

| Flag | Description |
|------|-------------|
| `--json` | Output as JSON |

---

### `agrismart threshold update --type <type>`
Updates the min and/or max threshold for one sensor type.

| Flag | Required | Description |
|------|----------|-------------|
| `--type <type>` | Yes | Sensor type to update |
| `--min <value>` | No* | New minimum value |
| `--max <value>` | No* | New maximum value |

*At least one of `--min` or `--max` must be provided.

**Examples:**
```
agrismart threshold update --type temperature --min 15 --max 35
agrismart threshold update --type co2 --max 1000
agrismart threshold update --type water_level --min 20
```

---

### `agrismart threshold update --all` **[BULK]**
Applies the same min/max bounds to all sensor types at once.
Asks for confirmation before executing.

| Flag | Required | Description |
|------|----------|-------------|
| `--all` | Yes | Target all sensor types |
| `--min <value>` | No* | New minimum for all sensors |
| `--max <value>` | No* | New maximum for all sensors |
| `--dry-run` | No | Preview without executing |
| `--yes` / `-y` | No | Skip confirmation |

**Example:**
```
agrismart threshold update --all --min 10 --max 90 --dry-run
agrismart threshold update --all --min 10 --max 90 --yes
```

---

## 6. Users

### `agrismart user list`
Lists all user accounts with ID, username, email, role, and active state.

| Flag | Description |
|------|-------------|
| `--json` | Output as JSON |

---

### `agrismart user create`
Creates a new user account. Password is prompted securely if not provided via flag.

| Flag | Required | Description |
|------|----------|-------------|
| `--email <email>` | Yes | Email address (used to log in) |
| `--username <name>` | No | Username — defaults to the part before `@` in the email |
| `--password <pwd>` | No | Password — prompted securely if omitted |
| `--role <role>` | No | `admin` or `viewer` (default: `viewer`) |
| `--language <lang>` | No | `fr` or `en` (default: `fr`) |

**Examples:**
```
agrismart user create --email john@farm.com
agrismart user create --email john@farm.com --role admin --language en
```

---

### `agrismart user deactivate --id <uuid>`
Deactivates a user account. The user can no longer log in but their data is kept.

| Flag | Required | Description |
|------|----------|-------------|
| `--id <uuid>` | Yes | UUID of the user to deactivate |
| `--yes` / `-y` | No | Skip confirmation |

---

### `agrismart user activate --id <uuid>`
Re-activates a previously deactivated user account.

| Flag | Required | Description |
|------|----------|-------------|
| `--id <uuid>` | Yes | UUID of the user to activate |
| `--yes` / `-y` | No | Skip confirmation |

---

### `agrismart user reset-password --id <uuid>`
Resets the password for a user. New password is prompted securely if not provided.

| Flag | Required | Description |
|------|----------|-------------|
| `--id <uuid>` | Yes | UUID of the user |
| `--password <pwd>` | No | New password — prompted securely if omitted |
| `--yes` / `-y` | No | Skip confirmation |

---

## 7. Exports

### `agrismart export list`
Lists all previously generated CSV exports.

| Flag | Description |
|------|-------------|
| `--json` | Output as JSON |

---

### `agrismart export generate`
Generates a CSV export for readings, actions, or alerts.
If `--save` is omitted, the CSV content is printed to the terminal.

| Flag | Required | Description |
|------|----------|-------------|
| `--type <type>` | Yes | `readings`, `actions`, or `alerts` |
| `--from YYYY-MM-DD` | No | Start date filter |
| `--to YYYY-MM-DD` | No | End date filter |
| `--save <path>` | No | File path to save the CSV (e.g. `./exports/out.csv`) |

**Examples:**
```
agrismart export generate --type readings
agrismart export generate --type alerts --from 2025-01-01 --save ./alerts.csv
agrismart export generate --type actions --from 2025-01-01 --to 2025-01-31 --save ./jan-actions.csv
```

---

## 8. Scripts

### `agrismart scripts list`
Lists all `.txt` script files in the `AA/scripts/` folder, with their line count.

**No flags.**

---

### `agrismart scripts init`
Creates all five default script templates in `AA/scripts/` if they do not already exist.

| Default script | Purpose |
|----------------|---------|
| `morning.txt` | Turn on lighting, check all sensors, list high alerts |
| `evening.txt` | Turn off lighting, acknowledge low/medium alerts, export readings |
| `emergency.txt` | Turn off ALL actuators, acknowledge all critical alerts |
| `weekly-report.txt` | Generate CSV exports for the past 7 days |
| `irrigation.txt` | Turn on pumps, check water level, turn off pumps |

**No flags.**

---

### `agrismart scripts show <name>`
Prints the content of a script file to the terminal.
If the script does not exist, it is created from its default template first.

| Argument | Required | Description |
|----------|----------|-------------|
| `<name>` | Yes | Script name with or without `.txt` |

**Example:**
```
agrismart scripts show morning
agrismart scripts show emergency.txt
```

---

### `agrismart scripts edit <name>`
Opens a script file in your default text editor (Notepad on Windows).
If the script does not exist, it is created from its default template first.

| Argument | Required | Description |
|----------|----------|-------------|
| `<name>` | Yes | Script name with or without `.txt` |

**Example:**
```
agrismart scripts edit morning
agrismart scripts edit my-custom-routine
```

---

### `agrismart run <name>`
Executes a batch script file line by line.
If the named script does not exist, it is **created automatically** from its default
template (if a matching default exists) or as a blank template, then executed.
Each command in the file is logged to `script_logs` individually.

| Argument / Flag | Required | Description |
|-----------------|----------|-------------|
| `<name>` | Yes | Script name or path (with or without `.txt`) |
| `--yes` / `-y` | No | Auto-confirm all prompts inside the script |

**Examples:**
```
agrismart run morning
agrismart run emergency --yes
agrismart run C:\Users\me\custom.txt
```

---

## 9. Universal Flags

These flags are available on **every command that displays data**:

| Flag | Description |
|------|-------------|
| `--json` | Output the result as JSON (useful for scripting and piping to other tools) |

These flags are available on **every command that modifies data in bulk**:

| Flag | Description |
|------|-------------|
| `--dry-run` | Preview exactly what would happen without making any changes |
| `--yes` / `-y` | Skip the confirmation prompt and execute immediately |

---

## 10. Batch Script File Format

Script files are plain `.txt` files stored in `AA/scripts/`.
Each line is one command, written **without** the `agrismart` prefix.

```
# Lines starting with # are comments and are ignored.
# Blank lines are also ignored.

actuator turn-off --all --yes
alert ack --all --severity high --yes
sensor latest --type temperature
export generate --type readings --save ./exports/today.csv
```

Run with:
```
agrismart run my-script
```

Run and skip all confirmation prompts automatically:
```
agrismart run my-script --yes
```

---

## Quick Reference Table

| Command | Bulk? | Confirmation? | Dry-run? | JSON? |
|---------|-------|---------------|----------|-------|
| `actuator list` | — | — | — | Yes |
| `actuator turn-on --id` | No | No | Yes | — |
| `actuator turn-on --all` | **Yes** | **Yes** | **Yes** | — |
| `actuator turn-off --id` | No | No | Yes | — |
| `actuator turn-off --all` | **Yes** | **Yes** | **Yes** | — |
| `sensor list` | — | — | — | Yes |
| `sensor latest` | — | — | — | Yes |
| `sensor history` | — | — | — | Yes |
| `alert list` | — | — | — | Yes |
| `alert ack --id` | No | No | Yes | — |
| `alert ack --all` | **Yes** | **Yes** | **Yes** | — |
| `threshold list` | — | — | — | Yes |
| `threshold update --type` | No | No | — | — |
| `threshold update --all` | **Yes** | **Yes** | **Yes** | — |
| `user list` | — | — | — | Yes |
| `user create` | No | No | — | — |
| `user deactivate` | No | **Yes** | — | — |
| `user activate` | No | **Yes** | — | — |
| `user reset-password` | No | **Yes** | — | — |
| `export list` | — | — | — | Yes |
| `export generate` | — | — | — | — |
| `scripts list` | — | — | — | — |
| `scripts init` | — | — | — | — |
| `scripts show` | — | — | — | — |
| `scripts edit` | — | — | — | — |
| `run <script>` | — | Per command | — | — |

---

*AgriSmart AA — Documentation Technique — UCAC-ICAM 2025*
