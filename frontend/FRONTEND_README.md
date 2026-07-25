# PathSense Frontend

AI-powered assistive system for safe walking on uneven paths. Modern React-based frontend for detecting potholes and hazards with real-time voice guidance.

## 🚀 Project Overview

PathSense helps visually impaired users navigate safely by:
- Detecting potholes and hazards using YOLOv8 AI
- Providing real-time voice alerts
- Supporting video upload and live webcam detection
- Displaying system status and detection results

## 📋 Tech Stack

- **Framework**: React 19 with Vite
- **Styling**: Tailwind CSS 3
- **Routing**: React Router v6
- **HTTP Client**: Axios
- **Icons**: Lucide React
- **Backend**: FastAPI (Python)

## 📁 Project Structure

```
frontend/
├── src/
│   ├── components/
│   │   ├── Navbar.jsx          # Navigation bar (sticky, responsive)
│   │   ├── Footer.jsx          # Footer component
│   │   └── StatusCard.jsx      # Status display cards
│   ├── pages/
│   │   ├── Home.jsx            # Hero section & features
│   │   ├── UploadVideo.jsx     # Video upload interface
│   │   ├── LiveWebcam.jsx      # Live camera detection
│   │   └── Status.jsx          # System status dashboard
│   ├── App.jsx                 # Main routing component
│   ├── main.jsx                # React entry point
│   └── index.css               # Global styles (Tailwind)
├── index.html                  # HTML template
├── vite.config.js              # Vite configuration
├── tailwind.config.js          # Tailwind CSS config
├── postcss.config.js           # PostCSS config
├── package.json                # Dependencies
└── public/                     # Static assets
```

## 🎯 Pages & Features

### 1. **Home Page** (`/`)
- Hero section with gradient background
- Feature cards highlighting capabilities
- Action buttons for upload and live camera
- "How It Works" section explaining the process
- Call-to-action section

### 2. **Upload Video** (`/upload`)
- File input for video selection
- Video file validation
- Start detection button
- Processing status messages
- Backend integration with `/start-video` endpoint
- Informational cards about the process

### 3. **Live Webcam** (`/webcam`)
- Enable/Disable camera button
- Live video feed preview
- Camera permission handling
- Status indicators (Camera ON/OFF, Detection READY/INACTIVE)
- Future phase information for backend integration
- Instructions for proper camera setup

### 4. **System Status** (`/status`)
- Real-time backend status checking
- Model status (YOLOv8 Loaded)
- Audio alerts status
- Video upload mode status
- System information (Framework, Version, etc.)
- Available API endpoints
- Troubleshooting guide
- Auto-refresh every 5 seconds

### 5. **Navbar** (Persistent)
- Gradient background (Blue → Purple)
- Logo with "PathSense" branding
- Navigation links (Home, Upload Video, Live Webcam, Status)
- Mobile responsive with hamburger menu
- Smooth transitions and hover effects

### 6. **Footer**
- About section
- Quick links
- Technology stack information
- Copyright notice

## 🛠️ Installation & Setup

### Prerequisites
- Node.js 16+ installed
- npm or yarn package manager
- FastAPI backend running at `http://127.0.0.1:8000`

### Install Dependencies

```bash
cd frontend
npm install --legacy-peer-deps
```

The `--legacy-peer-deps` flag is needed due to React 19 compatibility with lucide-react 0.263.1.

### Development Server

Start the Vite development server:

```bash
npm run dev
```

The app will open automatically at `http://localhost:5173/`

### Production Build

Create an optimized production build:

```bash
npm run build
```

Preview the production build locally:

```bash
npm run preview
```

## 🎨 Design Features

### Color Scheme
- **Primary Gradient**: Blue → Purple → Pink
- **Accent Colors**: Green (success), Red (error), Yellow (warning)
- **Dark Theme**: Gray 900 footer, light gray backgrounds

### Typography
- **Headings**: Bold, large (4xl-7xl)
- **Body**: Clean, readable fonts
- **Font Family**: System UI fonts (Segoe UI, Roboto, etc.)

### Accessibility
- High contrast colors for readability
- Large, clear buttons (min 3px padding)
- Semantic HTML elements
- Proper ARIA labels on interactive elements
- Responsive design for mobile and desktop
- Clear visual feedback on interactions

### Components Styling
- **Cards**: Rounded corners, shadows, hover effects
- **Buttons**: Gradient backgrounds, smooth transitions
- **Forms**: Clear labels, proper spacing
- **Status Indicators**: Color-coded (green/red dots)
- **Icons**: Large, clear, from Lucide React library

## 🔄 Backend Integration

### API Communication

The frontend communicates with the FastAPI backend at: `http://127.0.0.1:8000`

### Current Endpoints Used

```
POST /start-video
  - Initiates video processing for hazard detection
  - Backend handles audio alerts internally
  - No file upload in current implementation

GET /docs
  - Interactive Swagger API documentation
```

### Future Endpoints (Phase 2)

```
POST /stream-frames
  - Stream webcam frames for real-time detection
  - Receive detection results in real-time
```

## 🚨 Common Issues & Troubleshooting

### Styles Not Applied (Tailwind CSS)

**Problem**: UI looks plain, no colors or styling

**Solution**:
1. Ensure `tailwind.config.js` has correct content paths
2. Check `index.css` has `@tailwind` directives
3. Rebuild: `npm run build`
4. Clear browser cache: Ctrl+Shift+Delete

### Backend Not Connecting

**Problem**: "Backend is not running" message appears

**Solution**:
1. Start the backend: `python backend/app.py`
2. Verify it runs at `http://127.0.0.1:8000`
3. Check `/docs` endpoint for Swagger UI
4. Ensure no firewall blocks localhost connections

### Camera Permission Denied

**Problem**: "Camera not available" error on Live Webcam page

**Solution**:
1. Check browser camera permissions in settings
2. Allow camera access when prompted
3. Try a different browser
4. Ensure camera hardware is functional

### No Audio Alerts

**Problem**: No sound during video detection

**Solution**:
1. Check system volume (not muted)
2. Verify speakers/headphones work
3. Backend must be running
4. Check backend logs for audio errors

## 🧪 Testing

### Manual Testing Checklist

- [ ] Home page loads with gradient background
- [ ] Navigation works between all pages
- [ ] Upload Video: Select video file, click "Start Detection"
- [ ] Live Webcam: Enable camera, see live feed
- [ ] System Status: Shows "Running" when backend is active
- [ ] Mobile responsive: Test on small screens
- [ ] Dark mode: Check if available (can be added)
- [ ] Accessibility: Test with keyboard navigation

### Browser Compatibility

Tested on:
- Chrome/Chromium 90+
- Firefox 88+
- Safari 14+
- Edge 90+

## 📦 Dependencies Overview

| Package | Version | Purpose |
|---------|---------|---------|
| react | ^19.2.3 | Core framework |
| react-dom | ^19.2.3 | DOM rendering |
| react-router-dom | ^6.20.0 | Page routing |
| axios | ^1.13.2 | HTTP requests |
| lucide-react | ^0.263.1 | Icon library |
| vite | ^7.3.0 | Build tool |
| tailwindcss | ^3.4.19 | CSS framework |
| @vitejs/plugin-react | ^4.2.0 | Vite React plugin |

## 🔐 Security Notes

- Frontend only opens camera with user permission
- Video upload validated client-side before sending
- No sensitive data stored in localStorage (by default)
- All HTTP requests go to localhost backend
- CORS handled by backend

## 📝 Development Guidelines

### Component Structure
```jsx
import { useState } from 'react'
import { SomeIcon } from 'lucide-react'

export default function ComponentName() {
  const [state, setState] = useState('')

  return (
    <div className="p-4">
      {/* Content with Tailwind classes */}
    </div>
  )
}
```

### Styling Conventions
- Use Tailwind utility classes
- Combine classes with consistent spacing
- Use custom classes from `index.css` for repeated patterns
- Maintain color consistency with primary gradient

### Naming Conventions
- **Components**: PascalCase (`Navbar.jsx`)
- **Pages**: PascalCase (`Home.jsx`)
- **CSS Classes**: kebab-case (Tailwind default)
- **Variables**: camelCase (`videoFile`, `isLoading`)

## 🚀 Future Enhancements

- [ ] Dark mode toggle
- [ ] Multi-language support
- [ ] Detection history/logging
- [ ] Real-time frame streaming for webcam
- [ ] Video playback with hazard annotations
- [ ] Session recording
- [ ] User preferences (audio volume, detection sensitivity)
- [ ] Backend health metrics visualization
- [ ] Advanced analytics dashboard

## 📞 Support & Documentation

- **Backend Swagger**: `http://127.0.0.1:8000/docs`
- **Frontend**: `http://localhost:5173`
- **Issues**: Check System Status page for diagnostics

## 📄 License

Part of the PathSense assistive technology project.

---

**Last Updated**: December 27, 2025
**Frontend Version**: 1.0.0
**React Version**: 19.2.3
**Vite Version**: 7.3.0
