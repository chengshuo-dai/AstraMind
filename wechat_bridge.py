#!/usr/bin/env python3
"""AstraMind x WeChat Bot — bridge launcher

Usage:
    python wechat_bridge.py            # normal startup
    python wechat_bridge.py --reset    # Clear login state and scan the QR code again

Flow:
    1. load/createAstraMind Agent
    2. WeChat QR-code login(iLink Bot API)
    3. start pollingWeChatmessage → callAstraMind → reply
"""

import sys
import os
import logging
import argparse
import time

# Ensure the project root is in sys.path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# Fix Windows encoding issues
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from core.wechat.bridge import WeChatBridge
from core.logger import setup_logger


def main():
    parser = argparse.ArgumentParser(description="AstraMind x WeChat Bot bridge")
    parser.add_argument(
        "--reset",
        action="store_true",
        help="Clear login state and scan the QR code again",
    )
    parser.add_argument(
        "--session",
        default="data/wechat_session.json",
        help="WeChat session file path (default data/wechat_session.json)",
    )
    args = parser.parse_args()

    # Set up logging
    setup_logger("astramind", level="INFO", log_file="logs/wechat.log")

    # Sign inStatus
    if args.reset:
        session_path = os.path.join(
            os.path.dirname(__file__), args.session
        )
        if os.path.exists(session_path):
            os.unlink(session_path)
            print("✅ Login state cleared")
        return

    print("=" * 50)
    print("  AstraMind x WeChat Bot")
    print("  enterprise-grade AI assistant for WeChat")
    print("=" * 50)
    print()

    bridge = WeChatBridge(session_path=args.session)

    try:
        if bridge.start():
            print("\n✅ AstraMind WeChat Bot started!")
            print("  You can now send messages in WeChat.")
            print("  Press Ctrl+C to stop the service\n")

            # Keep the main thread running
            while True:
                time.sleep(1)
        else:
            print("\n❌ Startup failed; check logs")
            sys.exit(1)
    except KeyboardInterrupt:
        print("\n\nStopping...")
    finally:
        bridge.stop()
        print("AstraMind WeChat Bot stopped")


if __name__ == "__main__":
    main()
