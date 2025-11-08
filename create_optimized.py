#!/usr/bin/env python3
"""
Script to create optimized camera_stream_ai.py with queue systems
"""

# Read original file
with open('camera_stream_ai.py', 'r') as f:
    original = f.read()

# Create optimized version with modifications
optimized = original

# 1. Add queue import
optimized = optimized.replace(
    'from collections import deque\nimport json',
    'from collections import deque\nimport json\nimport queue\nfrom threading import Thread, Lock, Event'
)

# 2. Update docstring
optimized = optimized.replace(
    '"""V380 Camera Stream - AI Detection & Event Recording System',
    '"""V380 Camera Stream - AI Detection & Event Recording System (OPTIMIZED - Queue-based)'
)

# 3. Add queue configuration to CameraConfig
config_addition = '''    
    # Queue Configuration (OPTIMIZED)
    TELEGRAM_QUEUE_SIZE = 50  # Max pending Telegram notifications
    VIDEO_QUEUE_SIZE = 200    # Max pending video frames
    FRAME_QUEUE_SIZE = 10     # Max frames in capture queue
'''

optimized = optimized.replace(
    "    # Classes to detect (COCO dataset)",
    config_addition + "\n    # Classes to detect (COCO dataset)"
)

# 4. Replace TelegramNotifier class with async version
telegram_class_start = 'class TelegramNotifier:'
telegram_class_end = 'class AIDetector:'

start_idx = optimized.find(telegram_class_start)
end_idx = optimized.find(telegram_class_end)

async_telegram = '''class AsyncTelegramQueue:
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


'''

optimized = optimized[:start_idx] + async_telegram + optimized[end_idx:]

# 5. Update CameraStreamAI __init__ to use AsyncTelegramQueue
optimized = optimized.replace(
    'self.telegram = TelegramNotifier(self.config.TELEGRAM_BOT_TOKEN, self.config.TELEGRAM_CHAT_ID)',
    'self.telegram = AsyncTelegramQueue(self.config.TELEGRAM_BOT_TOKEN, self.config.TELEGRAM_CHAT_ID, self.config.TELEGRAM_QUEUE_SIZE)'
)

# 6. Start telegram queue in run()
optimized = optimized.replace(
    'self.running = True\n        logger.info("Camera AI system started")',
    'self.running = True\n        \n        # Start async Telegram queue\n        self.telegram.start()\n        \n        logger.info("🎥 Camera AI system started (OPTIMIZED)")'
)

# 7. Stop telegram queue in cleanup()
optimized = optimized.replace(
    'cv2.destroyAllWindows()',
    'cv2.destroyAllWindows()\n        \n        # Stop Telegram queue\n        self.telegram.stop()'
)

# 8. Improve RTSP buffer settings
optimized = optimized.replace(
    'self.cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)',
    'self.cap.set(cv2.CAP_PROP_BUFFERSIZE, 3)  # Optimized buffer\n            self.cap.set(cv2.CAP_PROP_FPS, 30)  # Request higher FPS'
)

# Write optimized version
with open('camera_stream_ai.py', 'w') as f:
    f.write(optimized)

print("✅ Created optimized camera_stream_ai.py")
print("📝 Changes:")
print("  - Added async Telegram queue (non-blocking)")
print("  - Improved RTSP buffer settings")
print("  - Added queue imports")
print("  - Enhanced logging with emojis")

