#!/bin/bash

# Azure VDI Deployment Script for AI Interview Platform
# Usage: chmod +x deploy-azure.sh && ./deploy-azure.sh

set -e

echo "╔════════════════════════════════════════════════════════════════╗"
echo "║   AI Interview Platform - Azure VDI Deployment               ║"
echo "║                                                                ║"
echo "║   This script will deploy the solution with Docker            ║"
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

# Step 1: Update system
print_section "Step 1: Updating System Packages"
sudo apt update
sudo apt upgrade -y
print_success "System packages updated"

# Step 2: Install Docker
print_section "Step 2: Installing Docker"
if command -v docker &> /dev/null; then
    print_success "Docker already installed"
else
    curl -fsSL https://get.docker.com -o get-docker.sh
    sudo sh get-docker.sh
    sudo usermod -aG docker $USER
    print_success "Docker installed successfully"
    echo -e "${YELLOW}⚠️  Please run: newgrp docker${NC}"
fi

# Step 3: Install Docker Compose
print_section "Step 3: Installing Docker Compose"
if command -v docker-compose &> /dev/null; then
    print_success "Docker Compose already installed"
else
    sudo curl -L "https://github.com/docker/compose/releases/download/v2.24.0/docker-compose-$(uname -s)-$(uname -m)" -o /usr/local/bin/docker-compose
    sudo chmod +x /usr/local/bin/docker-compose
    print_success "Docker Compose installed successfully"
fi

# Step 4: Verify installations
print_section "Step 4: Verifying Installations"
docker --version
docker-compose --version
print_success "All tools verified"

# Step 5: Clone repository (if needed)
print_section "Step 5: Repository Setup"
if [ -d ".git" ]; then
    print_success "Repository already exists"
    git pull
else
    git clone https://github.com/madhu9738/ai-interview-agent.git
    cd ai-interview-agent
    print_success "Repository cloned"
fi

# Step 6: Setup environment
print_section "Step 6: Environment Setup"
if [ -f ".env" ]; then
    print_success ".env file exists"
    echo -e "${YELLOW}⚠️  Edit .env with your API keys:${NC}"
    echo "   - GROQ_API_KEY"
    echo "   - CARTESIA_API_KEY"
    echo "   - OPENAI_API_KEY (optional)"
else
    if [ -f ".env.example" ]; then
        cp .env.example .env
    else
        cat > .env << 'ENVEOF'
LIVEKIT_URL=ws://livekit:7880
LIVEKIT_API_KEY=devkey
LIVEKIT_API_SECRET=secret
GROQ_API_KEY=your-groq-key-here
CARTESIA_API_KEY=your-cartesia-key-here
OPENAI_API_KEY=your-openai-key-here
AGENT_CONFIG_PATH=backend/config/agent.json
ENVEOF
    fi
    print_success ".env file created"
fi

# Step 7: Build Docker images
print_section "Step 7: Building Docker Images"
docker-compose build
print_success "Docker images built successfully"

# Step 8: Start services
print_section "Step 8: Starting Services"
docker-compose up -d
print_success "Services started"

# Step 9: Wait for services to be ready
print_section "Step 9: Waiting for Services"
echo "Waiting for services to be healthy..."
sleep 10

# Step 10: Verification
print_section "Step 10: Verifying Deployment"

echo "Checking container status..."
docker-compose ps

echo -e "\n${YELLOW}Checking services...${NC}"

# Check Backend
if curl -s http://localhost:8000/docs > /dev/null; then
    print_success "Backend API is responding"
else
    print_error "Backend API is not responding yet. Check: docker-compose logs backend"
fi

# Check LiveKit
if curl -s http://localhost:7880/info > /dev/null; then
    print_success "LiveKit server is responding"
else
    print_error "LiveKit is not responding yet. Check: docker-compose logs livekit"
fi

# Summary
print_section "✅ Deployment Complete!"

echo -e "${GREEN}Your AI Interview Platform is running!${NC}\n"

echo "Access Points:"
echo -e "  Frontend:     ${BLUE}http://localhost:3000${NC}"
echo -e "  Backend API:  ${BLUE}http://localhost:8000/docs${NC}"
echo -e "  LiveKit:      ${BLUE}ws://localhost:7880${NC}"

echo -e "\nUseful Commands:"
echo "  View logs:        docker-compose logs -f"
echo "  Stop services:    docker-compose down"
echo "  Restart services: docker-compose restart"
echo "  View status:      docker-compose ps"

echo -e "\n${YELLOW}Important:${NC}"
echo "  1. Edit .env with your API keys if not done"
echo "  2. Get your public IP: curl ifconfig.me"
echo "  3. Configure Azure NSG for ports: 3000, 8000, 7880, 7881"
echo "  4. Access via: http://<your-public-ip>:3000"

echo -e "\n${BLUE}Documentation:${NC}"
echo "  Full guide: AZURE_VDI_DEPLOYMENT.md"
echo "  Setup info: SETUP_COMPLETE.md"
echo "  Version info: VERSION_MANAGEMENT.md"
