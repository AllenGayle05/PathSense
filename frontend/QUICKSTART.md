# 🚀 PathSense Frontend - Quick Start Guide

## Getting Started in 3 Steps

### Step 1: Install Dependencies
```bash
cd frontend
npm install --legacy-peer-deps
```

### Step 2: Start Backend (in separate terminal)
```bash
cd backend
python app.py
```

### Step 3: Start Frontend (in another terminal)
```bash
cd frontend
npm run dev
```

The frontend will automatically open at `http://localhost:5173/`

---

## 📍 Navigation

| Page | URL | Purpose |
|------|-----|---------|
| Home | `/` | Dashboard with features & CTA buttons |
| Upload Video | `/upload` | Upload video for detection |
| Live Webcam | `/webcam` | Live camera feed detection |
| System Status | `/status` | Check backend & model status |

---

## 🎯 What to Test

### 1. **Home Page** ✓
- See gradient background
- View feature cards
- Click "Upload Video" or "Start Live Camera" buttons

### 2. **Upload Video** ✓
- Select a video file (MP4, WebM, etc.)
- Click "Start Detection"
- See processing message: "Processing video... Listen for audio alerts"
- Wait for backend to process

### 3. **Live Webcam** ✓
- Click "Enable Camera"
- Allow browser camera permission
- See live video feed
- Camera status: ON/OFF
- Detection status: READY/INACTIVE

### 4. **System Status** ✓
- Check if backend is "Running" or "Stopped"
- See model status: "Loaded"
- See audio alerts: "Enabled"
- Auto-refreshes every 5 seconds

---

## 📁 Important Files

```
frontend/
├── src/
│   ├── App.jsx                 # Main routing
│   ├── pages/Home.jsx          # Home page
│   ├── pages/UploadVideo.jsx   # Video upload
│   ├── pages/LiveWebcam.jsx    # Camera detection
│   ├── pages/Status.jsx        # System status
│   ├── components/Navbar.jsx   # Navigation
│   ├── components/Footer.jsx   # Footer
│   └── index.css               # Tailwind styles
├── tailwind.config.js          # Tailwind configuration
└── vite.config.js              # Vite configuration
```

---

## 🎨 Design Highlights

✅ **Modern UI**
- Gradient backgrounds (Blue → Purple → Pink)
- Card-based layout with shadows
- Smooth animations and transitions

✅ **Accessibility**
- Large, readable fonts
- High contrast colors
- Clear, large buttons
- Responsive mobile design

✅ **Dashboard Style**
- Status cards with indicators
- Clean information display
- Intuitive navigation

---

## 🔧 Tailwind CSS Setup

✅ **Configuration Complete**
- `tailwind.config.js` includes all src files
- `index.css` has all @tailwind directives
- `postcss.config.js` configured correctly
- Build output CSS: 18.08 kB (includes all Tailwind utilities)

**Result**: All styles are now applied! ✨

---

## 🐛 If Something Goes Wrong

### Styles Not Showing?
```bash
# Clear node_modules and reinstall
rm -r node_modules
npm install --legacy-peer-deps
npm run build  # Check if CSS size increases
```

### Backend Not Responding?
```bash
# Make sure backend is running
cd backend
python app.py
# Should see: "Uvicorn running on http://127.0.0.1:8000"
```

### Port Already in Use?
```bash
# For frontend on different port:
npm run dev -- --port 5174

# For backend on different port:
python app.py --port 8001
# Then update frontend API calls to 8001
```

---

## 📊 Build Information

### Development
```bash
npm run dev
```
- Starts Vite dev server
- Auto-reloads on file changes
- Source maps enabled

### Production Build
```bash
npm run build
```
- Optimized output in `dist/` folder
- CSS size: 18.08 kB (with all Tailwind utilities)
- JavaScript: 282.37 kB (compressed: 90.50 kB)

---

## 🔗 Useful Links

- **Frontend**: http://localhost:5173
- **Backend**: http://127.0.0.1:8000
- **API Docs**: http://127.0.0.1:8000/docs (Swagger UI)
- **Vite Docs**: https://vitejs.dev
- **React Docs**: https://react.dev
- **Tailwind Docs**: https://tailwindcss.com

---

## ✨ Features Implemented

✅ Home page with hero section
✅ Upload video interface
✅ Live webcam detection
✅ System status dashboard
✅ Persistent navbar with routing
✅ Responsive mobile design
✅ Tailwind CSS styling
✅ Dark-colored footer
✅ Status cards with indicators
✅ Accessibility best practices

---

## 📝 Next Steps

1. Verify backend is running (`/docs` endpoint)
2. Start frontend with `npm run dev`
3. Test video upload feature
4. Test webcam feature
5. Check system status page
6. Review console for any errors

---

**Ready to demo! 🎉**

For more details, see `FRONTEND_README.md`
