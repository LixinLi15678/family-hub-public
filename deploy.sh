#!/bin/bash
# ============================================
# Family Hub - self-hosted deployment script
# ============================================

APP_VERSION="2.10.4"

set -e  # Exit immediately on error

# Color definitions
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# Argument parsing
UPDATE_MODE=false
TEST_MODE=false
GIT_BRANCH="main"
SERVER_IP="${DEPLOY_HOST:-192.168.0.195}"

while [[ $# -gt 0 ]]; do
    case "$1" in
        --update|-u)
            UPDATE_MODE=true
            ;;
        --test|-t)
            UPDATE_MODE=true    # Test mode runs the update flow by default
            TEST_MODE=true
            ;;
        --branch|-b)
            shift
            GIT_BRANCH="${1:-main}"
            ;;
        --host)
            shift
            SERVER_IP="${1:-192.168.0.195}"
            ;;
        *)
            echo -e "${YELLOW}⚠️  Unknown argument: $1${NC}"
            echo "Usage: ./deploy.sh [--update|-u] [--test|-t] [--branch|-b <name>] [--host <ip-or-host>]"
            exit 1
            ;;
    esac
    shift
done

echo ""
echo -e "${BLUE}╔══════════════════════════════════════════╗${NC}"
if [ "$UPDATE_MODE" = true ]; then
    if [ "$TEST_MODE" = true ]; then
        echo -e "${BLUE}║     🧪 Family Hub test deployment script        ║${NC}"
    else
        echo -e "${BLUE}║     🔄 Family Hub update deployment script          ║${NC}"
    fi
else
    echo -e "${BLUE}║     🏠 Family Hub deployment script               ║${NC}"
fi
echo -e "${BLUE}╚══════════════════════════════════════════╝${NC}"
echo -e "${BLUE}Version: v${APP_VERSION}${NC}"
echo ""

# ============================================
# Check dependencies
# ============================================
echo -e "${YELLOW}[1/7] Checking dependencies...${NC}"

if ! command -v docker &> /dev/null; then
    echo -e "${RED}❌ Docker is not installed!${NC}"
    echo "Please install Docker Desktop first: https://www.docker.com/products/docker-desktop/"
    exit 1
fi

if ! command -v npm &> /dev/null; then
    echo -e "${RED}❌ Node.js is not installed!${NC}"
    echo "Please install Node.js first: https://nodejs.org/"
    exit 1
fi

echo -e "${GREEN}✅ Dependency check passed${NC}"

# ============================================
# Get server IP
# ============================================
echo ""
echo -e "${YELLOW}[2/7] Get server IP...${NC}"

# Default to the fixed LAN address used for this self-hosted deployment.
# Override with DEPLOY_HOST=... or ./deploy.sh --host ... when the server IP changes.
if [ -z "${SERVER_IP}" ]; then
    SERVER_IP="192.168.0.195"
fi

echo -e "${GREEN}✅ Server IP: ${SERVER_IP}${NC}"

# ============================================
# Back up database in update mode
# ============================================
if [ "$UPDATE_MODE" = true ]; then
    echo ""
    echo -e "${YELLOW}[3/7] Backing up database...${NC}"
    
    # Check whether services are running
    if docker-compose -f docker-compose.prod.yml ps | grep -q "Up"; then
        BACKUP_FILE="backup_$(date +%Y%m%d_%H%M%S).sql"
        mkdir -p backups
        
        if docker-compose -f docker-compose.prod.yml exec -T db pg_isready -U postgres > /dev/null 2>&1; then
            docker-compose -f docker-compose.prod.yml exec -T db \
                pg_dump -U postgres family_hub > "backups/${BACKUP_FILE}" 2>/dev/null || true
            
            if [ -f "backups/${BACKUP_FILE}" ] && [ -s "backups/${BACKUP_FILE}" ]; then
                echo -e "${GREEN}✅ Database backed up: backups/${BACKUP_FILE}${NC}"

                # Clean old backups and keep the latest 10
                BACKUP_KEEP=10
                if compgen -G "backups/backup_*.sql" > /dev/null; then
                    backup_files_sorted=($(ls -1t backups/backup_*.sql 2>/dev/null || true))
                    if [ "${#backup_files_sorted[@]}" -gt "$BACKUP_KEEP" ]; then
                        for old_backup in "${backup_files_sorted[@]:$BACKUP_KEEP}"; do
                            rm -f "$old_backup" || true
                        done
                        echo -e "${GREEN}✅ Cleaned old backups and kept the latest ${BACKUP_KEEP}${NC}"
                    fi
                fi
            else
                echo -e "${YELLOW}⚠️  Database backup skipped (possibly first deployment)${NC}"
            fi
        else
            echo -e "${YELLOW}⚠️  Database is not running; skipping backup${NC}"
        fi
    else
        echo -e "${YELLOW}⚠️  Services are not running; skipping backup${NC}"
    fi
fi

# ============================================
# Pull latest code in update mode
# ============================================
if [ "$UPDATE_MODE" = true ]; then
    echo ""
    echo -e "${YELLOW}[4/7] Pulling latest code...${NC}"
    
    if [ -d ".git" ]; then
        # Avoid blocking updates because frontend builds modified package-lock.json locally.
        # If package.json also changed, such as during version bumps, do not restore the lockfile,
        # otherwise npm ci may fail because package.json and package-lock.json are inconsistent.
        if ! git diff --quiet -- "frontend/package-lock.json" 2>/dev/null; then
            if git diff --quiet -- "frontend/package.json" 2>/dev/null; then
                echo -e "${YELLOW}⚠️  Detected local frontend/package-lock.json build changes; restored it before pulling latest code${NC}"
                git restore "frontend/package-lock.json" 2>/dev/null || git checkout -- "frontend/package-lock.json" 2>/dev/null || true
            else
                echo -e "${YELLOW}⚠️  Detected synchronized frontend/package.json and package-lock.json changes; keeping lockfile${NC}"
            fi
        fi

        if git pull origin "$GIT_BRANCH"; then
            echo -e "${GREEN}✅ Code updated${NC}"
        else
            echo -e "${YELLOW}⚠️  Git pull failed; continuing with current code${NC}"
        fi
    else
        echo -e "${YELLOW}⚠️  Not a Git repository; skipping code update${NC}"
    fi
fi

# ============================================
# Configure environment variables
# ============================================
echo ""
if [ "$UPDATE_MODE" = true ]; then
    echo -e "${YELLOW}[5/7] Checking environment variables...${NC}"
else
    echo -e "${YELLOW}[3/7] Configuring environment variables...${NC}"
fi

# Create .env if it does not exist
if [ ! -f ".env" ]; then
    # Generate a random JWT key and require an explicit database password
    JWT_KEY="${JWT_SECRET_KEY:-$(openssl rand -hex 32)}"
    echo -e "${YELLOW}No .env detected; creating one.${NC}"
    if [ -z "${DB_PASSWORD}" ]; then
        if [ -t 0 ]; then
            read -s -p "Set a database password: " DB_PASSWORD
            echo ""
        else
            echo -e "${RED}❌ DB_PASSWORD is not set and this is not an interactive terminal; cannot create .env.${NC}"
            echo -e "${YELLOW}Tip: export DB_PASSWORD first, or read it from the existing container before deploying.${NC}"
            exit 1
        fi
    fi
    if [ -z "$DB_PASSWORD" ]; then
        echo -e "${RED}❌ Database password cannot be empty${NC}"
        exit 1
    fi

    cat > .env << EOF
DB_PASSWORD=${DB_PASSWORD}
JWT_SECRET_KEY=${JWT_KEY}
OPENROUTER_API_KEY=
OPENROUTER_BASE_URL=https://openrouter.ai/api/v1
AI_AGENT_MODEL=minimax/minimax-m2.5:free
AI_AGENT_FALLBACK_MODELS='["tencent/hy3-preview:free","nvidia/nemotron-3-super-120b-a12b:free"]'
EOF

    echo -e "${GREEN}✅ Environment variables created${NC}"
else
    # Check whether JWT_SECRET_KEY exists
    if ! grep -q "JWT_SECRET_KEY" .env; then
        JWT_KEY=$(openssl rand -hex 32)
        echo "JWT_SECRET_KEY=${JWT_KEY}" >> .env
        echo -e "${GREEN}✅ JWT secret added to environment variables${NC}"
    fi

    # Complete AI Agent / OpenRouter environment variables
    if ! grep -q "OPENROUTER_API_KEY" .env; then
        cat >> .env << EOF

# AI Agent (OpenRouter) — https://openrouter.ai/keys
OPENROUTER_API_KEY=
OPENROUTER_BASE_URL=https://openrouter.ai/api/v1
AI_AGENT_MODEL=minimax/minimax-m2.5:free
AI_AGENT_FALLBACK_MODELS='["tencent/hy3-preview:free","nvidia/nemotron-3-super-120b-a12b:free"]'
EOF
        echo -e "${GREEN}✅ AI Agent environment template added${NC}"
    else
        echo -e "${GREEN}✅ Environment variables already exist${NC}"
    fi
fi

# Read .env variables such as DB_PASSWORD and JWT_SECRET_KEY
if [ -f ".env" ]; then
    # shellcheck disable=SC1091
    set -a
    source .env
    set +a
fi

# Ensure the database password is set to avoid mismatches with the existing data volume
if [ -z "${DB_PASSWORD}" ]; then
    echo -e "${RED}❌ DB_PASSWORD is not set. Set DB_PASSWORD in the project root .env and keep it consistent with the actual database password.${NC}"
    echo -e "${YELLOW}Tip: if the database container is already running, inspect the current password with: docker compose -f docker-compose.prod.yml exec db env | grep POSTGRES_PASSWORD${NC}"
    exit 1
fi

# ============================================
# Build frontend
# ============================================
echo ""
if [ "$UPDATE_MODE" = true ]; then
    echo -e "${YELLOW}[6/7] Rebuilding frontend (this may take a few minutes)...${NC}"
else
    echo -e "${YELLOW}[4/7] Building frontend (this may take a few minutes)...${NC}"
fi

cd frontend

# Create production config using same-origin API through the nginx reverse proxy
cat > .env.production << EOF
VITE_API_URL=/api/v1
EOF

# Install dependencies and build
if [ -f "package-lock.json" ]; then
    npm ci --legacy-peer-deps --silent
else
    npm install --legacy-peer-deps --silent
fi
npm run build

cd ..

echo -e "${GREEN}✅ Frontend build completed${NC}"

# ============================================
# Start or update Docker services
# ============================================
echo ""
if [ "$UPDATE_MODE" = true ]; then
    echo -e "${YELLOW}[7/7] Updating services...${NC}"

    # Update mode must build successfully before replacing running services; do not down first, or a stuck build may interrupt production.
    # If Docker Hub metadata is unreachable, set BACKEND_DOCKERFILE=Dockerfile.local to rebuild quickly from the local runtime image.
    if docker-compose -f docker-compose.prod.yml build --pull never; then
        docker-compose -f docker-compose.prod.yml up -d --no-build
        echo -e "${GREEN}✅ Services updated${NC}"
    else
        echo -e "${RED}❌ Image build failed. Current running services were kept and not replaced.${NC}"
        echo -e "${YELLOW}Tip: if it hangs on docker.io/python metadata, retry with:BACKEND_DOCKERFILE=Dockerfile.local ./deploy.sh --update${NC}"
        exit 1
    fi
else
    echo -e "${YELLOW}[5/7] Starting services...${NC}"
    
    docker-compose -f docker-compose.prod.yml up -d --build --pull never
    
    echo -e "${GREEN}✅ Services started${NC}"
fi

# Wait for services to start
echo "Waiting for services to start..."
sleep 10

# ============================================
# Initialize or update database
# ============================================
echo ""
echo -e "${YELLOW}[Database migration] Running database migrations...${NC}"

# Wait for the backend container to become ready, up to 60 seconds
MAX_WAIT=60
WAITED=0
while [ $WAITED -lt $MAX_WAIT ]; do
    if docker-compose -f docker-compose.prod.yml ps backend 2>/dev/null | grep -q "backend"; then
        if docker-compose -f docker-compose.prod.yml ps backend | grep -q "Up"; then
            break
        fi
    fi
    sleep 5
    WAITED=$((WAITED + 5))
done

MIGRATION_DB_URL="postgresql+asyncpg://postgres:${DB_PASSWORD}@db:5432/family_hub"
if docker-compose -f docker-compose.prod.yml ps backend | grep -q "Up"; then
    if docker-compose -f docker-compose.prod.yml exec -T backend env DATABASE_URL="${MIGRATION_DB_URL}" alembic upgrade head; then
        echo -e "${GREEN}✅ Database migration completed${NC}"
    else
        echo -e "${RED}❌ Database migration failed. Check logs and retry.${NC}"
        exit 1
    fi
else
    echo -e "${YELLOW}⚠️  Backend container is not running; skipping migration${NC}"
    echo -e "${YELLOW}Tip: you can run manually: docker-compose -f docker-compose.prod.yml exec -T backend env DATABASE_URL=\"${MIGRATION_DB_URL}\" alembic upgrade head${NC}"
fi

# ============================================
# Tests in test mode only
# ============================================
if [ "$TEST_MODE" = true ]; then
    echo ""
    echo -e "${YELLOW}[Test] Preparing test database...${NC}"
    docker-compose -f docker-compose.prod.yml exec -T db \
        psql -U postgres -tc "SELECT 1 FROM pg_database WHERE datname = 'family_hub_test'" \
        | grep -q 1 \
        || docker-compose -f docker-compose.prod.yml exec -T db \
            psql -U postgres -c "CREATE DATABASE family_hub_test"

    echo -e "${YELLOW}[Test] Running backend tests...${NC}"
    TEST_DB_URL="postgresql+asyncpg://postgres:${DB_PASSWORD}@db:5432/family_hub_test"
    if docker-compose -f docker-compose.prod.yml exec -T backend env TEST_DATABASE_URL="${TEST_DB_URL}" pytest -q; then
        echo -e "${GREEN}✅ Backend tests passed${NC}"
    else
        echo -e "${RED}❌ Backend tests failed. Check logs.${NC}"
        exit 1
    fi
fi


# ============================================
# Verify services
# ============================================
echo ""
echo -e "${YELLOW}[Verify] Checking service status...${NC}"

# Check whether services are running
if docker-compose -f docker-compose.prod.yml ps | grep -q "Up"; then
    echo -e "${GREEN}✅ All services are running normally${NC}"
    
    # Test backend health check
    sleep 3
    if curl -s http://localhost:8000/health > /dev/null 2>&1; then
        echo -e "${GREEN}✅ Backend API is healthy${NC}"
    else
        echo -e "${YELLOW}⚠️  Backend API may still be starting; check again later${NC}"
    fi
else
    echo -e "${RED}❌ Some services failed to start. Check logs.${NC}"
    echo -e "${YELLOW}View logs: docker-compose -f docker-compose.prod.yml logs${NC}"
fi

# ============================================
# Done
# ============================================
echo ""
echo -e "${GREEN}╔══════════════════════════════════════════╗${NC}"
if [ "$UPDATE_MODE" = true ]; then
    echo -e "${GREEN}║     🎉 Update deployment succeeded!       ║${NC}"
else
    echo -e "${GREEN}║     🎉 Deployment succeeded!              ║${NC}"
fi
echo -e "${GREEN}╚══════════════════════════════════════════╝${NC}"
echo ""
echo -e "Access URLs:"
echo -e "  🏠 App home: ${BLUE}http://${SERVER_IP}${NC}"
echo -e "  📖 API docs:  ${BLUE}http://${SERVER_IP}:8000/api/docs${NC}"
echo ""
echo -e "Other devices on the same network can open a browser and visit the address above."
echo ""
echo -e "${YELLOW}Common commands:${NC}"
echo -e "  - View logs: docker-compose -f docker-compose.prod.yml logs -f"
echo -e "  - Stop services: docker-compose -f docker-compose.prod.yml down"
echo -e "  - Restart services: docker-compose -f docker-compose.prod.yml restart"
if [ "$UPDATE_MODE" = true ]; then
    echo -e "  - View backups: ls -lh backups/"
fi
echo ""
