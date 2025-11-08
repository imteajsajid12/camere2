#!/usr/bin/env python3
"""
Test script for V380 Camera AI Detection System
Tests individual components and overall system functionality
"""

import cv2
import numpy as np
import os
import sys
from pathlib import Path
import time
import requests

def test_imports():
    """Test if all required modules can be imported"""
    print("=" * 60)
    print("TEST 1: Checking imports...")
    print("=" * 60)
    
    try:
        import cv2
        print(f"✓ OpenCV version: {cv2.__version__}")
        
        import numpy as np
        print(f"✓ NumPy version: {np.__version__}")
        
        import requests
        print(f"✓ Requests version: {requests.__version__}")
        
        print("✓ All imports successful!\n")
        return True
    except ImportError as e:
        print(f"✗ Import error: {e}\n")
        return False


def test_camera_connection():
    """Test connection to V380 camera"""
    print("=" * 60)
    print("TEST 2: Testing camera connection...")
    print("=" * 60)
    
    camera_ip = "192.168.68.101"
    camera_port = 554
    username = "imteaj"
    password = "12sajib34"
    
    rtsp_urls = [
        f"rtsp://{username}:{password}@{camera_ip}:{camera_port}/stream1",
        f"rtsp://{username}:{password}@{camera_ip}:{camera_port}/stream0",
        f"rtsp://{username}:{password}@{camera_ip}:{camera_port}/live/ch00_0",
        f"rtsp://{username}:{password}@{camera_ip}:{camera_port}/live",
    ]
    
    for i, url in enumerate(rtsp_urls, 1):
        print(f"\nAttempt {i}: {url}")
        cap = cv2.VideoCapture(url)
        
        if cap.isOpened():
            ret, frame = cap.read()
            if ret:
                print(f"✓ Successfully connected!")
                print(f"✓ Frame size: {frame.shape[1]}x{frame.shape[0]}")
                print(f"✓ Frame channels: {frame.shape[2]}")
                cap.release()
                print()
                return True
            else:
                print("✗ Opened but cannot read frame")
                cap.release()
        else:
            print("✗ Cannot open stream")
    
    print("✗ All connection attempts failed\n")
    return False


def test_yolo_download():
    """Test YOLO model file download"""
    print("=" * 60)
    print("TEST 3: Testing YOLO model files...")
    print("=" * 60)
    
    files = {
        'yolov4-tiny.weights': 'https://github.com/AlexeyAB/darknet/releases/download/darknet_yolo_v4_pre/yolov4-tiny.weights',
        'yolov4-tiny.cfg': 'https://raw.githubusercontent.com/AlexeyAB/darknet/master/cfg/yolov4-tiny.cfg',
        'coco.names': 'https://raw.githubusercontent.com/AlexeyAB/darknet/master/data/coco.names'
    }
    
    all_present = True
    
    for filename, url in files.items():
        if os.path.exists(filename):
            size = os.path.getsize(filename)
            print(f"✓ {filename} exists ({size / 1024 / 1024:.2f} MB)")
        else:
            print(f"⚠ {filename} not found, will be downloaded on first run")
            all_present = False
    
    print()
    return all_present


def test_yolo_detection():
    """Test YOLO detection on sample image"""
    print("=" * 60)
    print("TEST 4: Testing YOLO detection...")
    print("=" * 60)
    
    try:
        # Check if model files exist
        if not all(os.path.exists(f) for f in ['yolov4-tiny.weights', 'yolov4-tiny.cfg', 'coco.names']):
            print("⚠ YOLO model files not found. Run main script first to download.")
            print()
            return False
        
        # Load YOLO
        print("Loading YOLO model...")
        net = cv2.dnn.readNet('yolov4-tiny.weights', 'yolov4-tiny.cfg')
        net.setPreferableBackend(cv2.dnn.DNN_BACKEND_OPENCV)
        net.setPreferableTarget(cv2.dnn.DNN_TARGET_CPU)
        
        # Create test image with text
        test_image = np.zeros((480, 640, 3), dtype=np.uint8)
        cv2.putText(test_image, "Test Image", (200, 240), cv2.FONT_HERSHEY_SIMPLEX, 2, (255, 255, 255), 3)
        
        # Run detection
        blob = cv2.dnn.blobFromImage(test_image, 1/255.0, (416, 416), swapRB=True, crop=False)
        net.setInput(blob)
        
        layer_names = net.getLayerNames()
        output_layers = [layer_names[i - 1] for i in net.getUnconnectedOutLayers()]
        
        outputs = net.forward(output_layers)
        
        print("✓ YOLO model loaded successfully!")
        print("✓ Detection test completed!")
        print()
        return True
        
    except Exception as e:
        print(f"✗ YOLO detection test failed: {e}")
        print()
        return False


def test_telegram_bot():
    """Test Telegram bot connection"""
    print("=" * 60)
    print("TEST 5: Testing Telegram bot...")
    print("=" * 60)
    
    bot_token = "2076172210:AAGAcnOAxKVwMfFAL4DzyxHRkyoEsolTrxI"
    base_url = f"https://api.telegram.org/bot{bot_token}"
    
    try:
        # Test bot token
        response = requests.get(f"{base_url}/getMe", timeout=5)
        
        if response.status_code == 200:
            bot_info = response.json()
            print(f"✓ Bot connected: @{bot_info['result']['username']}")
            
            # Try to get updates
            response = requests.get(f"{base_url}/getUpdates", timeout=5)
            if response.status_code == 200:
                updates = response.json()
                if updates.get('result'):
                    chat_id = updates['result'][-1]['message']['chat']['id']
                    print(f"✓ Chat ID found: {chat_id}")
                    print("✓ Telegram bot is ready!")
                else:
                    print("⚠ No messages found. Send a message to @ImteajBot first.")
            
            print()
            return True
        else:
            print(f"✗ Bot connection failed: {response.text}")
            print()
            return False
            
    except Exception as e:
        print(f"✗ Telegram test failed: {e}")
        print()
        return False


def test_storage_structure():
    """Test storage directory creation"""
    print("=" * 60)
    print("TEST 6: Testing storage structure...")
    print("=" * 60)
    
    try:
        base_path = Path("public")
        base_path.mkdir(exist_ok=True)
        
        from datetime import datetime
        today = datetime.now().strftime("%Y-%m-%d")
        test_folder = base_path / f"test_{today}"
        test_folder.mkdir(exist_ok=True)
        
        (test_folder / "videos").mkdir(exist_ok=True)
        (test_folder / "images").mkdir(exist_ok=True)
        
        print(f"✓ Created test folder: {test_folder}")
        print(f"✓ Created videos subfolder")
        print(f"✓ Created images subfolder")
        
        # Cleanup
        import shutil
        shutil.rmtree(test_folder)
        print("✓ Storage structure test passed!")
        print()
        return True
        
    except Exception as e:
        print(f"✗ Storage test failed: {e}")
        print()
        return False


def test_video_writing():
    """Test video writing capability"""
    print("=" * 60)
    print("TEST 7: Testing video writing...")
    print("=" * 60)
    
    try:
        # Create test video
        test_path = Path("test_video.mp4")
        fourcc = cv2.VideoWriter_fourcc(*'mp4v')
        writer = cv2.VideoWriter(str(test_path), fourcc, 20, (640, 480))
        
        # Write test frames
        for i in range(10):
            frame = np.zeros((480, 640, 3), dtype=np.uint8)
            cv2.putText(frame, f"Frame {i}", (250, 240), cv2.FONT_HERSHEY_SIMPLEX, 1, (255, 255, 255), 2)
            writer.write(frame)
        
        writer.release()
        
        if test_path.exists():
            size = test_path.stat().st_size
            print(f"✓ Test video created: {size} bytes")
            test_path.unlink()  # Delete test file
            print("✓ Video writing test passed!")
            print()
            return True
        else:
            print("✗ Video file not created")
            print()
            return False
            
    except Exception as e:
        print(f"✗ Video writing test failed: {e}")
        print()
        return False


def run_all_tests():
    """Run all tests"""
    print("\n")
    print("╔" + "=" * 58 + "╗")
    print("║" + " " * 10 + "V380 CAMERA AI SYSTEM - TEST SUITE" + " " * 13 + "║")
    print("╚" + "=" * 58 + "╝")
    print("\n")
    
    results = {}
    
    # Run tests
    results['imports'] = test_imports()
    results['camera'] = test_camera_connection()
    results['yolo_files'] = test_yolo_download()
    results['yolo_detection'] = test_yolo_detection()
    results['telegram'] = test_telegram_bot()
    results['storage'] = test_storage_structure()
    results['video'] = test_video_writing()
    
    # Summary
    print("=" * 60)
    print("TEST SUMMARY")
    print("=" * 60)
    
    passed = sum(1 for v in results.values() if v)
    total = len(results)
    
    for test_name, result in results.items():
        status = "✓ PASS" if result else "✗ FAIL"
        print(f"{test_name.upper():20s}: {status}")
    
    print("-" * 60)
    print(f"TOTAL: {passed}/{total} tests passed ({passed/total*100:.1f}%)")
    print("=" * 60)
    
    if passed == total:
        print("\n🎉 All tests passed! System is ready to run.")
        print("\nRun the main system with:")
        print("  python camera_stream_ai.py")
    else:
        print("\n⚠ Some tests failed. Please fix issues before running the system.")
        
        if not results['imports']:
            print("\n→ Install dependencies: pip install -r requirements.txt")
        
        if not results['camera']:
            print("\n→ Check camera connection:")
            print("  - Verify camera IP: 192.168.68.101")
            print("  - Verify credentials")
            print("  - Ensure camera is on same network")
        
        if not results['telegram']:
            print("\n→ Send a message to @ImteajBot on Telegram first")
    
    print()


if __name__ == "__main__":
    run_all_tests()

