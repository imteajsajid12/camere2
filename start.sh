#!/bin/bash
# Quick start script for V380 Camera AI System

echo "🎥 V380 Camera AI Detection System"
echo "===================================="
echo ""

# Check Python
if ! command -v python3 &> /dev/null; then
    echo "❌ Python 3 not found. Please install Python 3.8+"
    exit 1
fi

echo "✓ Python 3 found"

# Check dependencies
echo "Checking dependencies..."
python3 -c "import cv2, numpy, requests" 2>/dev/null
if [ $? -ne 0 ]; then
    echo "Installing dependencies..."
    pip3 install -r requirements.txt
fi

echo "✓ Dependencies OK"
echo ""

# Run the system
echo "Starting camera AI system..."
echo "Press Ctrl+C to stop"
echo ""

python3 camera_stream_ai.py

