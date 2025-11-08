#!/usr/bin/env python3
"""
Real-time monitoring dashboard for V380 Camera AI System
Shows live statistics and system status
"""

import os
import sys
import time
from pathlib import Path
from datetime import datetime
import json

def clear_screen():
    """Clear terminal screen"""
    os.system('clear' if os.name != 'nt' else 'cls')

def get_folder_size(path):
    """Get total size of folder in MB"""
    total = 0
    try:
        for entry in Path(path).rglob('*'):
            if entry.is_file():
                total += entry.stat().st_size
    except:
        pass
    return total / (1024 * 1024)

def count_files(path, extension):
    """Count files with specific extension"""
    try:
        return len(list(Path(path).rglob(f'*{extension}')))
    except:
        return 0

def get_latest_log_lines(n=10):
    """Get last n lines from log file"""
    try:
        with open('camera_system.log', 'r') as f:
            lines = f.readlines()
            return lines[-n:]
    except:
        return []

def parse_event_metadata(video_folder):
    """Parse all event metadata files"""
    events = []
    try:
        for json_file in Path(video_folder).glob('*.json'):
            with open(json_file, 'r') as f:
                events.append(json.load(f))
    except:
        pass
    return events

def display_dashboard():
    """Display monitoring dashboard"""
    clear_screen()
    
    print("╔" + "=" * 78 + "╗")
    print("║" + " " * 20 + "V380 CAMERA AI SYSTEM - MONITOR" + " " * 26 + "║")
    print("╚" + "=" * 78 + "╝")
    print()
    
    # System Status
    print("📊 SYSTEM STATUS")
    print("-" * 80)
    
    # Check if main process is running
    import subprocess
    try:
        result = subprocess.run(['pgrep', '-f', 'camera_stream_ai.py'], 
                              capture_output=True, text=True)
        if result.stdout.strip():
            print("✅ Status: RUNNING")
            print(f"🔢 Process ID: {result.stdout.strip()}")
        else:
            print("⚠️  Status: STOPPED")
    except:
        print("❓ Status: UNKNOWN")
    
    print(f"⏰ Current Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print()
    
    # Storage Statistics
    print("💾 STORAGE STATISTICS")
    print("-" * 80)
    
    base_path = Path("public")
    if base_path.exists():
        today = datetime.now().strftime("%Y-%m-%d")
        today_path = base_path / today
        
        if today_path.exists():
            videos_path = today_path / "videos"
            images_path = today_path / "images"
            
            video_count = count_files(videos_path, '.mp4')
            image_count = count_files(images_path, '.jpg')
            
            videos_size = get_folder_size(videos_path)
            images_size = get_folder_size(images_path)
            total_size = videos_size + images_size
            
            print(f"📁 Today's Folder: {today}")
            print(f"🎥 Videos: {video_count} files ({videos_size:.2f} MB)")
            print(f"📸 Images: {image_count} files ({images_size:.2f} MB)")
            print(f"💿 Total Size: {total_size:.2f} MB")
            
            # Event statistics
            events = parse_event_metadata(videos_path)
            if events:
                print()
                print("🎯 EVENT STATISTICS")
                print("-" * 80)
                print(f"📊 Total Events: {len(events)}")
                
                # Count detections
                all_detections = []
                total_duration = 0
                for event in events:
                    all_detections.extend(event.get('detections', []))
                    total_duration += event.get('duration', 0)
                
                from collections import Counter
                detection_counts = Counter(all_detections)
                
                print(f"⏱️  Total Duration: {total_duration:.1f} seconds")
                print(f"🎯 Detected Objects:")
                for obj, count in detection_counts.most_common():
                    print(f"   - {obj}: {count} times")
        else:
            print(f"⚠️  No data for today ({today})")
    else:
        print("⚠️  Storage folder not found")
    
    print()
    
    # Archive Statistics
    print("🗜️  ARCHIVE STATISTICS")
    print("-" * 80)
    
    if base_path.exists():
        archives = list(base_path.glob('*.zip'))
        if archives:
            total_archive_size = sum(a.stat().st_size for a in archives) / (1024 * 1024)
            print(f"📦 Total Archives: {len(archives)}")
            print(f"💿 Total Archive Size: {total_archive_size:.2f} MB")
            print(f"📅 Latest Archive: {archives[-1].name if archives else 'None'}")
        else:
            print("📦 No archives yet")
    
    print()
    
    # Recent Log Entries
    print("📝 RECENT LOG ENTRIES (Last 10)")
    print("-" * 80)
    
    log_lines = get_latest_log_lines(10)
    for line in log_lines:
        # Colorize log levels
        if 'ERROR' in line:
            print(f"🔴 {line.strip()}")
        elif 'WARNING' in line:
            print(f"🟡 {line.strip()}")
        elif 'INFO' in line:
            print(f"🟢 {line.strip()}")
        else:
            print(f"   {line.strip()}")
    
    print()
    print("-" * 80)
    print("Press Ctrl+C to exit monitor | Refreshing every 5 seconds...")

def main():
    """Main monitoring loop"""
    try:
        while True:
            display_dashboard()
            time.sleep(5)
    except KeyboardInterrupt:
        print("\n\n👋 Monitor stopped")
        sys.exit(0)

if __name__ == "__main__":
    main()

