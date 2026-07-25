<div align="center">

# 🚶‍♂️ PathSense

### *AI-Powered Intelligent Path Sensing & Obstacle Detection System*

An intelligent assistive navigation platform that leverages **Computer Vision**, **YOLO**, **FastAPI**, and **React** to detect obstacles in real time and enhance path awareness through an efficient AI inference pipeline.

![Python](https://img.shields.io/badge/Python-3.11+-3776AB?style=for-the-badge&logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=for-the-badge&logo=FastAPI&logoColor=white)
![React](https://img.shields.io/badge/React-20232A?style=for-the-badge&logo=react&logoColor=61DAFB)
![YOLO](https://img.shields.io/badge/YOLO-Computer%20Vision-red?style=for-the-badge)
![OpenCV](https://img.shields.io/badge/OpenCV-AI-green?style=for-the-badge)

[![GitHub Repository](https://img.shields.io/badge/GitHub-Repository-black?style=for-the-badge&logo=github)](https://github.com/AllenGayle05/PathSense)
[![LinkedIn](https://img.shields.io/badge/LinkedIn-Allen%20Gayle-blue?style=for-the-badge&logo=linkedin)](https://www.linkedin.com/in/allengayle/)

</div>

---

# 📖 Overview

PathSense is an **AI-driven assistive navigation system** designed to identify obstacles from live camera input and provide intelligent path awareness in real time.

The project integrates a **FastAPI backend**, **React frontend**, and **YOLO-based object detection pipeline**, enabling efficient processing of visual data with a modular and scalable architecture.

---

# ✨ Highlights

- 🎯 Real-time obstacle detection
- 🤖 YOLO-powered computer vision
- ⚡ FastAPI high-performance backend
- 🌐 Interactive React frontend
- 🎥 Live video frame processing
- 📦 Modular project architecture
- 🔄 REST API communication
- 🚀 Optimized inference workflow
- 🧩 Easy to extend and maintain

---

# 🛠 Technology Stack

| Category | Technologies |
|-----------|--------------|
| 🎨 Frontend | React, JavaScript, HTML5, CSS3 |
| ⚙ Backend | FastAPI, Python |
| 🤖 AI | YOLO |
| 👁 Computer Vision | OpenCV |
| 📊 Processing | NumPy |

---

# 🏗 Architecture

```text
               📷 Camera Input
                      │
                      ▼
             🖼 Video Frame Capture
                      │
                      ▼
          ⚡ FastAPI Backend API
                      │
                      ▼
          🤖 YOLO Object Detection
                      │
                      ▼
        📦 Detection & Frame Processing
                      │
                      ▼
          🌐 React User Interface
                      │
                      ▼
       👤 Real-Time Path Awareness
```

---

# 📂 Project Structure

```text
PathSense/
│
├── backend/
│   ├── app.py
│   ├── models/
│   ├── services/
│   ├── utils/
│   └── requirements.txt
│
├── frontend/
│   ├── src/
│   ├── public/
│   └── package.json
│
├── .gitignore
└── README.md
```

---

# 🚀 Getting Started

## 1️⃣ Clone Repository

```bash
git clone https://github.com/AllenGayle05/PathSense.git
cd PathSense
```

---

## 2️⃣ Backend Setup

Create a virtual environment

```bash
python -m venv .venv
```

Activate

**Windows**

```bash
.venv\Scripts\activate
```

Install dependencies

```bash
pip install -r backend/requirements.txt
```

Run FastAPI

```bash
uvicorn backend.app:app --reload
```

---

## 3️⃣ Frontend Setup

```bash
cd frontend
npm install
npm run dev
```

---

# 🔄 Application Workflow

```text
🎥 Camera Input
      │
      ▼
📤 Capture Video Frames
      │
      ▼
⚡ FastAPI REST API
      │
      ▼
🤖 YOLO Inference Engine
      │
      ▼
📦 Object Detection Results
      │
      ▼
🖥 React Visualization
      │
      ▼
🚶 Intelligent Path Awareness
```

---

# 🌟 Core Features

| ✔ | Feature |
|---|---------|
| ✅ | Real-time object detection |
| ✅ | Intelligent obstacle awareness |
| ✅ | Modular backend architecture |
| ✅ | High-performance REST API |
| ✅ | Efficient frame processing |
| ✅ | React-based interactive UI |
| ✅ | AI-powered detection pipeline |

---

# 💡 Future Enhancements

- 🎙 Voice-based navigation guidance
- 📍 GPS-assisted outdoor navigation
- 🧠 Advanced path planning
- 📱 Mobile application support
- ☁ Cloud deployment
- ⚙ Edge AI optimization

---

# 👨‍💻 Developer

## Allen Gayle S
🎓 **B.Tech in Artificial Intelligence & Data Science**  
Karunya Institute of Technology and Sciences, Coimbatore, India

💡 Passionate about Artificial Intelligence, Computer Vision, Full-Stack Development, and Intelligent Software Systems.

🔗 **GitHub**

https://github.com/AllenGayle05

🔗 **LinkedIn**

https://www.linkedin.com/in/allengayle/

---

<div align="center">

### ⭐ If you found this project useful, consider giving it a Star on GitHub!

**Made with ❤️ using Python, FastAPI, React & Computer Vision**

</div>
