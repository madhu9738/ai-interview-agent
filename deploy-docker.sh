#!/bin/bash

# Simplified Docker Deployment Script
# Compatible versions for stable deployment

set -e

echo "╔════════════════════════════════════════════════════════════════╗"
echo "║   AI Interview Platform - Simplified Docker Deployment       ║"
echo "║                                                                ║"
echo "║   Using stable, compatible versions                           ║"
echo "╚════════════════════════════════════════════════════════════════╝"

# Color codes
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m'

print_section() {
    echo -e "\n${BLUE}========================================${NC}"
    echo -e "${BLUE}$1${NC}"
    echo -e "${BLUE}========================================${NC}\n"
}

print_success() {
    echo -e "${GREEN}✓ $1${NC}"
}

print_error() {
    echo -e "${RED}✗ $1${NC}"
}

# Step 1: Check Docker
print_section "Step 1: Checking Docker Installation"
if ! command -v docker &> /dev/null; then
    print_error "Docker not found. Please install Docker first."
    echo "Visit: https://docs.docker.com/get-docker/"
    exit 1
fi

if ! command -v docker-compose &> /dev/null; then
    print_error "Docker Compose not found. Please install Docker Compose."
    echo "Visit: https://docs.docker.com/compose/install/"
    exit 1
fi

print_success "Docker and Docker Compose found"

# Step 2: Check repository
print_section "Step 2: Repository Setup"
if [ ! -d ".git" ]; then
    print_error "Not in a git repository. Please run from the ai-interview-agent directory."
    exit 1
fi

print_success "Repository found"

# Step 3: Setup environment
print_section "Step 3: Environment Setup"
if [ ! -f ".env" ]; then
    cat > .env << 'ENVEOF'
# AI Interview Platform Environment
LIVEKIT_URL=ws://livekit:7880
LIVEKIT_API_KEY=devkey
LIVEKIT_API_SECRET=secret
GROQ_API_KEY=your-groq-key-here
CARTESIA_API_KEY=your-cartesia-key-here
OPENAI_API_KEY=your-openai-key-here
AGENT_CONFIG_PATH=backend/config/agent.json
ENVEOF
    print_success ".env file created"
    echo -e "${YELLOW}⚠️  Please edit .env with your actual API keys${NC}"
else
    print_success ".env file exists"
fi

# Step 4: Clean up old containers
print_section "Step 4: Cleaning Up"
echo "Stopping any existing containers..."
docker-compose -f docker-compose-simple.yml down 2>/dev/null || true
docker system prune -f 2>/dev/null || true
print_success "Cleanup completed"

# Step 5: Build and start services
print_section "Step 5: Building and Starting Services"
echo "This may take 5-10 minutes on first run..."

# Build backend
echo "Building backend..."
docker-compose -f docker-compose-simple.yml build backend --no-cache

# Start all services
echo "Starting all services..."
docker-compose -f docker-compose-simple.yml up -d

# Step 6: Wait for services
print_section "Step 6: Waiting for Services to Start"
echo "Waiting for services to be ready..."
sleep 30

# Step 7: Verify deployment
print_section "Step 7: Verifying Deployment"

echo "Checking container status..."
docker-compose -f docker-compose-simple.yml ps

echo -e "\n${YELLOW}Testing services...${NC}"

# Test LiveKit
echo "Testing LiveKit..."
if docker-compose -f docker-compose-simple.yml exec -T livekit curl -s http://localhost:7880/info > /dev/null 2>&1; then
    print_success "LiveKit server is running"
else
    print_error "LiveKit server not responding yet"
fi

# Test Backend
echo "Testing Backend..."
if curl -s http://localhost:8000/docs > /dev/null 2>&1; then
    print_success "Backend API is responding"
else
    print_error "Backend API not responding yet"
fi

# Test Frontend (may take longer to start)
echo "Testing Frontend..."
sleep 10
if curl -s http://localhost:3000 > /dev/null 2>&1; then
    print_success "Frontend is responding"
else
    print_error "Frontend not responding yet (may still be starting)"
fi

# Summary
print_section "✅ Deployment Summary"

echo -e "${GREEN}Services should be available at:${NC}"
echo "  Frontend:    http://localhost:3000"
echo "  Backend API: http://localhost:8000/docs"
echo "  LiveKit:     ws://localhost:7880"

echo -e "\n${YELLOW}Useful commands:${NC}"
echo "  View logs:     docker-compose -f docker-compose-simple.yml logs -f"
echo "  Stop all:      docker-compose -f docker-compose-simple.yml down"
echo "  Restart:       docker-compose -f docker-compose-simple.yml restart"
echo "  View status:   docker-compose -f docker-compose-simple.yml ps"

echo -e "\n${BLUE}If services aren't responding, wait a few more minutes and check logs.${NC}"
echo -e "${BLUE}The frontend may take 2-3 minutes to fully start.${NC}"

print_success "Deployment script completed!"
