#!/bin/bash
set -e

# ==============================================================
# CONFIGURATION
# ==============================================================

PG_SUPERUSER="postgres"
PG_HOST="localhost"
PG_PORT="5432"
DB_NAME="agriculture_intelligente"
MIGRATION_USER="postgres"
MIGRATION_PASS="steevy"

# 🔥 CRITICAL FIX: export password globally
export PGPASSWORD="$MIGRATION_PASS"

# Colors
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m'

# ==============================================================
# HELPERS
# ==============================================================

log_info()    { echo -e "${YELLOW}[INFO]${NC}  $1"; }
log_success() { echo -e "${GREEN}[OK]${NC}    $1"; }
log_error()   { echo -e "${RED}[ERROR]${NC} $1"; exit 1; }

run_psql() {
    local file=$1
    local user=$2

    log_info "Running $file as $user..."

    psql \
        -U "$user" \
        -h "$PG_HOST" \
        -p "$PG_PORT" \
        -d "$DB_NAME" \
        -f "$file" \
        || log_error "Failed on $file"

    log_success "$file completed."
}

# ==============================================================
# PRE-FLIGHT
# ==============================================================

log_info "Checking psql availability..."
command -v psql &>/dev/null || log_error "psql not found."
log_success "psql found."

log_info "Checking SQL files..."
for f in \
    00_create_database.sql \
    00_reset.sql \
    01_extensions.sql \
    02_enums.sql \
    03_tables.sql \
    04_indexes.sql \
    05_views.sql \
    06_triggers.sql \
    07_sample_data.sql \
    08_permissions.sql \
    09_zones.sql \
    10_refill_pump.sql; do
    [ -f "$f" ] || log_error "Missing file: $f"
done
log_success "All SQL files found."

# ==============================================================
# STEP 1 — CREATE DATABASE
# ==============================================================

echo ""
log_info "====== STEP 1: Creating database ======"
run_psql "00_create_database.sql" "$PG_SUPERUSER"

# ==============================================================
# STEP 2 — RESET
# ==============================================================

echo ""
log_info "====== STEP 2: Reset ======"
run_psql "00_reset.sql" "$MIGRATION_USER"

# ==============================================================
# STEP 3 — EXTENSIONS
# ==============================================================

echo ""
log_info "====== STEP 3: Extensions ======"
run_psql "01_extensions.sql" "$MIGRATION_USER"

# ==============================================================
# STEP 4 — ENUMS
# ==============================================================

echo ""
log_info "====== STEP 4: Enums ======"
run_psql "02_enums.sql" "$MIGRATION_USER"

# ==============================================================
# STEP 5 — TABLES
# ==============================================================

echo ""
log_info "====== STEP 5: Tables ======"
run_psql "03_tables.sql" "$MIGRATION_USER"

# ==============================================================
# STEP 6 — INDEXES
# ==============================================================

echo ""
log_info "====== STEP 6: Indexes ======"
run_psql "04_indexes.sql" "$MIGRATION_USER"

# ==============================================================
# STEP 7 — VIEWS
# ==============================================================

echo ""
log_info "====== STEP 7: Views ======"
run_psql "05_views.sql" "$MIGRATION_USER"

# ==============================================================
# STEP 8 — TRIGGERS
# ==============================================================

echo ""
log_info "====== STEP 8: Triggers ======"
run_psql "06_triggers.sql" "$MIGRATION_USER"

# ==============================================================
# STEP 9 — SAMPLE DATA
# ==============================================================

echo ""
log_info "====== STEP 9: Sample Data ======"

read -p "Insert sample data? [y/N]: " confirm
if [[ "$confirm" =~ ^[Yy]$ ]]; then
    run_psql "07_sample_data.sql" "$MIGRATION_USER"
else
    log_info "Skipped sample data."
fi

# ==============================================================
# STEP 10 — PERMISSIONS
# ==============================================================

echo ""
log_info "====== STEP 10: Permissions ======"
run_psql "08_permissions.sql" "$PG_SUPERUSER"

# ==============================================================
# STEP 11 — ZONES (MULTI-ZONE SUPPORT)
# ==============================================================

echo ""
log_info "====== STEP 11: Zones ======"
run_psql "09_zones.sql" "$MIGRATION_USER"

# ==============================================================
# STEP 12 — REFILL PUMP (DISTINCT PUMP TYPES)
# ==============================================================

echo ""
log_info "====== STEP 12: Refill Pump (Supply vs Refill) ======"
run_psql "10_refill_pump.sql" "$MIGRATION_USER"

# ==============================================================
# DONE
# ==============================================================

echo ""
echo -e "${GREEN}============================================${NC}"
echo -e "${GREEN}  Database setup completed successfully!   ${NC}"
echo -e "${GREEN}============================================${NC}"
echo ""
echo "Database : $DB_NAME"
echo "User     : agri_app"
echo "Host     : $PG_HOST:$PG_PORT"
echo ""