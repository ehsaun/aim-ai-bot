#!/usr/bin/env python3
"""
start.py — Launcher script to run bot.py and admin.py simultaneously
"""
import subprocess
import sys
import threading
import time
import signal

def run_bot():
    """Run the Telegram bot"""
    print("[BOT] Starting Telegram Bot...")
    try:
        subprocess.run([sys.executable, "bot.py"], check=True)
    except KeyboardInterrupt:
        print("[BOT] Bot stopped.")
    except Exception as e:
        print(f"[BOT] Error: {e}")

def run_admin():
    """Run the Flask admin panel"""
    print("[ADMIN] Starting Admin Panel on port 3000...")
    try:
        subprocess.run([sys.executable, "admin.py"], check=True)
    except KeyboardInterrupt:
        print("[ADMIN] Admin panel stopped.")
    except Exception as e:
        print(f"[ADMIN] Error: {e}")

def main():
    """Start both processes"""
    # Import config for bot name (used in launcher banner)
    try:
        import config
        banner_name = config.BOT_NAME
    except Exception:
        banner_name = "BOT"
    print("=" * 70)
    print(f"  {banner_name} — Multi-Process Launcher")
    print("=" * 70)
    print("[LAUNCHER] Starting bot and admin panel...")
    print()
    
    # Create threads for both processes
    bot_thread = threading.Thread(target=run_bot, daemon=True)
    admin_thread = threading.Thread(target=run_admin, daemon=True)
    
    # Start both threads
    bot_thread.start()
    time.sleep(1)  # Small delay to let bot initialize
    admin_thread.start()
    
    print("[LAUNCHER] Both processes started. Press Ctrl+C to stop.")
    print("=" * 70)
    print()
    
    try:
        # Keep main thread alive
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        print()
        print("=" * 70)
        print("[LAUNCHER] Shutting down...")
        print("[LAUNCHER] All processes stopped.")
        print("=" * 70)
        sys.exit(0)

if __name__ == "__main__":
    main()
