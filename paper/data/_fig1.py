import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch
plt.rcParams.update({"font.family":"serif","font.serif":["Times New Roman","DejaVu Serif"],
                     "savefig.dpi":400,"savefig.bbox":"tight"})
BLUE,AQUA,ORANGE,VIOLET,INK,MUTE="#2a78d6","#1baf7a","#eb6834","#4a3aa7","#0b0b0b","#52514e"
fig,ax=plt.subplots(figsize=(7.16,2.75)); ax.set_xlim(0,100); ax.set_ylim(-4,47); ax.axis("off")

def box(x,y,w,h,title,body,edge,fs=6.4):
    ax.add_patch(FancyBboxPatch((x,y),w,h,boxstyle="round,pad=0.30,rounding_size=1.1",
                 linewidth=1.0,edgecolor=edge,facecolor="white",zorder=2))
    ax.text(x+w/2,y+h-2.5,title,ha="center",va="top",fontsize=6.9,color=INK,zorder=3,weight="bold")
    ax.text(x+w/2,y+h-6.2,body,ha="center",va="top",fontsize=fs,color=MUTE,zorder=3,linespacing=1.4)
def arrow(x1,y1,x2,y2,color=MUTE):
    ax.add_patch(FancyArrowPatch((x1,y1),(x2,y2),arrowstyle="-|>",mutation_scale=7.5,
                 linewidth=0.9,color=color,zorder=1,shrinkA=0,shrinkB=0))

# client lane (top)
ax.text(1.5,43.6,"CLIENT   React / browser",fontsize=6.4,color=BLUE,weight="bold")
box(1.5,26.0,21,15.5,"Camera capture","getUserMedia\ncanvas → JPEG q=0.75\nsetInterval 110 ms",BLUE)
box(59.5,26.0,18.5,15.5,"Guidance stabiliser","hold 900 ms / 7 misses\nedge-triggered\nde-duplication",VIOLET)
box(81.5,26.0,17.5,15.5,"Speech output","Web Speech API\n(server path: pyttsx3\n→ WAV, 150 wpm)",ORANGE)

# server lane (bottom)
ax.text(1.5,12.0,"SERVER",fontsize=6.4,color=AQUA,weight="bold")
ax.text(1.5,8.4,"FastAPI / Uvicorn\nCPU only, no CUDA",fontsize=6.0,color=MUTE,linespacing=1.4,va="top")
box(25.0,2.0,16,15.0,"POST /detect","multipart frame\ndecode (OpenCV)",AQUA)
box(43.5,2.0,18,15.0,"YOLOv8n detector","best.pt · 3.01 M param\nimgsz 640 · conf 0.35\nIoU 0.45 · max_det 500",AQUA)
box(64.0,2.0,17,15.0,"Lateral guidance","thirds rule on box\ncentroids → one of\nfive commands",AQUA)

arrow(22.5,32.0,31.0,17.4,BLUE)
ax.text(23.6,24.0,"JPEG\nframe",fontsize=6.0,color=BLUE,ha="left",va="center",linespacing=1.3)
arrow(41.0,9.5,43.5,9.5); arrow(61.5,9.5,64.0,9.5)
arrow(78.5,17.4,71.5,25.6,AQUA)
ax.text(80.0,20.6,"JSON:\ndetections\n+ guidance",fontsize=6.0,color=AQUA,ha="left",va="center",linespacing=1.3)
arrow(78.0,33.8,81.5,33.8)

ax.text(50,-3.2,"Measured on this deployment:  30–49 ms detector inference   ·   172 ms mean guidance-command lifetime   ·   1600 ms mean spoken utterance",
        ha="center",fontsize=6.2,color=MUTE,style="italic")
fig.savefig("paper/figures/fig1_architecture.png"); plt.close(fig)
print("fig1 rebuilt")
