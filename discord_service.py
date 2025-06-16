#!/usr/bin/env python3
"""
Discord Messaging Background Service
Processes queued Discord messages and sends them to users.
"""

import asyncio
import logging
import signal
import sys
from utils.discord_messaging import discord_messaging_service

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('discord_service.log'),
        logging.StreamHandler(sys.stdout)
    ]
)

logger = logging.getLogger(__name__)

class DiscordServiceManager:
    def __init__(self):
        self.running = False
        self.service = discord_messaging_service
    
    async def start(self):
        """Start the Discord messaging service"""
        logger.info("Starting Discord messaging service...")
        self.running = True
        
        # Set up signal handlers for graceful shutdown
        signal.signal(signal.SIGINT, self.signal_handler)
        signal.signal(signal.SIGTERM, self.signal_handler)
        
        try:
            await self.service.start_background_service()
        except Exception as e:
            logger.error(f"Error in Discord service: {e}")
            self.running = False
    
    def signal_handler(self, signum, frame):
        """Handle shutdown signals"""
        logger.info(f"Received signal {signum}, shutting down gracefully...")
        self.running = False
        self.service.stop()
        sys.exit(0)
    
    async def run(self):
        """Main run loop"""
        await self.start()

if __name__ == "__main__":
    service_manager = DiscordServiceManager()
    
    try:
        asyncio.run(service_manager.run())
    except KeyboardInterrupt:
        logger.info("Service interrupted by user")
    except Exception as e:
        logger.error(f"Service error: {e}")
    finally:
        logger.info("Discord messaging service stopped") 