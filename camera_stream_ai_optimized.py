#!/usr/bin/env python3
"""
V380 Camera Stream - AI Detection & Event Recording System (OPTIMIZED)
Monitors camera stream, detects humans/animals, records events, and sends Telegram notifications
OPTIMIZATIONS: Queue-based async processing, separate frame capture thread, improved RTSP handling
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
    
    # Queue Configuration (NEW)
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
        logger.info("Telegram async queue started")
    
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
                # Get item from queue with timeout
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
                    logger.info(f"Photo sent to Telegram: {caption}")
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
                logger.info(f"Message sent to Telegram")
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
            logger.debug(f"Photo queued for Telegram (queue size: {self.queue.qsize()})")
        except queue.Full:
            logger.warning("Telegram queue full, dropping photo")
    
    def send_message(self, text):
        """Queue a message to send (non-blocking)"""
        try:
            self.queue.put_nowait({
                'type': 'message',
                'text': text
            })
            logger.debug(f"Message queued for Telegram (queue size: {self.queue.qsize()})")
        except queue.Full:
            logger.warning("Telegram queue full, dropping message")


class FrameCaptureThread:
    """Separate thread for frame capture to prevent blocking"""
    
    def __init__(self, rtsp_url, config):
        self.rtsp_url = rtsp_url
        self.config = config
        self.frame_queue = queue.Queue(maxsize=config.FRAME_QUEUE_SIZE)
        self.running = False
        self.cap = None
        self.thread = None
        self.lock = Lock()
        self.reconnect_event = Event()
        self.frame_count = 0
    
    def start(self):
        """Start capture thread"""
        self.running = True
        self.thread = Thread(target=self._capture_loop, daemon=True)
        self.thread.start()
        logger.info("Frame capture thread started")
    
    def stop(self):
        """Stop capture thread"""
        self.running = False
        if self.thread:
            self.thread.join(timeout=5)
        if self.cap:
            self.cap.release()
        logger.info("Frame capture thread stopped")
    
    def _connect(self):
        """Connect to camera"""
        rtsp_urls = [
            f"rtsp://{self.config.USERNAME}:{self.config.PASSWORD}@{self.config.CAMERA_IP}:{self.config.CAMERA_PORT}/stream1",
            f"rtsp://{self.config.USERNAME}:{self.config.PASSWORD}@{self.config.CAMERA_IP}:{self.config.CAMERA_PORT}/stream0",
            f"rtsp://{self.config.USERNAME}:{self.config.PASSWORD}@{self.config.CAMERA_IP}:{self.config.CAMERA_PORT}/live/ch00_0",
        ]
        
        for url in rtsp_urls:
            logger.info(f"Trying RTSP URL: {url}")
            cap = cv2.VideoCapture(url)
            
            # Optimize buffer settings
            cap.set(cv2.CAP_PROP_BUFFERSIZE, 3)  # Small buffer to reduce latency
            cap.set(cv2.CAP_PROP_FPS, 30)  # Request 30 FPS
            
            if cap.isOpened():
                ret, frame = cap.read()
                if ret and frame is not None:
                    logger.info(f"Successfully connected! Frame size: {frame.shape[1]}x{frame.shape[0]}")
                    return cap
                cap.release()
        
        return None
    
    def _capture_loop(self):
        """Main capture loop"""
        consecutive_failures = 0
        
        while self.running:
            # Connect if not connected
            if self.cap is None or not self.cap.isOpened():
                logger.info("Connecting to camera...")
                self.cap = self._connect()
                
                if self.cap is None:
                    logger.error("Failed to connect, retrying in 5 seconds...")
                    time.sleep(5)
                    continue
                
                consecutive_failures = 0
            
            # Read frame
            ret, frame = self.cap.read()
            
            if not ret or frame is None:
                consecutive_failures += 1
                logger.warning(f"Frame read failed (consecutive: {consecutive_failures})")
                
                if consecutive_failures >= 5:
                    logger.warning("Too many failures, reconnecting...")
                    if self.cap:
                        self.cap.release()
                    self.cap = None
                    consecutive_failures = 0
                
                time.sleep(0.1)
                continue
            
            # Reset failure counter on success
            consecutive_failures = 0
            self.frame_count += 1
            
            # Put frame in queue (drop if full)
            try:
                self.frame_queue.put_nowait(frame.copy())
            except queue.Full:
                # Drop oldest frame and add new one
                try:
                    self.frame_queue.get_nowait()
                    self.frame_queue.put_nowait(frame.copy())
                except:
                    pass
    
    def get_frame(self, timeout=1.0):
        """Get latest frame from queue"""
        try:
            return self.frame_queue.get(timeout=timeout)
        except queue.Empty:
            return None
    
    def is_connected(self):
        """Check if camera is connected"""
        return self.cap is not None and self.cap.isOpened()


class AIDetector:
    """YOLO-based AI detection"""
    
    def __init__(self, config):
        self.config = config
        self.net = None
        self.layer_names = None
        self.output_layers = None
        self.classes = []
        self._load_model()
    
    def _download_file(self, url, filename):
        """Download file if not exists"""
        if Path(filename).exists():
            return
        
        logger.info(f"Downloading {filename}...")
        response = requests.get(url, stream=True)
        with open(filename, 'wb') as f:
            for chunk in response.iter_content(chunk_size=8192):
                f.write(chunk)
        logger.info(f"Downloaded {filename}")
    
    def _load_model(self):
        """Load YOLO model"""
        logger.info("Loading YOLO model...")
        
        # Download model files if needed
        self._download_file(
            "https://github.com/AlexeyAB/darknet/releases/download/darknet_yolo_v4_pre/yolov4-tiny.weights",
            "yolov4-tiny.weights"
        )
        self._download_file(
            "https://raw.githubusercontent.com/AlexeyAB/darknet/master/cfg/yolov4-tiny.cfg",
            "yolov4-tiny.cfg"
        )
        self._download_file(
            "https://raw.githubusercontent.com/AlexeyAB/darknet/master/data/coco.names",
            "coco.names"
        )
        
        # Load class names
        with open("coco.names", "r") as f:
            self.classes = [line.strip() for line in f.readlines()]
        
        # Load YOLO
        self.net = cv2.dnn.readNet("yolov4-tiny.weights", "yolov4-tiny.cfg")
        self.net.setPreferableBackend(cv2.dnn.DNN_BACKEND_OPENCV)
        self.net.setPreferableTarget(cv2.dnn.DNN_TARGET_CPU)
        
        self.layer_names = self.net.getLayerNames()
        self.output_layers = [self.layer_names[i - 1] for i in self.net.getUnconnectedOutLayers()]
        
        logger.info("YOLO model loaded successfully")
    
    def detect(self, frame):
        """Detect objects in frame"""
        height, width = frame.shape[:2]
        
        # Create blob
        blob = cv2.dnn.blobFromImage(frame, 1/255.0, (416, 416), swapRB=True, crop=False)
        self.net.setInput(blob)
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
                
                if confidence > self.config.CONFIDENCE_THRESHOLD and class_id in self.config.DETECT_CLASSES:
                    center_x = int(detection[0] * width)
                    center_y = int(detection[1] * height)
                    w = int(detection[2] * width)
                    h = int(detection[3] * height)
                    x = int(center_x - w / 2)
                    y = int(center_y - h / 2)
                    
                    boxes.append([x, y, w, h])
                    confidences.append(float(confidence))
                    class_ids.append(class_id)
        
        # Apply NMS
        indices = cv2.dnn.NMSBoxes(boxes, confidences, self.config.CONFIDENCE_THRESHOLD, self.config.NMS_THRESHOLD)
        
        detections = []
        if len(indices) > 0:
            for i in indices.flatten():
                detections.append({
                    'box': boxes[i],
                    'confidence': confidences[i],
                    'class_id': class_ids[i],
                    'class_name': self.config.DETECT_CLASSES[class_ids[i]]
                })
        
        return detections

