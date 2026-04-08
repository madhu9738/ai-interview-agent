#!/bin/bash

# AI Interview Platform - Quick Start Setup Script
# Generated: April 8, 2026
# This script automates the complete setup process

set -e

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# Configuration
PYTHON_VERSION="3.10.13"
NODE_VERSION="v25.2.1"
LIVEKIT_VERSION="1.10.0"

# Helper functions
print_section() {
    echo -e "\n${BLUE}========================================${NC}"
    echo -e "${BLUE}$1${NC}"
    echo -e "${BLUE}========================================${NC}\n"
}

print_success() {
    echo -e "${GREEN}✓ $1${NC}"
}

print_warning() {
    echo -e "${YELLOW}⚠ $1${NC}"
}

print_error() {
    echo -e "${RED}✗ $1${NC}"
}

# Check prerequisites
check_prerequisites() {
    print_section "Checking Prerequisites"
    
    local all_good=true
    
    # Check Python
    if command -v python3 &> /dev/null; then
        local py_version=$(python3 --version 2>&1 | awk '{print $2}')
        print_success "Python found: $py_version"
    else
        print_error "Python3 not found. Please install Python 3.10+"
        all_good=false
    fi
    
    # Check Node.js
    if command -v node &> /dev/null; then
        local node_version=$(node --version)
        print_success "Node.js found: $node_version"
    else
        print_error "Node.js not found. Please install Node.js v25+"
        all_good=false
    fi
    
    # Check npm
    if command -v npm &> /dev/null; then
        local npm_version=$(npm --version)
        print_success "npm found: $npm_version"
    else
        print_error "npm not found"
        all_good=false
    fi
    
    # Check Git
    if command -v git &> /dev/null; then
        print_success "Git found"
    else
        print_error "Git not found. Please install Git"
        all_good=false
    fi
    
    if [ "$all_good" = false ]; then
        print_error "Please install missing prerequisites"
        exit 1
    fi
}

# Clone or update repository
setup_repository() {
    print_section "Setting Up Repository"
    
    if [ -d ".git" ]; then
        print_success "Repository already exists"
        git pull
    else
        print_error "This script should be run from the repository root"
        exit 1
    fi
}

# Setup environment
setup_environment() {
    print_section "Setting Up Environment Variables"
    
    if [ -f ".env" ]; then
        print_warning ".env file already exists"
        read -p "Overwrite with template? (y/n) " -n 1 -r
        echo
        if [[ $REPLY =~ ^[Yy]$ ]]; then
            cp .env.example .env
            print_success ".env file created from template"
        fi
    else
        cp .env.example .env 2>/dev/null || touch .env
        print_success ".env file created"
    fi
    
    print_warning "Please edit .env file with your API keys:"
    echo "  - GROQ_API_KEY"
    echo "  - CARTESIA_API_KEY"
    echo "  - OPENAI_API_KEY (if using OpenAI)"
}

# Setup Python backend
setup_backend() {
    print_section "Setting Up Python Backend"
    
    # Create virtual environment
    if [ ! -d "venv" ]; then
        print_success "Creating Python virtual environment..."
        python3 -m venv venv
    else
        print_success "Virtual environment exists"
    fi
    
    # Activate virtual environment
    source venv/bin/activate
    print_success "Virtual environment activated"
    
    # Upgrade pip
    print_success "Upgrading pip..."
    pip install --upgrade pip setuptools wheel > /dev/null 2>&1
    
    # Install frozen requirements
    print_success "Installing frozen Python dependencies..."
    pip install -r requirements-frozen.txt
    
    print_success "Python dependencies installed"
}

# Setup frontend
setup_frontend() {
    print_section "Setting Up Frontend"
    
    cd frontend
    
    # Install npm dependencies
    if [ -d "node_modules" ]; then
        print_warning "node_modules already exists"
        read -p "Reinstall npm packages? (y/n) " -n 1 -r
        echo
        if [[ $REPLY =~ ^[Yy]$ ]]; then
            print_success "Installing npm dependencies..."
            npm install
        fi
    else
        print_success "Installing npm dependencies..."
        npm install
    fi
    
    print_success "Frontend dependencies installed"
    
    cd ..
}

# Setup LiveKit
setup_livekit() {
    print_section "Setting Up LiveKit Server"
    
    if command -v livekit-server &> /dev/null; then
        print_success "LiveKit server already installed"
        livekit-server --version
    else
        print_warning "LiveKit server not found"
        echo "Install with:"
        echo "  macOS:  brew install livekit-server"
        echo "  Linux:  curl -sSL https://get.livekit.io | bash"
    fi
}

# Create startup script
create_startup_script() {
    print_section "Creating Startup Scripts"
    
    # Make existing scripts executable
    chmod +x start_all.sh 2>/dev/null || true
    chmod +x start_technical_interview.sh 2>/dev/null || true
    chmod +x stop_all.sh 2>/dev/null || true
    
    print_success "Startup scripts are executable"
}

# Final verification
verify_setup() {
    print_section "Verifying Setup"
    
    # Check venv
    if [ -d "venv" ]; then
        print_success "Python virtual environment exists"
    else
        print_error "Python virtual environment not found"
        return 1
    fi
    
    # Check node_modules
    if [ -d "frontend/node_modules" ]; then
        print_success "Frontend dependencies installed"
    else
        print_error "Frontend dependencies not found"
        return 1
    fi
    
    # Check .env
    if [ -f ".env" ]; then
        print_success ".env file exists"
    else
        print_error ".env file not found"
        return 1
    fi
    
    return 0
}

# Main execution
main() {
    echo -e "${BLUE}"
    echo "╔════════════════════════════════════════╗"
    echo "║  AI Interview Platform - Quick Setup   ║"
    echo "║          April 8, 2026                 ║"
    echo "╚════════════════════════════════════════╝"
    echo -e "${NC}"
    
    check_prerequisites
    setup_repository
    setup_environment
    setup_backend
    setup_frontend
    setup_livekit
    create_startup_script
    
    if verify_setup; then
        print_section "✓ Setup Complete!"
        echo -e "${GREEN}Your AI Interview Platform is ready!${NC}\n"
        echo "Next steps:"
        echo "  1. Edit .env with your API keys"
        echo "  2. Run: ./start_all.sh"
        echo "  3. Open: http://localhost:3000"
        echo ""
        echo "For technical interview mode, run: ./start_technical_interview.sh"
    else
        print_error "Setup verification failed"
        exit 1
    fi
}

# Run main function
main
