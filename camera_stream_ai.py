#!/usr/bin/env python3
"""
V380 Camera Stream - AI Detection & Event Recording System
Monitors camera stream, detects humans/animals, records events, and sends Telegram notifications
"""

import cv2
import numpy as np
import os
import sys
from datetime import datetime, timedelta
from pathlib import Path
import threading
import time
import requests
import zipfile
import logging
from collections import deque
import json
import queue
from threading import Thread, Lock, Event

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('camera_system.log'),
        logging.StreamHandler(sys.stdout)
    ]
)
logger = logging.getLogger(__name__)


class CameraConfig:
    """Camera and system configuration"""
    CAMERA_IP = "192.168.68.101"
    CAMERA_PORT = 554
    USERNAME = "imteaj"
    PASSWORD = "12sajib34"
    
    # RTSP URL formats for V380 cameras
    RTSP_URL = f"rtsp://{USERNAME}:{PASSWORD}@{CAMERA_IP}:{CAMERA_PORT}/stream1"
    
    # Telegram Bot Configuration
    TELEGRAM_BOT_TOKEN = "2076172210:AAGAcnOAxKVwMfFAL4DzyxHRkyoEsolTrxI"
    TELEGRAM_CHAT_ID = "@ImteajBot"  # Will be updated with actual chat ID
    
    # Storage Configuration
    BASE_STORAGE_PATH = Path("public")
    
    # Detection Configuration
    CONFIDENCE_THRESHOLD = 0.5
    NMS_THRESHOLD = 0.4
    
    # Event Recording Configuration
    PRE_EVENT_BUFFER_SECONDS = 5  # Record 5 seconds before event
    POST_EVENT_TIMEOUT = 3  # Continue recording 3 seconds after last detection
    FPS = 20  # Target FPS for recording
    
    
    # Queue Configuration (OPTIMIZED)
    TELEGRAM_QUEUE_SIZE = 50  # Max pending Telegram notifications
    VIDEO_QUEUE_SIZE = 200    # Max pending video frames
    FRAME_QUEUE_SIZE = 10     # Max frames in capture queue

    # Classes to detect (COCO dataset)
    DETECT_CLASSES = {
        0: 'person',
        15: 'bird', 16: 'cat', 17: 'dog', 18: 'horse', 19: 'sheep',
        20: 'cow', 21: 'elephant', 22: 'bear', 23: 'zebra', 24: 'giraffe'
    }


class AsyncTelegramQueue:
    """Async queue for Telegram notifications to prevent blocking"""
    
    def __init__(self, bot_token, chat_id, max_size=50):
        self.bot_token = bot_token
        self.chat_id = chat_id
        self.base_url = f"https://api.telegram.org/bot{bot_token}"
        self.queue = queue.Queue(maxsize=max_size)
        self.running = False
        self.worker_thread = None
        self._get_chat_id()
    
    def _get_chat_id(self):
        """Get actual chat ID from username"""
        try:
            response = requests.get(f"{self.base_url}/getUpdates", timeout=5)
            if response.status_code == 200:
                data = response.json()
                if data.get('result'):
                    self.chat_id = data['result'][-1]['message']['chat']['id']
                    logger.info(f"Telegram chat ID: {self.chat_id}")
        except Exception as e:
            logger.warning(f"Could not get chat ID automatically: {e}")
    
    def start(self):
        """Start the async worker thread"""
        self.running = True
        self.worker_thread = Thread(target=self._worker, daemon=True)
        self.worker_thread.start()
        logger.info("✅ Telegram async queue started")
    
    def stop(self):
        """Stop the worker thread"""
        self.running = False
        if self.worker_thread:
            self.worker_thread.join(timeout=5)
        logger.info("Telegram async queue stopped")
    
    def _worker(self):
        """Worker thread that processes queue"""
        while self.running:
            try:
                item = self.queue.get(timeout=1)
                
                if item['type'] == 'photo':
                    self._send_photo_sync(item['path'], item['caption'])
                elif item['type'] == 'message':
                    self._send_message_sync(item['text'])
                
                self.queue.task_done()
                
            except queue.Empty:
                continue
            except Exception as e:
                logger.error(f"Error in Telegram worker: {e}")
    
    def _send_photo_sync(self, image_path, caption=""):
        """Synchronous photo send (called by worker)"""
        try:
            url = f"{self.base_url}/sendPhoto"
            with open(image_path, 'rb') as photo:
                files = {'photo': photo}
                data = {'chat_id': self.chat_id, 'caption': caption}
                response = requests.post(url, files=files, data=data, timeout=10)
                
                if response.status_code == 200:
                    logger.info(f"📱 Photo sent to Telegram: {caption[:50]}...")
                else:
                    logger.warning(f"Telegram photo failed: {response.status_code}")
        except Exception as e:
            logger.error(f"Error sending photo: {e}")
    
    def _send_message_sync(self, text):
        """Synchronous message send (called by worker)"""
        try:
            url = f"{self.base_url}/sendMessage"
            data = {'chat_id': self.chat_id, 'text': text}
            response = requests.post(url, data=data, timeout=10)
            
            if response.status_code == 200:
                logger.info(f"📱 Message sent to Telegram")
            else:
                logger.warning(f"Telegram message failed: {response.status_code}")
        except Exception as e:
            logger.error(f"Error sending message: {e}")
    
    def send_photo(self, image_path, caption=""):
        """Queue a photo to send (non-blocking)"""
        try:
            self.queue.put_nowait({
                'type': 'photo',
                'path': image_path,
                'caption': caption
            })
        except queue.Full:
            logger.warning("⚠️  Telegram queue full, dropping photo")
    
    def send_message(self, text):
        """Queue a message to send (non-blocking)"""
        try:
            self.queue.put_nowait({
                'type': 'message',
                'text': text
            })
        except queue.Full:
            logger.warning("⚠️  Telegram queue full, dropping message")


class AIDetector:
    """AI-based object detection using YOLOv4"""
    
    def __init__(self, config):
        self.config = config
        self.net = None
        self.output_layers = None
        self.classes = []
        self._load_model()
    
    def _load_model(self):
        """Load YOLO model"""
        try:
            logger.info("Loading YOLO model...")
            
            # Download YOLO files if not present
            self._download_yolo_files()
            
            # Load YOLO
            weights_path = "yolov4-tiny.weights"
            config_path = "yolov4-tiny.cfg"
            names_path = "coco.names"
            
            self.net = cv2.dnn.readNet(weights_path, config_path)
            self.net.setPreferableBackend(cv2.dnn.DNN_BACKEND_OPENCV)
            self.net.setPreferableTarget(cv2.dnn.DNN_TARGET_CPU)
            
            # Get output layers
            layer_names = self.net.getLayerNames()
            self.output_layers = [layer_names[i - 1] for i in self.net.getUnconnectedOutLayers()]
            
            # Load class names
            with open(names_path, 'r') as f:
                self.classes = [line.strip() for line in f.readlines()]
            
            logger.info("YOLO model loaded successfully")
            
        except Exception as e:
            logger.error(f"Error loading YOLO model: {e}")
            raise
    
    def _download_yolo_files(self):
        """Download YOLO model files if not present"""
        files = {
            'yolov4-tiny.weights': 'https://github.com/AlexeyAB/darknet/releases/download/darknet_yolo_v4_pre/yolov4-tiny.weights',
            'yolov4-tiny.cfg': 'https://raw.githubusercontent.com/AlexeyAB/darknet/master/cfg/yolov4-tiny.cfg',
            'coco.names': 'https://raw.githubusercontent.com/AlexeyAB/darknet/master/data/coco.names'
        }
        
        for filename, url in files.items():
            if not os.path.exists(filename):
                logger.info(f"Downloading {filename}...")
                try:
                    response = requests.get(url, stream=True, timeout=30)
                    response.raise_for_status()
                    with open(filename, 'wb') as f:
                        for chunk in response.iter_content(chunk_size=8192):
                            f.write(chunk)
                    logger.info(f"Downloaded {filename}")
                except Exception as e:
                    logger.error(f"Error downloading {filename}: {e}")
                    raise
    
    def detect(self, frame):
        """Detect objects in frame"""
        height, width = frame.shape[:2]
        
        # Create blob from image
        blob = cv2.dnn.blobFromImage(frame, 1/255.0, (416, 416), swapRB=True, crop=False)
        self.net.setInput(blob)
        
        # Run forward pass
        outputs = self.net.forward(self.output_layers)
        
        # Process detections
        boxes = []
        confidences = []
        class_ids = []
        
        for output in outputs:
            for detection in output:
                scores = detection[5:]
                class_id = np.argmax(scores)
                confidence = scores[class_id]
                
                # Filter by confidence and class
                if confidence > self.config.CONFIDENCE_THRESHOLD and class_id in self.config.DETECT_CLASSES:
                    # Get bounding box
                    center_x = int(detection[0] * width)
                    center_y = int(detection[1] * height)
                    w = int(detection[2] * width)
                    h = int(detection[3] * height)
                    x = int(center_x - w / 2)
                    y = int(center_y - h / 2)
                    
                    boxes.append([x, y, w, h])
                    confidences.append(float(confidence))
                    class_ids.append(class_id)
        
        # Apply Non-Maximum Suppression
        indices = cv2.dnn.NMSBoxes(boxes, confidences, self.config.CONFIDENCE_THRESHOLD, self.config.NMS_THRESHOLD)
        
        detections = []
        if len(indices) > 0:
            for i in indices.flatten():
                detections.append({
                    'class_id': class_ids[i],
                    'class_name': self.config.DETECT_CLASSES[class_ids[i]],
                    'confidence': confidences[i],
                    'box': boxes[i]
                })
        
        return detections


class EventRecorder:
    """Handles event-based video recording"""
    
    def __init__(self, config, storage_manager):
        self.config = config
        self.storage_manager = storage_manager
        self.is_recording = False
        self.video_writer = None
        self.current_event_start = None
        self.current_video_path = None
        self.frame_buffer = deque(maxlen=config.FPS * config.PRE_EVENT_BUFFER_SECONDS)
        self.last_detection_time = None
        self.event_metadata = {}
    
    def add_frame_to_buffer(self, frame):
        """Add frame to pre-event buffer"""
        self.frame_buffer.append((frame.copy(), datetime.now()))
    
    def start_event(self, frame, detections):
        """Start recording an event"""
        if not self.is_recording:
            self.is_recording = True
            self.current_event_start = datetime.now()
            
            # Create video file
            self.current_video_path = self.storage_manager.get_video_path(self.current_event_start)
            
            height, width = frame.shape[:2]
            fourcc = cv2.VideoWriter_fourcc(*'mp4v')
            self.video_writer = cv2.VideoWriter(
                str(self.current_video_path),
                fourcc,
                self.config.FPS,
                (width, height)
            )
            
            # Write buffered frames
            for buffered_frame, _ in self.frame_buffer:
                self.video_writer.write(buffered_frame)
            
            # Initialize metadata
            self.event_metadata = {
                'start_time': self.current_event_start.isoformat(),
                'detections': []
            }
            
            logger.info(f"Event recording started: {self.current_video_path}")
        
        self.last_detection_time = datetime.now()
    
    def write_frame(self, frame, detections):
        """Write frame to video"""
        if self.is_recording and self.video_writer:
            self.video_writer.write(frame)
            
            # Update metadata
            for det in detections:
                if det['class_name'] not in self.event_metadata['detections']:
                    self.event_metadata['detections'].append(det['class_name'])
    
    def should_stop_recording(self):
        """Check if recording should stop"""
        if self.is_recording and self.last_detection_time:
            time_since_last = (datetime.now() - self.last_detection_time).total_seconds()
            return time_since_last > self.config.POST_EVENT_TIMEOUT
        return False
    
    def stop_event(self):
        """Stop recording event"""
        if self.is_recording:
            self.is_recording = False
            
            if self.video_writer:
                self.video_writer.release()
                self.video_writer = None
            
            # Save metadata
            self.event_metadata['end_time'] = datetime.now().isoformat()
            self.event_metadata['duration'] = (datetime.now() - self.current_event_start).total_seconds()
            
            metadata_path = self.current_video_path.with_suffix('.json')
            with open(metadata_path, 'w') as f:
                json.dump(self.event_metadata, f, indent=2)
            
            logger.info(f"Event recording stopped: {self.current_video_path}")
            logger.info(f"Duration: {self.event_metadata['duration']:.2f}s, Detected: {self.event_metadata['detections']}")
            
            self.current_event_start = None
            self.current_video_path = None
            self.last_detection_time = None


class StorageManager:
    """Manages file storage and organization"""

    def __init__(self, config):
        self.config = config
        self.base_path = config.BASE_STORAGE_PATH
        self.current_date = None
        self.current_folder = None
        self._setup_storage()

        # Start daily archive thread
        self.archive_thread = threading.Thread(target=self._daily_archive_worker, daemon=True)
        self.archive_thread.start()

    def _setup_storage(self):
        """Setup storage directories"""
        self.base_path.mkdir(exist_ok=True)
        self._update_daily_folder()

    def _update_daily_folder(self):
        """Update current daily folder"""
        today = datetime.now().date()

        if self.current_date != today:
            self.current_date = today
            folder_name = today.strftime("%Y-%m-%d")
            self.current_folder = self.base_path / folder_name
            self.current_folder.mkdir(exist_ok=True)

            # Create subdirectories
            (self.current_folder / "videos").mkdir(exist_ok=True)
            (self.current_folder / "images").mkdir(exist_ok=True)

            logger.info(f"Daily folder created: {self.current_folder}")

    def get_video_path(self, timestamp):
        """Get path for video file"""
        self._update_daily_folder()
        filename = f"event_{timestamp.strftime('%H-%M-%S')}.mp4"
        return self.current_folder / "videos" / filename

    def get_image_path(self, timestamp, detection_type):
        """Get path for image file"""
        self._update_daily_folder()
        filename = f"{detection_type}_{timestamp.strftime('%H-%M-%S-%f')[:-3]}.jpg"
        return self.current_folder / "images" / filename

    def _daily_archive_worker(self):
        """Worker thread for daily archiving"""
        while True:
            try:
                now = datetime.now()

                # Calculate time until next midnight
                tomorrow = now.date() + timedelta(days=1)
                midnight = datetime.combine(tomorrow, datetime.min.time())
                seconds_until_midnight = (midnight - now).total_seconds()

                # Wait until midnight
                time.sleep(seconds_until_midnight + 10)  # Add 10 seconds buffer

                # Archive previous day
                self._archive_previous_day()

            except Exception as e:
                logger.error(f"Error in archive worker: {e}")
                time.sleep(60)  # Wait a minute before retrying

    def _archive_previous_day(self):
        """Archive previous day's folder"""
        try:
            yesterday = (datetime.now().date() - timedelta(days=1))
            folder_name = yesterday.strftime("%Y-%m-%d")
            folder_path = self.base_path / folder_name

            if folder_path.exists():
                zip_path = self.base_path / f"{folder_name}.zip"

                logger.info(f"Creating archive: {zip_path}")

                with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED) as zipf:
                    for root, dirs, files in os.walk(folder_path):
                        for file in files:
                            file_path = Path(root) / file
                            arcname = file_path.relative_to(self.base_path)
                            zipf.write(file_path, arcname)

                # Remove original folder after successful archiving
                import shutil
                shutil.rmtree(folder_path)

                logger.info(f"Archive created successfully: {zip_path}")

                # Get archive size
                size_mb = zip_path.stat().st_size / (1024 * 1024)
                logger.info(f"Archive size: {size_mb:.2f} MB")

        except Exception as e:
            logger.error(f"Error archiving previous day: {e}")


class CameraStreamAI:
    """Main camera streaming and AI detection system"""

    def __init__(self):
        self.config = CameraConfig()
        self.storage_manager = StorageManager(self.config)
        self.telegram = AsyncTelegramQueue(self.config.TELEGRAM_BOT_TOKEN, self.config.TELEGRAM_CHAT_ID, self.config.TELEGRAM_QUEUE_SIZE)
        self.detector = AIDetector(self.config)
        self.recorder = EventRecorder(self.config, self.storage_manager)

        self.cap = None
        self.running = False
        self.frame_count = 0
        self.last_telegram_send = {}

    def connect_camera(self):
        """Connect to V380 camera via RTSP"""
        logger.info(f"Connecting to camera: {self.config.RTSP_URL}")

        # Try multiple RTSP URL formats for V380
        rtsp_urls = [
            f"rtsp://{self.config.USERNAME}:{self.config.PASSWORD}@{self.config.CAMERA_IP}:{self.config.CAMERA_PORT}/stream1",
            f"rtsp://{self.config.USERNAME}:{self.config.PASSWORD}@{self.config.CAMERA_IP}:{self.config.CAMERA_PORT}/stream0",
            f"rtsp://{self.config.USERNAME}:{self.config.PASSWORD}@{self.config.CAMERA_IP}:{self.config.CAMERA_PORT}/live/ch00_0",
            f"rtsp://{self.config.USERNAME}:{self.config.PASSWORD}@{self.config.CAMERA_IP}:{self.config.CAMERA_PORT}/live",
        ]

        for url in rtsp_urls:
            logger.info(f"Trying RTSP URL: {url}")
            self.cap = cv2.VideoCapture(url)

            # Set buffer size to reduce latency
            self.cap.set(cv2.CAP_PROP_BUFFERSIZE, 3)  # Optimized buffer
            self.cap.set(cv2.CAP_PROP_FPS, 30)  # Request higher FPS

            if self.cap.isOpened():
                ret, frame = self.cap.read()
                if ret:
                    logger.info(f"Successfully connected to camera!")
                    logger.info(f"Frame size: {frame.shape[1]}x{frame.shape[0]}")
                    return True
                else:
                    self.cap.release()
            else:
                self.cap.release()

        logger.error("Failed to connect to camera with all RTSP URL formats")
        return False

    def process_frame(self, frame):
        """Process a single frame"""
        # Add frame to buffer
        self.recorder.add_frame_to_buffer(frame)

        # Run detection every 3rd frame to optimize performance
        if self.frame_count % 3 == 0:
            detections = self.detector.detect(frame)

            if detections:
                # Draw detections on frame
                annotated_frame = self._draw_detections(frame.copy(), detections)

                # Start or continue recording
                if not self.recorder.is_recording:
                    self.recorder.start_event(frame, detections)

                    # Save first detection image
                    timestamp = datetime.now()
                    detection_types = [d['class_name'] for d in detections]
                    image_path = self.storage_manager.get_image_path(timestamp, '_'.join(detection_types))
                    cv2.imwrite(str(image_path), annotated_frame)

                    # Send to Telegram (rate limited)
                    self._send_telegram_notification(image_path, detections)

                self.recorder.write_frame(frame, detections)

                return annotated_frame, detections
            else:
                # No detections
                if self.recorder.is_recording:
                    self.recorder.write_frame(frame, [])

                    if self.recorder.should_stop_recording():
                        self.recorder.stop_event()

        return frame, []

    def _draw_detections(self, frame, detections):
        """Draw bounding boxes and labels on frame"""
        for det in detections:
            x, y, w, h = det['box']
            label = f"{det['class_name']}: {det['confidence']:.2f}"

            # Draw bounding box
            color = (0, 255, 0) if det['class_name'] == 'person' else (0, 165, 255)
            cv2.rectangle(frame, (x, y), (x + w, y + h), color, 2)

            # Draw label background
            (label_w, label_h), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.6, 2)
            cv2.rectangle(frame, (x, y - label_h - 10), (x + label_w, y), color, -1)

            # Draw label text
            cv2.putText(frame, label, (x, y - 5), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 0), 2)

        # Add timestamp
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        cv2.putText(frame, timestamp, (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2)

        return frame

    def _send_telegram_notification(self, image_path, detections):
        """Send detection notification to Telegram"""
        try:
            # Rate limiting: don't send more than once per 10 seconds for same detection type
            detection_types = tuple(sorted([d['class_name'] for d in detections]))
            current_time = time.time()

            if detection_types in self.last_telegram_send:
                if current_time - self.last_telegram_send[detection_types] < 10:
                    return

            self.last_telegram_send[detection_types] = current_time

            # Create caption
            timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            detected_objects = ', '.join([d['class_name'] for d in detections])
            caption = f"🚨 Detection Alert!\n⏰ {timestamp}\n🎯 Detected: {detected_objects}"

            # Send photo
            self.telegram.send_photo(str(image_path), caption)

        except Exception as e:
            logger.error(f"Error sending Telegram notification: {e}")

    def run(self):
        """Main run loop"""
        if not self.connect_camera():
            logger.error("Cannot start - camera connection failed")
            return

        self.running = True
        
        # Start async Telegram queue
        self.telegram.start()
        
        logger.info("🎥 Camera AI system started (OPTIMIZED)")

        # Send startup notification
        self.telegram.send_message("🎥 Camera AI Detection System Started\n✅ Monitoring for humans and animals")

        try:
            while self.running:
                ret, frame = self.cap.read()

                if not ret:
                    logger.warning("Failed to read frame, attempting to reconnect...")
                    self.cap.release()
                    time.sleep(5)
                    if not self.connect_camera():
                        logger.error("Reconnection failed")
                        break
                    continue

                # Process frame
                processed_frame, detections = self.process_frame(frame)

                # Display frame (optional - comment out for headless operation)
                cv2.imshow('V380 Camera - AI Detection', processed_frame)

                # Check for quit
                if cv2.waitKey(1) & 0xFF == ord('q'):
                    logger.info("Quit signal received")
                    break

                self.frame_count += 1

                # Log stats every 100 frames
                if self.frame_count % 100 == 0:
                    logger.info(f"Processed {self.frame_count} frames")

        except KeyboardInterrupt:
            logger.info("Interrupted by user")

        except Exception as e:
            logger.error(f"Error in main loop: {e}", exc_info=True)

        finally:
            self.cleanup()

    def cleanup(self):
        """Cleanup resources"""
        logger.info("Cleaning up...")

        self.running = False

        # Stop any ongoing recording
        if self.recorder.is_recording:
            self.recorder.stop_event()

        # Release camera
        if self.cap:
            self.cap.release()

        cv2.destroyAllWindows()
        
        # Stop Telegram queue
        self.telegram.stop()

        # Send shutdown notification
        self.telegram.send_message("🛑 Camera AI Detection System Stopped")

        logger.info("Cleanup complete")


def main():
    """Main entry point"""
    logger.info("=" * 60)
    logger.info("V380 Camera Stream - AI Detection System")
    logger.info("=" * 60)

    try:
        system = CameraStreamAI()
        system.run()
    except Exception as e:
        logger.error(f"Fatal error: {e}", exc_info=True)
        sys.exit(1)


if __name__ == "__main__":
    main()

