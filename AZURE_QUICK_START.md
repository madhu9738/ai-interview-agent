# 🚀 QUICK AZURE VDI DEPLOYMENT GUIDE

## My Recommendation: Docker + Docker Compose ✅

**Why?**
- Single command deployment
- No dependency conflicts
- Easy to update
- Production-ready
- Best for Linux VDI

---

## 📋 3-Step Azure VDI Deployment

### Step 1: SSH into Azure VDI Linux Machine (2 minutes)

```bash
# SSH to your Azure VDI
ssh azureuser@your-vdi-public-ip

# Update system
sudo apt update && sudo apt upgrade -y
```

### Step 2: Run Deployment Script (10 minutes)

```bash
# Clone the repository
git clone https://github.com/madhu9738/ai-interview-agent.git
cd ai-interview-agent

# Make script executable
chmod +x deploy-azure.sh

# Run deployment (fully automated)
./deploy-azure.sh

# Follow prompts and configure .env with your API keys
nano .env
```

### Step 3: Access Your Platform (Immediately)

```bash
# Get your VDI public IP
curl ifconfig.me

# Access in browser
http://<your-public-ip>:3000
```

---

## 🔧 What Gets Deployed

| Component | Technology | Port | Status |
|-----------|------------|------|--------|
| Frontend | React + Node.js | 3000 | ✅ Auto-running |
| Backend API | FastAPI + Python | 8000 | ✅ Auto-running |
| Voice Agent | Python | - | ✅ Auto-running |
| LiveKit Server | WebRTC | 7880-7881 | ✅ Auto-running |

All run in **Docker containers** = Isolated & Safe

---

## 🎯 Important Steps

### 1. Configure API Keys (CRITICAL)

```bash
# SSH to your VDI
ssh azureuser@your-vdi-ip

# Edit environment file
nano .env

# Add your keys:
GROQ_API_KEY=your-groq-key-here
CARTESIA_API_KEY=your-cartesia-key-here
OPENAI_API_KEY=your-openai-key-here (optional)

# Save (Ctrl+X, Y, Enter)
```

### 2. Configure Azure NSG Firewall (Important)

Add these inbound rules in Azure Portal:
- **Port 3000** - Frontend (TCP)
- **Port 8000** - Backend API (TCP)
- **Port 7880-7881** - LiveKit (TCP/UDP)

Or use Azure CLI:

```bash
# Add frontend rule
az network nsg rule create \
  --resource-group YOUR_RESOURCE_GROUP \
  --nsg-name YOUR_NSG_NAME \
  --name AllowFrontend \
  --priority 100 \
  --direction Inbound \
  --protocol Tcp \
  --destination-port-ranges 3000 \
  --access Allow

# Add backend rule
az network nsg rule create \
  --resource-group YOUR_RESOURCE_GROUP \
  --nsg-name YOUR_NSG_NAME \
  --name AllowBackend \
  --priority 110 \
  --direction Inbound \
  --protocol Tcp \
  --destination-port-ranges 8000 \
  --access Allow

# Add LiveKit rule
az network nsg rule create \
  --resource-group YOUR_RESOURCE_GROUP \
  --nsg-name YOUR_NSG_NAME \
  --name AllowLiveKit \
  --priority 120 \
  --direction Inbound \
  --protocol Tcp \
  --destination-port-ranges 7880-7881 \
  --access Allow
```

### 3. Verify Deployment

```bash
# SSH to VDI
ssh azureuser@your-vdi-ip

# Check if containers are running
docker-compose ps

# Check logs
docker-compose logs

# Test services
curl http://localhost:8000/docs      # Backend
curl http://localhost:7880/info      # LiveKit
```

---

## 📊 Comparison: Docker vs Direct Install

| Aspect | Docker | Direct Install |
|--------|--------|-----------------|
| Setup Time | 10 min | 20 min |
| Complexity | Very Simple | Medium |
| Dependency Issues | None | Possible |
| Maintenance | Easy | Complex |
| Scaling | Easy | Hard |
| **Recommendation** | **✅ YES** | For dev only |

---

## 🔄 Common Operations

### View Logs
```bash
docker-compose logs -f                    # All services
docker-compose logs -f backend            # Backend only
docker-compose logs -f voice-agent        # Voice agent only
docker-compose logs -f livekit            # LiveKit only
docker-compose logs -f frontend           # Frontend only
```

### Stop Services
```bash
docker-compose down
```

### Restart Services
```bash
docker-compose restart
```

### Restart Specific Service
```bash
docker-compose restart backend
docker-compose restart voice-agent
```

### View Running Containers
```bash
docker-compose ps
```

### Update Code
```bash
# Pull latest from GitHub
git pull

# Rebuild and restart
docker-compose up -d --build
```

---

## ⚠️ Troubleshooting

### Services Not Starting?
```bash
# Check logs
docker-compose logs

# Common issue: Port already in use
# Change port in docker-compose.yml or stop other services

# Restart everything
docker-compose down
docker-compose up -d
```

### Cannot Access Frontend?
```bash
# Check if container is running
docker-compose ps

# Verify port mapping
docker-compose logs frontend

# Check firewall
# Make sure NSG allows port 3000 inbound

# Test locally first
ssh azureuser@your-vdi-ip
curl http://localhost:3000
```

### API Keys Not Working?
```bash
# Verify .env file has keys
cat .env | grep API_KEY

# Restart backend to pick up new keys
docker-compose restart backend

# Check backend logs
docker-compose logs backend
```

### Out of Disk Space?
```bash
# Check disk usage
df -h

# Clean up Docker
docker system prune -a
docker volume prune

# Or expand disk in Azure portal
```

---

## 📈 Performance Tuning

### Recommended Azure VDI Size

```
Development/Testing:
  - Standard_B2s: 2 cores, 4GB RAM, $30-50/month

Production:
  - Standard_D2s: 2 cores, 8GB RAM, $100-150/month
  - Standard_D4s: 4 cores, 16GB RAM, $200-300/month
```

### Monitor Performance
```bash
# Check Docker resource usage
docker stats

# Check system resources
free -h              # Memory
df -h                # Disk
top                  # CPU
```

---

## 🔒 Security Best Practices

### 1. Secure API Keys
```bash
# Don't hardcode in docker-compose.yml
# Use .env file (in .gitignore)
# Consider Azure Key Vault for production
```

### 2. Restrict Network Access
```bash
# Limit SSH to specific IPs
# Limit ports to specific networks in NSG
```

### 3. Use SSL/TLS for Production
```bash
# Add Nginx reverse proxy with SSL
# Use Azure Application Gateway
```

### 4. Regular Updates
```bash
# Keep images updated
docker-compose build --no-cache
docker-compose up -d
```

---

## 📞 Quick Reference Commands

```bash
# SSH to VDI
ssh azureuser@your-vdi-ip

# Get public IP
curl ifconfig.me

# Initial deployment
cd ai-interview-agent
./deploy-azure.sh
nano .env  # Add API keys

# View status
docker-compose ps

# View logs
docker-compose logs -f

# Stop all
docker-compose down

# Restart all
docker-compose restart

# Update code
git pull
docker-compose up -d --build

# Test services
curl http://localhost:8000/docs
curl http://localhost:7880/info
```

---

## ✅ Post-Deployment Checklist

- [ ] Azure VDI provisioned with Ubuntu 22.04 LTS
- [ ] SSH access working
- [ ] Ran `./deploy-azure.sh` successfully
- [ ] Edited `.env` with API keys
- [ ] Configured NSG firewall rules
- [ ] All Docker containers running (`docker-compose ps`)
- [ ] Frontend accessible at `http://your-ip:3000`
- [ ] Backend API working at `http://your-ip:8000/docs`
- [ ] LiveKit responding at `http://your-ip:7880/info`
- [ ] Tested with sample interview

---

## 🎯 Next Steps

1. **Provision Azure VDI**
   - Ubuntu 22.04 LTS
   - Minimum: Standard_B2s (2 cores, 4GB)
   - Recommended: Standard_D2s (2 cores, 8GB)

2. **Deploy**
   ```bash
   git clone https://github.com/madhu9738/ai-interview-agent.git
   cd ai-interview-agent
   ./deploy-azure.sh
   ```

3. **Configure**
   ```bash
   nano .env  # Add your API keys
   ```

4. **Access**
   ```
   http://<your-vdi-public-ip>:3000
   ```

5. **Monitor**
   ```bash
   docker-compose logs -f
   docker stats
   ```

---

## 📚 Full Documentation

- **Azure Deployment**: `AZURE_VDI_DEPLOYMENT.md` (full guide)
- **Setup Guide**: `SETUP_COMPLETE.md`
- **Version Info**: `VERSION_MANAGEMENT.md`
- **GitHub**: https://github.com/madhu9738/ai-interview-agent

---

## 🎉 You're Ready!

**Total Time to Production**: ~15 minutes

**Command to Start**:
```bash
./deploy-azure.sh
```

**Questions?** Check `AZURE_VDI_DEPLOYMENT.md` for detailed troubleshooting.

---

**Generated**: April 8, 2026  
**Status**: ✅ Ready for Azure VDI deployment  
**Recommendation**: Docker Compose (Easiest & Best)
