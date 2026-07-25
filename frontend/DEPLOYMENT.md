# 🚀 PathSense Frontend - Deployment Guide

## Production Build & Deployment

### Step 1: Create Production Build

```bash
cd frontend
npm run build
```

This creates a `dist/` folder with optimized files:
- `index.html` - HTML template
- `assets/index-[hash].css` - Minified Tailwind CSS
- `assets/index-[hash].js` - Bundled React app

### Step 2: Local Testing

Test the production build locally:

```bash
npm run preview
```

Access at: http://localhost:4173

### Step 3: Deploy to Server

Choose one of the following methods:

#### Option A: Static File Server (Easiest)

1. Copy the `dist/` folder contents to your web server
2. Configure server to serve `index.html` for all routes (important for SPA!)
3. Example (Nginx):

```nginx
server {
    listen 80;
    root /var/www/pathsense-frontend;
    index index.html;

    location / {
        try_files $uri $uri/ /index.html;
    }

    location /assets/ {
        expires 1y;
        add_header Cache-Control "public, immutable";
    }
}
```

#### Option B: Node.js Server

1. Install serve:
```bash
npm install -g serve
```

2. Serve the dist folder:
```bash
serve -s dist -l 3000
```

#### Option C: Docker

Create `Dockerfile`:

```dockerfile
FROM node:18-alpine AS build
WORKDIR /app
COPY package*.json ./
RUN npm install --legacy-peer-deps
COPY . .
RUN npm run build

FROM nginx:alpine
COPY --from=build /app/dist /usr/share/nginx/html
COPY nginx.conf /etc/nginx/conf.d/default.conf
EXPOSE 80
CMD ["nginx", "-g", "daemon off;"]
```

Create `nginx.conf`:

```nginx
server {
    listen 80;
    location / {
        root /usr/share/nginx/html;
        try_files $uri $uri/ /index.html;
    }
}
```

Build and run:

```bash
docker build -t pathsense-frontend .
docker run -p 80:80 pathsense-frontend
```

---

## Environment Configuration

### Update API Endpoint

If backend is not on localhost, update API calls:

**File**: `src/pages/UploadVideo.jsx` and `src/pages/Status.jsx`

Replace:
```javascript
axios.post('http://127.0.0.1:8000/start-video', null)
axios.get('http://127.0.0.1:8000/docs')
```

With your production backend URL:
```javascript
axios.post('https://your-backend.com/start-video', null)
axios.get('https://your-backend.com/docs')
```

Or use environment variables (create `.env.local`):

```env
VITE_API_BASE_URL=https://your-backend.com
```

Then update code:
```javascript
const API_BASE = import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000'
axios.post(`${API_BASE}/start-video`, null)
```

---

## Performance Optimization

### Current Metrics

```
CSS:     18.08 kB → 3.88 kB (gzip)
JS:      282.37 kB → 90.50 kB (gzip)
HTML:    0.40 kB → 0.27 kB (gzip)
Total:   ~95 kB gzipped
```

### Further Optimization

1. **Enable Gzip compression** on server
2. **Add caching headers** (1 year for assets)
3. **Use CDN** for assets
4. **Lazy load pages** with React.lazy()
5. **Code splitting** with dynamic imports

Example (Vite):
```javascript
// Lazy load pages
const Home = lazy(() => import('./pages/Home'))
const Status = lazy(() => import('./pages/Status'))

// Wrap with Suspense in routes
<Suspense fallback={<div>Loading...</div>}>
  <Route path="/" element={<Home />} />
</Suspense>
```

---

## Security Checklist

✅ **CORS Configuration**
- Backend should allow frontend origin
- Example (FastAPI):
```python
from fastapi.middleware.cors import CORSMiddleware

app.add_middleware(
    CORSMiddleware,
    allow_origins=["https://your-frontend.com"],
    allow_methods=["*"],
    allow_headers=["*"],
)
```

✅ **HTTPS/SSL**
- Use HTTPS in production
- Get SSL certificate (Let's Encrypt is free)

✅ **Headers**
- Set security headers (Nginx/Express)
- Content Security Policy
- X-Frame-Options

✅ **Input Validation**
- Validate files on client (already done)
- Backend should also validate

✅ **Secrets**
- Don't commit API keys
- Use environment variables
- Never expose credentials

---

## Monitoring & Maintenance

### Check Frontend Health

Monitor:
1. Page load times
2. Error rates
3. User behavior
4. Browser compatibility

Tools:
- Google Analytics
- Sentry for error tracking
- Web Vitals monitoring

### Update Dependencies

```bash
# Check for updates
npm outdated

# Update all packages
npm update

# Update specific package
npm update react@latest
```

### Regular Backups

- Backup source code
- Backup build artifacts
- Keep git history clean

---

## Troubleshooting Deployment

### Issue: Blank Page After Deploy

**Solution**:
1. Check `index.html` is served for all routes
2. Verify CSS/JS assets load (check Network tab)
3. Check console for JavaScript errors

### Issue: 404 on Route Changes

**Solution**:
- Configure server to serve `index.html` for all routes
- React Router handles client-side routing

### Issue: Slow Load Times

**Solution**:
1. Enable gzip compression on server
2. Add caching headers
3. Use CDN for assets
4. Lazy load components

### Issue: CORS Errors

**Solution**:
- Configure backend CORS middleware
- Ensure API URL is correct
- Check browser console for details

---

## Rollback Procedure

If something goes wrong:

```bash
# Keep previous build
mv dist dist-backup-$(date +%Y%m%d_%H%M%S)

# Rollback to previous version
git checkout previous-commit
npm run build
# Deploy dist/ folder
```

---

## Continuous Deployment (CD)

### GitHub Actions Example

Create `.github/workflows/deploy.yml`:

```yaml
name: Deploy Frontend

on:
  push:
    branches: [main]

jobs:
  build-and-deploy:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v3
      
      - uses: actions/setup-node@v3
        with:
          node-version: '18'
      
      - name: Install dependencies
        run: cd frontend && npm install --legacy-peer-deps
      
      - name: Build
        run: cd frontend && npm run build
      
      - name: Deploy to server
        uses: appleboy/scp-action@master
        with:
          host: ${{ secrets.HOST }}
          username: ${{ secrets.USERNAME }}
          key: ${{ secrets.PRIVATE_KEY }}
          source: "frontend/dist/*"
          target: "/var/www/pathsense"
```

---

## Post-Deployment Checklist

- [ ] Frontend loads without errors
- [ ] All pages accessible (/, /upload, /webcam, /status)
- [ ] Navigation works correctly
- [ ] Video upload functionality works
- [ ] Camera permission handling works
- [ ] Backend status shows correctly
- [ ] Responsive on mobile devices
- [ ] No console errors
- [ ] HTTPS enabled (if applicable)
- [ ] Performance acceptable (< 3s load time)

---

## Rollforward Procedure

To deploy new version:

```bash
# Get latest code
git pull origin main

# Install/update dependencies
npm install --legacy-peer-deps

# Build new version
npm run build

# Backup current version
cp -r /var/www/pathsense/dist /var/www/pathsense/dist-backup

# Deploy new build
cp -r dist/* /var/www/pathsense/

# Verify
curl http://localhost/  # Should return index.html
```

---

## Support & Updates

- Check browser console for errors
- Review Network tab for failed requests
- Monitor backend connectivity
- Keep dependencies updated
- Follow React/Vite best practices

---

**Happy deploying! 🚀**

For more information, see:
- FRONTEND_README.md
- QUICKSTART.md
- COMPLETION_SUMMARY.md
