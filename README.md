# 🛣️ PathSense – AI-Based Assistive System for Safe Mobility on Uneven Rural Paths

![Python](https://img.shields.io/badge/Python-3.10+-blue)
![FastAPI](https://img.shields.io/badge/FastAPI-Backend-green)
![React](https://img.shields.io/badge/React-Vite-61DAFB)
![YOLOv8](https://img.shields.io/badge/YOLOv8-Object%20Detection-red)
![OpenCV](https://img.shields.io/badge/OpenCV-Computer%20Vision-orange)
![License](https://img.shields.io/badge/License-MIT-yellow)

## 📖 Overview

PathSense is an AI-powered assistive navigation system designed to improve the safety and mobility of visually impaired individuals while walking on uneven rural roads and pathways.

The system leverages a custom-trained YOLOv8 object detection model to identify potholes in real time from either a live webcam feed or uploaded video. Once a hazard is detected, the application highlights it with bounding boxes, estimates its position, and generates immediate voice alerts using text-to-speech technology, enabling users to navigate more safely.

---

## ❗ Problem Statement

Existing navigation systems primarily focus on route guidance and obstacle avoidance in urban environments. They often fail to detect ground-level hazards such as potholes commonly found on rural roads.

PathSense addresses this challenge by providing real-time hazard detection and audible alerts, helping reduce the risk of accidents caused by uneven pathways.

---

## 🎯 Objectives

- Detect potholes in real time using Computer Vision.
- Assist visually impaired users with voice-based hazard alerts.
- Support both live camera and uploaded video inputs.
- Provide accurate and responsive hazard detection.
- Build an easy-to-use web interface for accessibility.

---

# ✨ Features

- 🎥 Live Webcam Detection
- 📹 Uploaded Video Detection
- 🤖 Custom-trained YOLOv8 Model
- 🔊 Real-time Voice Alerts using pyttsx3
- 📦 FastAPI REST Backend
- ⚛️ React + Vite Frontend
- 🖼️ Real-time Bounding Box Visualization
- ⚡ Low-Latency Detection Pipeline
- 📤 Video Upload Support
- 📍 Hazard Detection and Description

---

# 🏗️ System Architecture

```
                User
                  │
        Webcam / Video Upload
                  │
                  ▼
          React + Vite Frontend
                  │
          HTTP API Requests
                  │
                  ▼
            FastAPI Backend
                  │
     ┌────────────┴────────────┐
     │                         │
YOLOv8 Object Detection   Video Processing
     │                         │
     └────────────┬────────────┘
                  │
           Hazard Detection
                  │
       Bounding Box Generation
                  │
        pyttsx3 Voice Alerts
                  │
                  ▼
          Detection Results
```

---

# ⚙️ Technology Stack

### Frontend

- React
- Vite
- JavaScript
- HTML
- CSS

### Backend

- FastAPI
- Python

### AI / Computer Vision

- YOLOv8
- OpenCV
- Ultralytics
- NumPy

### Voice Assistance

- pyttsx3

---

# 🔄 Working Pipeline

1. User opens the application.
2. Selects either:
   - Live Webcam
   - Upload Video
3. Frontend sends frames to the FastAPI backend.
4. Backend loads the custom-trained YOLOv8 model.
5. Each frame is processed for pothole detection.
6. Detected hazards are highlighted using bounding boxes.
7. Hazard information is converted into voice alerts using pyttsx3.
8. Detection results are displayed on the frontend in real time.

---

# 📂 Project Structure

```
PathSense/
│
├── backend/
│   ├── app.py
│   ├── requirements.txt
│   ├── models/
│   │   └── best.pt
│   ├── utils/
│   │   ├── audio.py
│   │   └── decision.py
│   └── uploads/
│
├── frontend/
│   ├── src/
│   ├── public/
│   ├── package.json
│   └── vite.config.js
│
└── README.md
```

---

# 🚀 Installation

## Clone Repository

```bash
git clone https://github.com/YOUR_USERNAME/PathSense.git

cd PathSense
```

---

## Backend Setup

Create Virtual Environment

```bash
python -m venv .venv
```

Activate

Windows

```bash
.venv\Scripts\activate
```

Install Dependencies

```bash
pip install -r backend/requirements.txt
```

Run Backend

```bash
uvicorn backend.app:app --reload
```

---

## Frontend Setup

```bash
cd frontend

npm install

npm run dev
```

---

# 💻 Usage

- Start the FastAPI backend.
- Launch the React frontend.
- Choose one of the following:
  - Live Webcam
  - Upload Video
- Observe real-time pothole detection with:
  - Bounding Boxes
  - Voice Alerts
  - Hazard Identification

---

# 📸 Screenshots

Add screenshots here.

Example:

```
Home Page

Detection Screen

Uploaded Video Detection

Bounding Box Output
```

---

# 🔮 Future Enhancements

- Multi-hazard detection (stones, cracks, open drains, speed breakers)
- Distance estimation for detected hazards
- Mobile application support
- GPS-assisted navigation
- Edge deployment on embedded devices
- Cloud-based analytics dashboard

---

# 🤝 Contributing

Contributions, improvements, and suggestions are welcome.

Fork the repository and create a pull request.

---

# 👨‍💻 Author

**Allen Gayle**

B.Tech Artificial Intelligence and Data Science

Karunya Institute of Technology and Sciences

LinkedIn: [https://linkedin.com/in/YOUR_PROFILE](https://www.linkedin.com/in/allengayle/)

---

# 📄 License

This project is licensed under the MIT License.
