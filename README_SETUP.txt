# 🎯 MASTER SETUP INSTRUCTIONS - Start Here!

## For Setting Up on Another Machine

**Generated**: April 8, 2026 | **All Versions Frozen** ✅

---

## 📦 What You Need to Copy

Copy these **6 files** to your new machine:

```
1. SETUP_GUIDE.md              ← Overview & quick reference
2. SETUP_COMPLETE.md           ← Detailed step-by-step guide
3. QUICK_START.sh              ← Automated setup script
4. requirements-frozen.txt     ← Frozen Python packages
5. VERSION_MANAGEMENT.md       ← Version tracking guide
6. .env                        ← Your API keys (KEEP SAFE!)
```

**Zip them together:**
```bash
zip -r AI_Interview_Setup.zip SETUP_GUIDE.md SETUP_COMPLETE.md QUICK_START.sh requirements-frozen.txt VERSION_MANAGEMENT.md .env
```

Then send to team member or transfer to new machine.

---

## 🚀 Setup on New Machine - 3 Steps

### Step 1: Prepare the Repository
```bash
# Clone the repository
git clone https://github.com/madhu9738/ai-interview-agent.git
cd ai-interview-agent

# Copy the 6 setup files here (from your zip)
# Also copy .env file with API keys
```

### Step 2: Run Automated Setup
```bash
# Make script executable
chmod +x QUICK_START.sh

# Run the setup (takes ~5-10 minutes)
./QUICK_START.sh
```

This automatically:
- ✅ Checks all prerequisites
- ✅ Creates Python virtual environment
- ✅ Installs all frozen Python packages
- ✅ Installs all npm dependencies
- ✅ Configures .env file
- ✅ Verifies complete setup

### Step 3: Start the Platform
```bash
# Start all services
./start_all.sh

# Wait for output:
# [SUCCESS] LiveKit server started on ws://localhost:7880
# [SUCCESS] Backend token server started on http://localhost:8000
# [SUCCESS] Voice agent started
# [SUCCESS] Frontend started on http://localhost:3000
```

Then open: **http://localhost:3000** ✅

---

## 📋 Frozen Versions

| Tool | Version | Frozen |
|------|---------|--------|
| **Python** | 3.10.13 | ✅ |
| **Node.js** | v25.2.1 | ✅ |
| **npm** | 11.6.2 | ✅ |
| **LiveKit** | 1.10.0 | ✅ |
| **FastAPI** | 0.128.5 | ✅ |
| **React** | 19.2.4 | ✅ |
| **Groq** | 0.37.1 | ✅ |

---

## 🔍 Verify Setup Works

```bash
# Check Python packages
source venv/bin/activate
pip list | head -10

# Check Node packages
npm list react livekit-client

# Test backend API
curl http://localhost:8000/docs

# Test LiveKit
curl http://localhost:7880/info

# Frontend should open at http://localhost:3000
```

---

## ⚠️ Common Issues & Fixes

### Issue: "Python not found"
```bash
# Install Python 3.10.13 first
# macOS: brew install python@3.10
# Ubuntu: sudo apt install python3.10
```

### Issue: "Port 3000 already in use"
```bash
# The script automatically finds next free port
# Check terminal output for actual port
```

### Issue: "npm packages missing"
```bash
cd frontend
rm -rf node_modules package-lock.json
npm install
cd ..
```

### See more: Read `SETUP_COMPLETE.md` Troubleshooting section

---

## 📖 Documentation Files

| File | Purpose | Read When |
|------|---------|-----------|
| **SETUP_GUIDE.md** | Overview & summary | First, to understand |
| **SETUP_COMPLETE.md** | Full step-by-step | Need detailed guide |
| **QUICK_START.sh** | Automated script | Want to automate |
| **VERSION_MANAGEMENT.md** | Version tracking | Managing versions |
| **requirements-frozen.txt** | Python packages | For reference |

---

## 🎯 Quick Decision Tree

```
Do you want to...?

├─ Automate everything?
│  └─ Run: ./QUICK_START.sh
│
├─ Setup manually step-by-step?
│  └─ Read: SETUP_COMPLETE.md
│
├─ Understand the versions?
│  └─ Read: VERSION_MANAGEMENT.md
│
├─ Quick overview?
│  └─ Read: SETUP_GUIDE.md
│
└─ Something else?
   └─ Check SETUP_COMPLETE.md Troubleshooting section
```

---

## ✅ Setup Checklist

- [ ] Downloaded all 6 setup files
- [ ] Copied .env with API keys
- [ ] Cloned repository on new machine
- [ ] Copied setup files to repo folder
- [ ] Ran `./QUICK_START.sh`
- [ ] No errors during setup
- [ ] Verified packages installed
- [ ] Ran `./start_all.sh`
- [ ] Frontend loads at http://localhost:3000
- [ ] Backend API works at http://localhost:8000/docs
- [ ] LiveKit responds at http://localhost:7880/info

---

## 🆘 Emergency Support

**If setup fails:**

1. Check prerequisites are installed
2. Run setup again: `./QUICK_START.sh`
3. Read troubleshooting section in `SETUP_COMPLETE.md`
4. Check GitHub: https://github.com/madhu9738/ai-interview-agent

---

## 📊 System Requirements

**Minimum:**
- RAM: 4GB
- Disk: 2GB free
- CPU: 2 cores
- Network: Stable internet

**Recommended:**
- RAM: 8GB+
- Disk: 5GB free
- CPU: 4+ cores
- Network: Fiber/Fast broadband

---

## 🎓 Learning Resources

- **FastAPI**: https://fastapi.tiangolo.com/
- **React**: https://react.dev/
- **LiveKit**: https://docs.livekit.io/
- **Python**: https://www.python.org/
- **Node.js**: https://nodejs.org/

---

## 💡 Pro Tips

1. **Keep .env Safe** - Contains sensitive API keys
2. **Use Virtual Environment** - Always activate venv
3. **Pin Versions** - These are frozen for reproducibility
4. **Document Changes** - If you update versions, update VERSION_MANAGEMENT.md
5. **Share Setup** - Give all 6 files to team members

---

## 🚀 Next Steps

**Option A: Automated (Recommended)**
```bash
./QUICK_START.sh    # Runs everything automatically
```

**Option B: Manual Setup**
```bash
# Read detailed guide
cat SETUP_COMPLETE.md | less

# Follow step-by-step instructions
```

**Option C: Manual Quick Install**
```bash
# Backend
python3 -m venv venv
source venv/bin/activate
pip install -r requirements-frozen.txt

# Frontend
cd frontend && npm install && cd ..

# Start
./start_all.sh
```

---

## 📞 Questions?

- Setup guide: `SETUP_COMPLETE.md`
- Versions: `VERSION_MANAGEMENT.md`
- Quick ref: `SETUP_GUIDE.md`
- Repository: https://github.com/madhu9738/ai-interview-agent

---

**Status**: ✅ Ready for Deployment  
**Last Updated**: April 8, 2026  
**All Versions Frozen**: Yes  
**Ready for Multiple Machines**: Yes

---

## 🎉 You're All Set!

Start with:
```bash
./QUICK_START.sh
```

Then open:
```
http://localhost:3000
```

**Happy interviewing!** 🚀
