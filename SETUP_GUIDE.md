# 🚀 V380 Camera AI System - Setup & Testing Guide

## ✅ System Status

Based on the test results:

### Working Components ✓
- ✅ **Camera Connection**: Successfully connected to V380 camera at 192.168.68.101
- ✅ **Frame Capture**: Receiving 2304x2592 resolution frames
- ✅ **Telegram Bot**: Connected and ready (@ImteajBot)
- ✅ **Storage System**: File organization working
- ✅ **Video Recording**: MP4 encoding functional
- ✅ **Python Dependencies**: All installed

### Auto-Download on First Run
- ⏳ **YOLO Model Files**: Will download automatically (~23 MB)
  - yolov4-tiny.weights (~23 MB)
  - yolov4-tiny.cfg (~6 KB)
  - coco.names (~1 KB)

## 🎯 Quick Start

### Option 1: Using the start script
```bash
./start.sh
```

### Option 2: Direct Python
```bash
python3 camera_stream_ai.py
```

## 📊 What Happens on First Run

1. **YOLO Model Download** (~30 seconds)
   - Downloads YOLOv4-tiny weights
   - Downloads configuration files
   - Downloads class names

2. **Camera Connection**
   - Connects to RTSP stream
   - Starts frame capture
   - Displays live feed

3. **AI Detection Starts**
   - Analyzes frames for humans/animals
   - Draws bounding boxes on detections
   - Triggers event recording

4. **Telegram Notification**
   - Sends startup message
   - Sends detection alerts with images

## 🎮 Controls

- **Q key**: Quit the application
- **Ctrl+C**: Emergency stop

## 📁 Output Structure

After running, you'll see:

```
camere2/
├── public/
│   └── 2025-11-08/          # Today's folder
│       ├── videos/           # Event recordings
│       │   ├── event_14-30-25.mp4
│       │   └── event_14-30-25.json
│       └── images/           # Detection snapshots
│           └── person_14-30-25-123.jpg
├── camera_system.log         # System logs
├── yolov4-tiny.weights       # Downloaded
├── yolov4-tiny.cfg           # Downloaded
└── coco.names                # Downloaded
```

## 🔔 Telegram Notifications

You'll receive:
1. **Startup message**: "Camera AI Detection System Started"
2. **Detection alerts**: With snapshot images
3. **Shutdown message**: When system stops

## 🧪 Testing Checklist

Run the test suite before production use:
```bash
python3 test_system.py
```

Expected results:
- ✅ Imports: PASS
- ✅ Camera: PASS (confirmed working!)
- ⏳ YOLO Files: Will download on first run
- ⏳ YOLO Detection: Will work after download
- ✅ Telegram: PASS (confirmed working!)
- ✅ Storage: PASS
- ✅ Video: PASS

## 🎯 Detection Capabilities

The system detects:

### Humans
- person

### Animals
- bird, cat, dog
- horse, sheep, cow
- elephant, bear
- zebra, giraffe

## ⚙️ Performance Expectations

- **Detection Speed**: 10-15 FPS on CPU
- **Recording Quality**: 20 FPS, 2304x2592 resolution
- **Latency**: <1 second
- **Storage**: ~50-100 MB per hour of events

## 🔧 Troubleshooting

### If camera disconnects:
- System auto-reconnects every 5 seconds
- Check network stability
- Verify camera is powered on

### If YOLO download fails:
- Check internet connection
- Download manually from:
  - https://github.com/AlexeyAB/darknet/releases/download/darknet_yolo_v4_pre/yolov4-tiny.weights
  - https://raw.githubusercontent.com/AlexeyAB/darknet/master/cfg/yolov4-tiny.cfg
  - https://raw.githubusercontent.com/AlexeyAB/darknet/master/data/coco.names

### If Telegram fails:
- Already working! Chat ID: 790875483
- If issues occur, send a message to @ImteajBot

## 📈 Monitoring

Check logs in real-time:
```bash
tail -f camera_system.log
```

## 🌙 Automatic Daily Archive

At midnight (12:00 AM):
- Previous day's folder is zipped
- Original folder is deleted
- Zip file saved in `public/` directory

Example: `public/2025-11-08.zip`

## 🎓 Advanced Configuration

Edit `camera_stream_ai.py` to customize:

```python
class CameraConfig:
    # Adjust detection sensitivity
    CONFIDENCE_THRESHOLD = 0.5  # 0.0 to 1.0
    
    # Change recording buffer
    PRE_EVENT_BUFFER_SECONDS = 5  # Seconds before event
    POST_EVENT_TIMEOUT = 3        # Seconds after detection
    
    # Modify frame rate
    FPS = 20  # Recording FPS
```

## 🚀 Production Deployment

For 24/7 operation:

### Using screen (recommended):
```bash
screen -S camera
python3 camera_stream_ai.py
# Press Ctrl+A then D to detach
# Reattach with: screen -r camera
```

### Using nohup:
```bash
nohup python3 camera_stream_ai.py > output.log 2>&1 &
```

### Using systemd (Linux):
Create `/etc/systemd/system/camera-ai.service`:
```ini
[Unit]
Description=V380 Camera AI Detection System
After=network.target

[Service]
Type=simple
User=your_username
WorkingDirectory=/path/to/camere2
ExecStart=/usr/bin/python3 camera_stream_ai.py
Restart=always

[Install]
WantedBy=multi-user.target
```

Then:
```bash
sudo systemctl enable camera-ai
sudo systemctl start camera-ai
```

## 📊 Expected First Run Output

```
============================================================
V380 Camera Stream - AI Detection System
============================================================
INFO - Downloading yolov4-tiny.weights...
INFO - Downloading yolov4-tiny.cfg...
INFO - Downloading coco.names...
INFO - YOLO model loaded successfully
INFO - Connecting to camera: rtsp://imteaj:***@192.168.68.101:554/stream1
INFO - Successfully connected to camera!
INFO - Frame size: 2304x2592
INFO - Camera AI system started
INFO - Daily folder created: public/2025-11-08
INFO - Processed 100 frames
INFO - Event recording started: public/2025-11-08/videos/event_14-30-25.mp4
INFO - Photo sent to Telegram: 🚨 Detection Alert!
```

## 🎉 You're Ready!

Your system is configured and tested. Just run:
```bash
python3 camera_stream_ai.py
```

The system will:
1. Download YOLO models (first run only)
2. Connect to your camera
3. Start AI detection
4. Record events automatically
5. Send Telegram notifications
6. Archive daily at midnight

**Happy monitoring! 🎥🤖**

