# 🚀 Azure VDI Deployment - Master Guide

## TL;DR - Start Here

**Recommendation**: Docker + Docker Compose (Easiest & Best)

**Time to Production**: 15 minutes

**Command**:
```bash
./deploy-azure.sh
```

---

## 📦 What You Get

### 4 Docker Deployment Files
1. **Dockerfile** - Docker image with all dependencies
2. **docker-compose.yml** - Orchestrates all 4 services
3. **deploy-azure.sh** - Automated deployment script
4. **livekit.yaml** - LiveKit configuration

### 3 Documentation Guides
1. **AZURE_QUICK_START.md** ← Best for quick setup
2. **AZURE_VDI_DEPLOYMENT.md** ← For detailed help
3. **AZURE_DEPLOYMENT_SUMMARY.txt** ← Overview

---

## 🎯 Why Docker?

| Reason | Benefit |
|--------|---------|
| **No Conflicts** | All dependencies isolated |
| **Reproducible** | Same setup every time |
| **Easy Maintenance** | Update with `docker-compose pull` |
| **Production Ready** | Used in production globally |
| **Azure Native** | Works perfectly on Azure VDI |
| **Single Command** | Deploy with one script |

---

## 🚀 Azure VDI Setup - 3 Steps

### Step 1: Provision Azure VDI
```
- OS: Ubuntu 22.04 LTS
- Size: Standard_B2s (2 cores, 4GB RAM)
- Disk: 30GB total
- Enable Public IP
```

### Step 2: Run Deployment
```bash
ssh azureuser@your-vdi-public-ip
git clone https://github.com/madhu9738/ai-interview-agent.git
cd ai-interview-agent
chmod +x deploy-azure.sh
./deploy-azure.sh
```

### Step 3: Configure & Access
```bash
nano .env              # Add your API keys
# Then open in browser:
http://<your-vdi-public-ip>:3000
```

---

## 📋 Quick Deployment Checklist

- [ ] Azure VDI provisioned with Ubuntu 22.04 LTS
- [ ] SSH access working
- [ ] Ran `./deploy-azure.sh`
- [ ] Edited `.env` with API keys
- [ ] Configured Azure NSG for ports: 3000, 8000, 7880-7881
- [ ] Verified containers running: `docker-compose ps`
- [ ] Tested frontend: `http://your-ip:3000`
- [ ] Tested backend: `http://your-ip:8000/docs`
- [ ] Tested LiveKit: `http://your-ip:7880/info`

---

## 🔧 Common Commands

```bash
# View status
docker-compose ps

# View logs
docker-compose logs -f

# View specific service logs
docker-compose logs -f backend

# Stop all services
docker-compose down

# Restart all services
docker-compose restart

# Restart specific service
docker-compose restart backend

# Update code and rebuild
git pull
docker-compose up -d --build

# Check resource usage
docker stats

# Free disk space
docker system prune -a
```

---

## ⚠️ Important: Configure Azure NSG Firewall

Add these inbound rules to your Network Security Group:

```
Port 3000  - Frontend (TCP)
Port 8000  - Backend API (TCP)
Port 7880  - LiveKit WebSocket (TCP)
Port 7881  - LiveKit RTP (TCP)
```

Or use Azure CLI:
```bash
az network nsg rule create --resource-group YourGroup --nsg-name YourNSG \
  --name AllowFrontend --priority 100 --direction Inbound --protocol Tcp \
  --destination-port-ranges 3000 --access Allow
```

---

## 📚 Documentation Structure

```
AZURE_README.md                  ← You are here
├── AZURE_QUICK_START.md         (10 KB) - Quick 3-step guide
├── AZURE_VDI_DEPLOYMENT.md      (15 KB) - Complete guide
└── AZURE_DEPLOYMENT_SUMMARY.txt (13 KB) - Overview & reference

Docker Files:
├── Dockerfile                   (695 B)
├── docker-compose.yml           (2.8 KB)
├── deploy-azure.sh              (5.2 KB) ← Run this!
└── livekit.yaml                 (275 B)
```

---

## 🎯 Deployment Decision Tree

**Docker + deploy-azure.sh?**
- ✅ Want easiest setup
- ✅ Want production-ready
- ✅ Want all-in-one solution
→ **Use deploy-azure.sh**

**Manual Docker Setup?**
- ✅ Want to understand each step
- ✅ Want fine-grained control
→ **Follow AZURE_VDI_DEPLOYMENT.md → Option 1**

**Direct Linux Install?**
- ✅ Docker not allowed
- ✅ Want native performance
→ **Follow SETUP_COMPLETE.md**

---

## 🆘 Quick Troubleshooting

### Docker permission denied
```bash
sudo usermod -aG docker $USER
newgrp docker
```

### Container won't start
```bash
docker-compose logs backend
# Check error message and fix
```

### Cannot access services
```bash
# 1. Check containers running
docker-compose ps

# 2. Check firewall (NSG) in Azure portal
# 3. Use public IP, not localhost
# 4. Wait 10-15 seconds for services to start
```

### Out of disk space
```bash
docker system prune -a
df -h
```

---

## 📊 Azure VDI Sizing

| Use Case | Size | CPU | RAM | Cost |
|----------|------|-----|-----|------|
| Dev/Test | B2s | 2 | 4GB | $30-50/mo |
| Small Prod | D2s | 2 | 8GB | $100-150/mo |
| Med Prod | D4s | 4 | 16GB | $200-300/mo |

---

## ✅ What Gets Deployed

All in Docker containers (isolated & safe):

```
Frontend (Port 3000)
  ├─ React 19.2.4
  ├─ Node.js 25.2.1
  └─ Auto-restart

Backend API (Port 8000)
  ├─ FastAPI 0.128.5
  ├─ Python 3.10.13
  ├─ All dependencies frozen
  └─ Health checks enabled

Voice Agent
  ├─ Python 3.10.13
  ├─ Groq, Cartesia integrations
  └─ Auto-restart

LiveKit Server (Port 7880-7881)
  ├─ WebRTC media server 1.10.0
  ├─ Room management
  └─ Auto-restart
```

All services:
- Auto-restart on failure
- Health checks enabled
- Persistent volumes
- Network isolation

---

## 🎓 Learning Path

1. **First time?**
   - Read this file (AZURE_README.md) - 2 min
   - Read AZURE_QUICK_START.md - 5 min
   - Run deploy-azure.sh - 10 min

2. **Need details?**
   - Read AZURE_VDI_DEPLOYMENT.md - 15 min

3. **Troubleshooting?**
   - Check AZURE_DEPLOYMENT_SUMMARY.txt
   - Check AZURE_VDI_DEPLOYMENT.md → Troubleshooting

---

## 🚀 Ready to Deploy?

### Option 1: Automated (Recommended)
```bash
./deploy-azure.sh
```

### Option 2: Manual Steps
See AZURE_VDI_DEPLOYMENT.md → Option 1

### Option 3: Direct Linux
See SETUP_COMPLETE.md

---

## 📞 Support Files

| Need | File |
|------|------|
| Quick start | AZURE_QUICK_START.md |
| Full details | AZURE_VDI_DEPLOYMENT.md |
| Reference | AZURE_DEPLOYMENT_SUMMARY.txt |
| This overview | AZURE_README.md |
| General setup | SETUP_COMPLETE.md |
| Versions | VERSION_MANAGEMENT.md |

---

## ✨ Key Features

✅ **15-Minute Deployment** - From Azure VDI to production  
✅ **Docker Isolation** - No system dependency conflicts  
✅ **Auto-Restart** - Services restart on failure  
✅ **Health Checks** - Verify services are working  
✅ **Persistent Data** - Runtime data survives restarts  
✅ **Easy Scaling** - Update docker-compose.yml and restart  
✅ **Production Ready** - Used by enterprises globally  

---

## 🎯 Next Steps

1. ✅ You have all deployment files
2. 📖 Read AZURE_QUICK_START.md (5 min)
3. 🚀 Run `./deploy-azure.sh` (10 min)
4. ⚙️ Configure `.env` (1 min)
5. 🌐 Open http://your-vdi-ip:3000 (Done!)

---

## 📝 Summary

| Aspect | Details |
|--------|---------|
| Recommended | Docker + deploy-azure.sh |
| Time to Production | 15 minutes |
| Deployment Command | `./deploy-azure.sh` |
| Access URL | `http://<your-vdi-public-ip>:3000` |
| Documentation | AZURE_QUICK_START.md |
| Status | ✅ Ready to deploy |

---

## 🎉 You're All Set!

All files prepared for Azure VDI deployment.

**Start now**: `./deploy-azure.sh`

**Questions?** Check AZURE_QUICK_START.md

**Deploy!** 🚀
