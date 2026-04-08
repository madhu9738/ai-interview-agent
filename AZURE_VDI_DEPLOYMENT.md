# 🚀 Azure VDI Linux Deployment Guide

## TL;DR - My Recommendation

**Best Approach for Azure VDI**: **Docker + Docker Compose** ✅

Why:
- ✅ Isolated environment (no system conflicts)
- ✅ Easy to deploy across multiple VDIs
- ✅ Reproducible setup
- ✅ Easy scaling and updates
- ✅ Single command deployment: `docker-compose up`

**Second Best**: Direct install on Linux (if Docker not allowed)

---

## 🎯 Deployment Options Comparison

| Approach | Pros | Cons | Best For |
|----------|------|------|----------|
| **Docker Compose** ⭐ | Isolated, reproducible, scalable | Slight performance overhead | Production, Multiple VDIs |
| **Direct Install** | Native performance, simple | System dependency conflicts, harder to maintain | Single VDI, development |
| **Kubernetes** | Auto-scaling, self-healing | Overkill for single VDI | Enterprise multi-VDI cluster |
| **Systemd Services** | Auto-restart, logging | Complex configuration | Always-on production |

---

## Option 1: Docker + Docker Compose (RECOMMENDED) 🐳

### Step 1: Prepare Azure VDI Linux Machine

```bash
# SSH into your Azure VDI
ssh azureuser@your-vdi-ip

# Update system
sudo apt update && sudo apt upgrade -y

# Install Docker
curl -fsSL https://get.docker.com -o get-docker.sh
sudo sh get-docker.sh

# Add user to docker group
sudo usermod -aG docker $USER
newgrp docker

# Verify Docker
docker --version
docker run hello-world

# Install Docker Compose
sudo curl -L "https://github.com/docker/compose/releases/download/v2.24.0/docker-compose-$(uname -s)-$(uname -m)" -o /usr/local/bin/docker-compose
sudo chmod +x /usr/local/bin/docker-compose

# Verify Docker Compose
docker-compose --version
```

### Step 2: Create Docker Files (On Your Local Machine)

Create `Dockerfile` in project root:

```dockerfile
# Dockerfile
FROM python:3.10.13-slim-bullseye

# Set environment variables
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1

# Install system dependencies
RUN apt-get update && apt-get install -y \
    build-essential \
    curl \
    wget \
    git \
    && rm -rf /var/lib/apt/lists/*

# Set working directory
WORKDIR /app

# Copy requirements
COPY requirements-frozen.txt .

# Install Python dependencies
RUN pip install --upgrade pip setuptools wheel && \
    pip install -r requirements-frozen.txt

# Copy application
COPY . .

# Expose ports
EXPOSE 8000 3000 7880

# Default command
CMD ["uvicorn", "backend.app.token_server:app", "--host", "0.0.0.0", "--port", "8000"]
```

Create `docker-compose.yml`:

```yaml
version: '3.8'

services:
  # Python Backend
  backend:
    build: .
    container_name: ai-interview-backend
    ports:
      - "8000:8000"
    environment:
      - LIVEKIT_URL=ws://livekit:7880
      - LIVEKIT_API_KEY=devkey
      - LIVEKIT_API_SECRET=secret
      - GROQ_API_KEY=${GROQ_API_KEY}
      - CARTESIA_API_KEY=${CARTESIA_API_KEY}
      - AGENT_CONFIG_PATH=backend/config/agent.json
    volumes:
      - .:/app
      - ./runtime:/app/runtime
    depends_on:
      - livekit
    networks:
      - ai-network
    restart: unless-stopped
    command: uvicorn backend.app.token_server:app --host 0.0.0.0 --port 8000 --reload

  # Voice Agent
  voice-agent:
    build: .
    container_name: ai-interview-voice-agent
    environment:
      - LIVEKIT_URL=ws://livekit:7880
      - LIVEKIT_API_KEY=devkey
      - LIVEKIT_API_SECRET=secret
      - GROQ_API_KEY=${GROQ_API_KEY}
      - CARTESIA_API_KEY=${CARTESIA_API_KEY}
      - AGENT_CONFIG_PATH=backend/config/agent.json
    volumes:
      - .:/app
      - ./runtime:/app/runtime
    depends_on:
      - livekit
    networks:
      - ai-network
    restart: unless-stopped
    command: python -m backend.app.voice_agent

  # LiveKit Server
  livekit:
    image: livekit/livekit-server:1.10.0
    container_name: livekit-server
    ports:
      - "7880:7880"
      - "7881:7881"
    volumes:
      - ./livekit.yaml:/etc/livekit.yaml
    networks:
      - ai-network
    restart: unless-stopped
    command: --config /etc/livekit.yaml --dev

  # Node.js Frontend
  frontend:
    image: node:25.2.1-alpine
    container_name: ai-interview-frontend
    working_dir: /app/frontend
    ports:
      - "3000:3000"
    volumes:
      - .:/app
    environment:
      - REACT_APP_LIVEKIT_URL=ws://localhost:7880
    depends_on:
      - backend
    networks:
      - ai-network
    restart: unless-stopped
    command: sh -c "npm install && npm start"

networks:
  ai-network:
    driver: bridge

volumes:
  runtime:
```

Create `.env.docker`:

```env
# Copy from .env.example and add:
GROQ_API_KEY=your-groq-key-here
CARTESIA_API_KEY=your-cartesia-key-here
LIVEKIT_URL=ws://livekit:7880
LIVEKIT_API_KEY=devkey
LIVEKIT_API_SECRET=secret
```

Create `livekit.yaml` (LiveKit config):

```yaml
port: 7880
bind_addresses:
  - "0.0.0.0"
dev: true
api:
  api_key: devkey
  api_secret: secret
room:
  auto_create: true
  empty_timeout: 5m
  max_participants: 100
```

### Step 3: Deploy to Azure VDI

```bash
# On your local machine, push to Git
git add Dockerfile docker-compose.yml livekit.yaml .env.docker
git commit -m "Add Docker deployment files for Azure VDI"
git push

# On Azure VDI
ssh azureuser@your-vdi-ip

# Clone repository
git clone https://github.com/madhu9738/ai-interview-agent.git
cd ai-interview-agent

# Create .env file
cp .env.docker .env

# Edit .env with your API keys
nano .env

# Start all services
docker-compose up -d

# View logs
docker-compose logs -f

# Access services
# Frontend: http://your-vdi-ip:3000
# Backend API: http://your-vdi-ip:8000/docs
# LiveKit: ws://your-vdi-ip:7880
```

### Step 4: Monitor & Maintain

```bash
# View container status
docker-compose ps

# View logs for specific service
docker-compose logs backend
docker-compose logs frontend
docker-compose logs livekit
docker-compose logs voice-agent

# Stop all services
docker-compose down

# Restart a service
docker-compose restart backend

# Update and restart
git pull
docker-compose build --no-cache
docker-compose up -d
```

---

## Option 2: Direct Linux Install (If Docker Not Allowed)

### Quick Setup (Using QUICK_START.sh)

```bash
# SSH to Azure VDI
ssh azureuser@your-vdi-ip

# Install prerequisites
sudo apt update && sudo apt upgrade -y
sudo apt install -y python3.10 python3.10-venv python3-pip nodejs npm curl

# Verify versions
python3.10 --version  # 3.10.13+
node --version        # v25.2.1+
npm --version         # 11.6.2+

# Clone repository
git clone https://github.com/madhu9738/ai-interview-agent.git
cd ai-interview-agent

# Copy setup files from your machine (if needed)
# Or they should already be in git

# Run automated setup
chmod +x QUICK_START.sh
./QUICK_START.sh

# Configure environment
nano .env  # Add your API keys

# Start services
./start_all.sh

# Access platform
# http://your-vdi-ip:3000
```

---

## Option 3: Systemd Services for Production (On Linux)

Create service files to auto-start on reboot:

**Backend Service** (`/etc/systemd/system/ai-backend.service`):

```ini
[Unit]
Description=AI Interview Backend Service
After=network.target

[Service]
Type=simple
User=azureuser
WorkingDirectory=/home/azureuser/ai-interview-agent
Environment="PATH=/home/azureuser/ai-interview-agent/venv/bin"
ExecStart=/home/azureuser/ai-interview-agent/venv/bin/uvicorn backend.app.token_server:app --host 0.0.0.0 --port 8000
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
```

**Voice Agent Service** (`/etc/systemd/system/ai-voice-agent.service`):

```ini
[Unit]
Description=AI Interview Voice Agent Service
After=network.target

[Service]
Type=simple
User=azureuser
WorkingDirectory=/home/azureuser/ai-interview-agent
Environment="PATH=/home/azureuser/ai-interview-agent/venv/bin"
ExecStart=/home/azureuser/ai-interview-agent/venv/bin/python -m backend.app.voice_agent
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
```

Enable and start:

```bash
sudo systemctl enable ai-backend.service
sudo systemctl enable ai-voice-agent.service
sudo systemctl start ai-backend.service
sudo systemctl start ai-voice-agent.service

# Check status
sudo systemctl status ai-backend.service
sudo systemctl status ai-voice-agent.service

# View logs
sudo journalctl -u ai-backend.service -f
```

---

## 🌐 Azure VDI Networking Setup

### Important: Port Configuration

Add firewall rules in Azure NSG (Network Security Group):

```bash
# Open ports in Azure portal or via CLI:
# Port 3000   - Frontend (React)
# Port 8000   - Backend API
# Port 7880   - LiveKit WebSocket
# Port 7881   - LiveKit RTP (WebRTC)

az network nsg rule create \
  --resource-group myResourceGroup \
  --nsg-name myNSG \
  --name allow-frontend \
  --priority 100 \
  --direction Inbound \
  --protocol Tcp \
  --destination-port-ranges 3000 \
  --access Allow

az network nsg rule create \
  --resource-group myResourceGroup \
  --nsg-name myNSG \
  --name allow-backend \
  --priority 110 \
  --direction Inbound \
  --protocol Tcp \
  --destination-port-ranges 8000 \
  --access Allow

az network nsg rule create \
  --resource-group myResourceGroup \
  --nsg-name myNSG \
  --name allow-livekit \
  --priority 120 \
  --direction Inbound \
  --protocol Tcp \
  --destination-port-ranges 7880-7881 \
  --access Allow
```

### Public IP Access

```bash
# Get public IP of VDI
az vm show --name myVM --resource-group myResourceGroup \
  --show-details --query publicIps

# Access from browser
# http://<public-ip>:3000
```

---

## 📊 Resource Requirements for Azure VDI

### Minimum Configuration
- **CPU**: 2 cores
- **RAM**: 4GB
- **Disk**: 20GB (OS) + 10GB (application)
- **Network**: Standard (adequate for streaming)

### Recommended Configuration
- **CPU**: 4 cores
- **RAM**: 8GB
- **Disk**: 30GB (OS) + 20GB (application)
- **Network**: Accelerated networking (if using LiveKit)

### Azure VDI Sizing
```
Standard_B2s  - Min (2 cores, 4GB RAM)      - Dev/Test
Standard_D2s  - Recommended (2 cores, 8GB)  - Small production
Standard_D4s  - Better (4 cores, 16GB)      - Medium production
```

---

## 📋 Deployment Checklist

### Pre-Deployment
- [ ] Azure VDI provisioned with Ubuntu 22.04 LTS
- [ ] SSH access configured
- [ ] Network Security Group rules configured
- [ ] API keys ready (Groq, Cartesia)

### Deployment Steps
- [ ] Update system packages
- [ ] Install Docker (or prerequisites if direct install)
- [ ] Clone repository
- [ ] Configure .env file
- [ ] Run deployment (docker-compose or QUICK_START.sh)
- [ ] Verify services running

### Post-Deployment
- [ ] Test frontend at http://ip:3000
- [ ] Test backend at http://ip:8000/docs
- [ ] Test LiveKit at ws://ip:7880
- [ ] Run test interview
- [ ] Setup monitoring/logging
- [ ] Configure auto-restart on reboot

---

## 🔒 Security Considerations for Azure VDI

### Secure Deployment

```bash
# 1. Use environment variables (not .env in git)
export GROQ_API_KEY=your-key
export CARTESIA_API_KEY=your-key

# 2. Restrict SSH to specific IPs
# Configure in Azure NSG

# 3. Use SSL/TLS for production
# Place reverse proxy (Nginx) in front

# 4. Secure API keys
# Use Azure Key Vault:
az keyvault create --name myKeyVault --resource-group myGroup
az keyvault secret set --vault-name myKeyVault --name groq-key --value "your-key"
```

### Nginx Reverse Proxy (For HTTPS)

```nginx
# /etc/nginx/sites-available/ai-interview
server {
    listen 80;
    server_name your-domain.com;

    location / {
        proxy_pass http://localhost:3000;
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";
    }

    location /api {
        proxy_pass http://localhost:8000;
    }

    location /livekit {
        proxy_pass ws://localhost:7880;
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";
    }
}
```

---

## 📈 Monitoring & Logging

### Docker Compose Logging

```bash
# Real-time logs
docker-compose logs -f

# Specific service
docker-compose logs -f backend

# Last 100 lines
docker-compose logs --tail=100 backend
```

### Application Logging

Add to `docker-compose.yml`:

```yaml
services:
  backend:
    logging:
      driver: "json-file"
      options:
        max-size: "10m"
        max-file: "3"
```

---

## 🚀 Auto-Deployment Script for Azure VDI

Create `deploy-azure.sh`:

```bash
#!/bin/bash

set -e

echo "🚀 Deploying AI Interview Platform to Azure VDI"

# Install Docker
echo "Installing Docker..."
curl -fsSL https://get.docker.com -o get-docker.sh
sudo sh get-docker.sh
sudo usermod -aG docker $USER

# Install Docker Compose
echo "Installing Docker Compose..."
sudo curl -L "https://github.com/docker/compose/releases/download/v2.24.0/docker-compose-$(uname -s)-$(uname -m)" -o /usr/local/bin/docker-compose
sudo chmod +x /usr/local/bin/docker-compose

# Clone repository
echo "Cloning repository..."
git clone https://github.com/madhu9738/ai-interview-agent.git
cd ai-interview-agent

# Create environment file
echo "Creating .env file..."
cp .env.docker .env
echo "⚠️  Please edit .env with your API keys, then run: docker-compose up -d"

echo "✅ Setup complete! Run: docker-compose up -d"
```

Deploy with:
```bash
curl -fsSL https://your-repo-url/deploy-azure.sh | bash
```

---

## ✅ Verification Steps

```bash
# Check services running
docker-compose ps
# or
systemctl status ai-backend
systemctl status ai-voice-agent

# Test backend
curl http://localhost:8000/docs

# Test frontend (from browser)
http://your-vdi-ip:3000

# Test LiveKit
curl http://localhost:7880/info

# View logs
docker-compose logs -f
# or
journalctl -u ai-backend -f
```

---

## 🎯 Recommended Path for Azure VDI

### For Production
1. **Docker Compose** (best)
2. Add SSL/TLS with Nginx
3. Setup monitoring
4. Auto-restart with systemd

### For Development/Testing
1. Direct Linux install with QUICK_START.sh
2. Simpler debugging
3. Direct code changes

### For Enterprise
1. Docker Compose
2. Kubernetes (if multiple VDIs)
3. Azure Container Registry
4. Azure DevOps CI/CD pipeline

---

## 📞 Troubleshooting Azure VDI Deployment

### Docker Issues
```bash
# Permission denied
sudo usermod -aG docker $USER
newgrp docker

# Container won't start
docker-compose logs backend

# Out of disk space
df -h
docker system prune -a
```

### Network Issues
```bash
# Cannot access services
# Check firewall rules in Azure NSG
# Check if services are listening
netstat -tlnp

# DNS issues
# Update DNS in .env
# Restart containers
docker-compose restart
```

### Performance Issues
```bash
# Check resource usage
docker stats

# Increase VDI size if needed
# Resize in Azure portal
```

---

## Summary & Recommendation

| Scenario | Recommendation |
|----------|-----------------|
| Production deployment | Docker Compose + Nginx + SSL |
| Quick testing | Direct Linux install |
| Multiple VDIs | Docker Compose + Registry |
| Always-on service | Systemd services + Docker |
| Enterprise | Kubernetes + AKS |

**My #1 Recommendation**: **Docker Compose** on Azure VDI Linux

✅ Easiest to maintain  
✅ Most scalable  
✅ Best for team deployment  
✅ Production-ready  

---

**Next Steps:**
1. Choose your deployment option
2. Prepare your Azure VDI (Ubuntu 22.04 LTS)
3. Run deployment script
4. Configure API keys
5. Access at http://your-vdi-ip:3000

Need help with Azure setup? Let me know which option you prefer!
