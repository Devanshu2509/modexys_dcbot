import discord
from discord import app_commands
from discord.ext import commands
import random
import logging
import aiohttp
import asyncio
from datetime import datetime
from models.database import get_db_session, send_social_activity, get_user_social_stats, initialize_default_social_activities, SocialActivity, UserPoints

logger = logging.getLogger(__name__)

class Treats(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        
        # Initialize default social activities on startup
        try:
            session = get_db_session()
            initialize_default_social_activities(session)
            session.close()
            logger.info("Social activities initialized successfully")
        except Exception as e:
            logger.error(f"Failed to initialize social activities: {e}")
        
        self.chocolate_responses = [
            "🍫 Here's some delicious chocolate for you! Enjoy this sweet treat!",
            "🍫 A bar of premium chocolate coming your way! You deserve it!",
            "🍫 Some chocolate to sweeten your day! Hope it brings a smile!",
            "🍫 Fresh chocolate delivery! Perfect for a little energy boost!",
            "🍫 Sweet chocolate just for you! May it make your day better!"
        ]
        
        self.icecream_responses = [
            "🍦 Here's a cool ice cream to brighten your day!",
            "🍨 A scoop of happiness coming your way!",
            "🍦 Brain freeze prevention kit (aka delicious ice cream) delivered!",
            "🍨 Ice cream therapy session initiated! Enjoy!",
            "🍦 Cold, creamy, and absolutely perfect for you!"
        ]
        
        self.coffee_responses = [
            "☕ A warm cup of motivation brewing just for you!",
            "☕ Fresh coffee delivery! May it fuel your productivity!",
            "☕ Here's your liquid energy boost! ☕",
            "☕ Premium coffee served with extra care!",
            "☕ Caffeine therapy session starting now!"
        ]
        
        self.compliments = [
            "You're absolutely amazing and bring so much positivity to the team! ✨",
            "Your dedication and hard work never go unnoticed! 🌟",
            "You have such a wonderful way of making everything better! 💫",
            "Your creativity and problem-solving skills are truly impressive! 🚀",
            "You're the kind of person who makes work feel less like work! 🌈",
            "Your positive energy is contagious and brightens everyone's day! ☀️",
            "You handle challenges with such grace and determination! 💪",
            "Your attention to detail and quality work is inspiring! 👏"
        ]
        
        # Fallback jokes in case API fails
        self.fallback_jokes = [
            "Why don't programmers like nature? It has too many bugs! 🐛",
            "How do you comfort a JavaScript bug? You console it! 🖥️",
            "Why did the developer go broke? Because he used up all his cache! 💰",
            "What's a programmer's favorite hangout place? Foo Bar! 🍺",
            "Why do Java developers wear glasses? Because they can't C#! 👓",
            "How many programmers does it take to change a light bulb? None, that's a hardware problem! 💡",
            "Why do Python programmers prefer dark mode? Because light attracts bugs! 🐍",
            "What do you call a programmer from Finland? Nerdic! 🇫🇮"
        ]

        # Better, more relevant GIF URLs
        self.chocolate_gifs = [
            "https://media0.giphy.com/media/v1.Y2lkPTc5MGI3NjExM2pja3JpamcwMTh1aGo3ajZycHpqbjZseHI5NGx2OTA5cGo5eXQzcCZlcD12MV9pbnRlcm5hbF9naWZfYnlfaWQmY3Q9Zw/I7njBQO2ByzoaV47cy/giphy.gif",  # Chocolate bar
            "https://media0.giphy.com/media/v1.Y2lkPTc5MGI3NjExY3BrbzFxY2Foc29kZmtwenk5NGYxYWdwdWMzOGZsbW9mMXE3MXIxaCZlcD12MV9pbnRlcm5hbF9naWZfYnlfaWQmY3Q9Zw/133l9lMseIxhfy/giphy.gif",  # Chocolate eating
            "https://media4.giphy.com/media/v1.Y2lkPTc5MGI3NjExeWMxcGprZW1kdnJ6cGJ3c2JoM3p6OW04M2pxdDdqcWRsMTFoaXFmeCZlcD12MV9pbnRlcm5hbF9naWZfYnlfaWQmY3Q9Zw/U5CcCHZl51BJTtdzt8/giphy.gif", # Chocolate melting
            "https://media4.giphy.com/media/v1.Y2lkPTc5MGI3NjExeWMxcGprZW1kdnJ6cGJ3c2JoM3p6OW04M2pxdDdqcWRsMTFoaXFmeCZlcD12MV9pbnRlcm5hbF9naWZfYnlfaWQmY3Q9Zw/U5CcCHZl51BJTtdzt8/giphy.gif", # Chocolate hearts
            "https://media0.giphy.com/media/v1.Y2lkPTc5MGI3NjExeGV6azR6YWIxemo4am0zMDRsejgyd2dtd3V6aTlxMG0wMTc1MGN6aCZlcD12MV9pbnRlcm5hbF9naWZfYnlfaWQmY3Q9Zw/UTFpG30HZGo9YeFwCG/giphy.gif"  # Chocolate rain
        ]
        
        self.icecream_gifs = [
            "https://media.giphy.com/media/v1.Y2lkPTc5MGI3NjExMnQ1Z2dtaDQybnl2MTBlaW8wODJhc3prNnhlbGQyem5tOHg4YXh2aiZlcD12MV9naWZzX3NlYXJjaCZjdD1n/YETgx0uvuP46nxRkzG/giphy.gif",      # Ice cream eating
            "https://media4.giphy.com/media/v1.Y2lkPTc5MGI3NjExZ2dtaTA1aTA5dWZseHdncDRheGtrcGNwMjN6NXZmOTFkbG5nZm11NCZlcD12MV9pbnRlcm5hbF9naWZfYnlfaWQmY3Q9Zw/WSg62WEypynPniNKTv/giphy.gif", # Ice cream cone
            "https://media.giphy.com/media/v1.Y2lkPTc5MGI3NjExMnQ1Z2dtaDQybnl2MTBlaW8wODJhc3prNnhlbGQyem5tOHg4YXh2aiZlcD12MV9naWZzX3NlYXJjaCZjdD1n/EpRjnO3B1DBhxFCaWU/giphy.gif", # Ice cream scoop
            "https://media.giphy.com/media/v1.Y2lkPTc5MGI3NjExMnQ1Z2dtaDQybnl2MTBlaW8wODJhc3prNnhlbGQyem5tOHg4YXh2aiZlcD12MV9naWZzX3NlYXJjaCZjdD1n/LrKgzkVoPcsWEHzsHV/giphy.gif", # Ice cream sundae
            "https://media.giphy.com/media/v1.Y2lkPTc5MGI3NjExMnQ1Z2dtaDQybnl2MTBlaW8wODJhc3prNnhlbGQyem5tOHg4YXh2aiZlcD12MV9naWZzX3NlYXJjaCZjdD1n/Yx03F9O04BIjjz5TR2/giphy.gif"  # Ice cream truck
        ]
        
        self.coffee_gifs = [
            "https://media.giphy.com/media/v1.Y2lkPTc5MGI3NjExcjJnMmxsZ3lyOHZsYTZnMnkydzBncjF2YjBndHB6NzhzM3gza3FlcCZlcD12MV9naWZzX3NlYXJjaCZjdD1n/DrJm6F9poo4aA/giphy.gif", # Coffee pouring
            "https://media.giphy.com/media/v1.Y2lkPTc5MGI3NjExY2Yya2VwdmJwN2phYWtmNGtxN3Y0YTRldDJlNWtnZnI2cWFqa2sxNiZlcD12MV9naWZzX3NlYXJjaCZjdD1n/OgVTaE82FWU7uTuI08/giphy.gif",      # Coffee cup steam
            "https://media.giphy.com/media/v1.Y2lkPTc5MGI3NjExcjJnMmxsZ3lyOHZsYTZnMnkydzBncjF2YjBndHB6NzhzM3gza3FlcCZlcD12MV9naWZzX3NlYXJjaCZjdD1n/4xG3FzauZFmUNMcTLy/giphy.gif", # Coffee beans
            "https://media.giphy.com/media/v1.Y2lkPTc5MGI3NjExcjJnMmxsZ3lyOHZsYTZnMnkydzBncjF2YjBndHB6NzhzM3gza3FlcCZlcD12MV9naWZzX3NlYXJjaCZjdD1n/RClGu1eVAdt2dmXQKI/giphy.gif",  # Coffee brewing
            "https://media.giphy.com/media/v1.Y2lkPTc5MGI3NjExcjJnMmxsZ3lyOHZsYTZnMnkydzBncjF2YjBndHB6NzhzM3gza3FlcCZlcD12MV9naWZzX3NlYXJjaCZjdD1n/hPTZgtzfRIB5Nfb5rL/giphy.gif"   # Coffee mug
        ]
        
        self.hug_gifs = [
            "https://media.giphy.com/media/v1.Y2lkPWVjZjA1ZTQ3ZG50N3AyM3l6ZTgxbmwxYTh6ajV1eTBwdGYxc2I5dzIweGJlOGp3MiZlcD12MV9naWZzX3NlYXJjaCZjdD1n/l4FGpP4lxGGgK5CBW/giphy.gif",      # Bear hug
            "https://media.giphy.com/media/v1.Y2lkPTc5MGI3NjExbDRmMWpyMXowbGQ5cmd3Ym84aHZzODBlM3BmYzFndmYyc3V0MDE5ayZlcD12MV9naWZzX3NlYXJjaCZjdD1n/cYqizXRIaK8x0rUV9H/giphy.gif",  # Group hug
            "https://media.giphy.com/media/v1.Y2lkPTc5MGI3NjExbDRmMWpyMXowbGQ5cmd3Ym84aHZzODBlM3BmYzFndmYyc3V0MDE5ayZlcD12MV9naWZzX3NlYXJjaCZjdD1n/iRjB2mfESqgec/giphy.gif", # Warm hug
            "https://media.giphy.com/media/v1.Y2lkPTc5MGI3NjExbDRmMWpyMXowbGQ5cmd3Ym84aHZzODBlM3BmYzFndmYyc3V0MDE5ayZlcD12MV9naWZzX3NlYXJjaCZjdD1n/gHKnFHkGPUmG4GTzUt/giphy.gif",      # Comfort hug
            "https://media.giphy.com/media/v1.Y2lkPTc5MGI3NjExbDRmMWpyMXowbGQ5cmd3Ym84aHZzODBlM3BmYzFndmYyc3V0MDE5ayZlcD12MV9naWZzX3NlYXJjaCZjdD1n/UuB5lh1bL1Dl6svihe/giphy.gif"   # Virtual hug
        ]
        
        self.highfive_gifs = [
            "https://media.giphy.com/media/v1.Y2lkPTc5MGI3NjExZXU0Y3hiMmczczlsMnpjOHRyNGVnbXFkNnJ2MXJvZXdlc2RjZG56byZlcD12MV9naWZzX3NlYXJjaCZjdD1n/wrzf9P70YWLJK/giphy.gif",      # High five
            "https://media.giphy.com/media/v1.Y2lkPTc5MGI3NjExZXU0Y3hiMmczczlsMnpjOHRyNGVnbXFkNnJ2MXJvZXdlc2RjZG56byZlcD12MV9naWZzX3NlYXJjaCZjdD1n/WYyvz9PIhjLHgiyvR2/giphy.gif", # Celebration high five
            "https://media.giphy.com/media/v1.Y2lkPTc5MGI3NjExZXU0Y3hiMmczczlsMnpjOHRyNGVnbXFkNnJ2MXJvZXdlc2RjZG56byZlcD12MV9naWZzX3NlYXJjaCZjdD1n/s4VoCsFz8prlhSFCeS/giphy.gif",  # Success high five
            "https://media.giphy.com/media/v1.Y2lkPTc5MGI3NjExZXU0Y3hiMmczczlsMnpjOHRyNGVnbXFkNnJ2MXJvZXdlc2RjZG56byZlcD12MV9naWZzX3NlYXJjaCZjdD1n/ag3PWAeHrCdWV0tlkD/giphy.gif", # Team high five
            "https://media.giphy.com/media/v1.Y2lkPTc5MGI3NjExZXU0Y3hiMmczczlsMnpjOHRyNGVnbXFkNnJ2MXJvZXdlc2RjZG56byZlcD12MV9naWZzX3NlYXJjaCZjdD1n/26ufgSwMRqauQWqL6/giphy.gif"  # Epic high five
        ]
        
        self.motivation_gifs = [
            "https://media.giphy.com/media/v1.Y2lkPTc5MGI3NjExYXJnNXdwYXRpNDg5ZzZwdW5zZjAwbnFtNWNrYjY2cGVycHlxNjBjNSZlcD12MV9naWZzX3NlYXJjaCZjdD1n/OZbGrdp7FiDiE/giphy.gif", # You can do it
            "https://media.giphy.com/media/v1.Y2lkPTc5MGI3NjExZXU0Y3hiMmczczlsMnpjOHRyNGVnbXFkNnJ2MXJvZXdlc2RjZG56byZlcD12MV9naWZzX3NlYXJjaCZjdD1n/26ufgSwMRqauQWqL6/giphy.gif",  # Motivation
            "https://media.giphy.com/media/v1.Y2lkPTc5MGI3NjExYXJnNXdwYXRpNDg5ZzZwdW5zZjAwbnFtNWNrYjY2cGVycHlxNjBjNSZlcD12MV9naWZzX3NlYXJjaCZjdD1n/6inPKJhYJVBmxgADMA/giphy.gif", # Success
            "https://media.giphy.com/media/v1.Y2lkPWVjZjA1ZTQ3dzdibTl1YjlianoxbXNjNHZqemdpZWd6dWFyN3B6anlsZm1raWI4OCZlcD12MV9naWZzX3NlYXJjaCZjdD1n/QGU6LmI1OVxSXPLFby/giphy.gif", # Achievement
            "https://media.giphy.com/media/v1.Y2lkPWVjZjA1ZTQ3azJndzQ3cGpscGluajQzNG8yOTdkdjJybTFoZWF1ZWFpOHNmajlheSZlcD12MV9naWZzX3NlYXJjaCZjdD1n/q3KNSzSUFJqXByzJb1/giphy.gif"   # Victory
        ]
        
        self.joke_gifs = [
            "https://media.giphy.com/media/v1.Y2lkPTc5MGI3NjExN2VvNjJieW81NHp4ODVqMHRhd2R3Y3J0cnNlMmtrd3V5dWs0Z21tNiZlcD12MV9naWZzX3NlYXJjaCZjdD1n/l0ExayQDzrI2xOb8A/giphy.gif", # Laughing
            "https://media.giphy.com/media/v1.Y2lkPTc5MGI3NjExN2VvNjJieW81NHp4ODVqMHRhd2R3Y3J0cnNlMmtrd3V5dWs0Z21tNiZlcD12MV9naWZzX3NlYXJjaCZjdD1n/wWue0rCDOphOE/giphy.gif",   # Funny reaction
            "https://media.giphy.com/media/v1.Y2lkPTc5MGI3NjExN2VvNjJieW81NHp4ODVqMHRhd2R3Y3J0cnNlMmtrd3V5dWs0Z21tNiZlcD12MV9naWZzX3NlYXJjaCZjdD1n/fUYhyT9IjftxrxJXcE/giphy.gif",  # Giggling
            "https://media.giphy.com/media/v1.Y2lkPTc5MGI3NjExN2VvNjJieW81NHp4ODVqMHRhd2R3Y3J0cnNlMmtrd3V5dWs0Z21tNiZlcD12MV9naWZzX3NlYXJjaCZjdD1n/qiMbLh4WHEZyw/giphy.gif",  # LOL
            "https://media.giphy.com/media/v1.Y2lkPWVjZjA1ZTQ3Z2p4YzJiMmF3dmVkMWJianExOXlxYnJ4d2pxejE2cDk1Z2x0ZmRsbiZlcD12MV9naWZzX3NlYXJjaCZjdD1n/reJOGQ43nNeGk/giphy.gif"  # Comedy
        ]
        
        self.cheer_gifs = [
            "https://media.giphy.com/media/v1.Y2lkPTc5MGI3NjExNXk5NjM4Nng5M2UwbjlxY2lhYTRzZGpqcTk4cnByd3BkcnpnbTBycSZlcD12MV9naWZzX3NlYXJjaCZjdD1n/o75ajIFH0QnQC3nCeD/giphy.gif",  # Cheering
            "https://media.giphy.com/media/v1.Y2lkPTc5MGI3NjExNXk5NjM4Nng5M2UwbjlxY2lhYTRzZGpqcTk4cnByd3BkcnpnbTBycSZlcD12MV9naWZzX3NlYXJjaCZjdD1n/11sBLVxNs7v6WA/giphy.gif", # Happy dance
            "https://media.giphy.com/media/v1.Y2lkPTc5MGI3NjExNXk5NjM4Nng5M2UwbjlxY2lhYTRzZGpqcTk4cnByd3BkcnpnbTBycSZlcD12MV9naWZzX3NlYXJjaCZjdD1n/mp1JYId8n0t3y/giphy.gif",  # Celebration
            "https://media.giphy.com/media/v1.Y2lkPTc5MGI3NjExNXk5NjM4Nng5M2UwbjlxY2lhYTRzZGpqcTk4cnByd3BkcnpnbTBycSZlcD12MV9naWZzX3NlYXJjaCZjdD1n/26gsngHsZLsGA92UM/giphy.gif",  # Joy
            "https://media.giphy.com/media/v1.Y2lkPTc5MGI3NjExNXk5NjM4Nng5M2UwbjlxY2lhYTRzZGpqcTk4cnByd3BkcnpnbTBycSZlcD12MV9naWZzX3NlYXJjaCZjdD1n/rdma0nDFZMR32/giphy.gif"  # Happiness
        ]

        self.compliment_gifs = [
            "https://media.giphy.com/media/v1.Y2lkPTc5MGI3NjExd3piZWN4Zzl1Ym56ajFqNWhydjRvNHRnZHAzaHd6bW9kdmk1cHAwMyZlcD12MV9naWZzX3NlYXJjaCZjdD1n/OhFuOJn2rbLsA/giphy.gif", # You're awesome
            "https://media.giphy.com/media/v1.Y2lkPTc5MGI3NjExd3piZWN4Zzl1Ym56ajFqNWhydjRvNHRnZHAzaHd6bW9kdmk1cHAwMyZlcD12MV9naWZzX3NlYXJjaCZjdD1n/3i4xTtJQIJk0o/giphy.gif",  # Great job
            "https://media.giphy.com/media/v1.Y2lkPTc5MGI3NjExMng4NWkwYTVyaTNqaW1vbjF3OWIxNmdhNXd5bmgyNjA2eXZwM3FlcCZlcD12MV9naWZzX3NlYXJjaCZjdD1n/Fkmgse8OMKn9C/giphy.gif",  # Amazing
            "https://media.giphy.com/media/v1.Y2lkPTc5MGI3NjExMng4NWkwYTVyaTNqaW1vbjF3OWIxNmdhNXd5bmgyNjA2eXZwM3FlcCZlcD12MV9naWZzX3NlYXJjaCZjdD1n/KzM1lAfJjCWNq/giphy.gif", # Wonderful
            "https://media.giphy.com/media/v1.Y2lkPTc5MGI3NjExMng4NWkwYTVyaTNqaW1vbjF3OWIxNmdhNXd5bmgyNjA2eXZwM3FlcCZlcD12MV9naWZzX3NlYXJjaCZjdD1n/EdRgVzb2X3iJW/giphy.gif"   # Fantastic
        ]

        # Track users' joke history to avoid repetition
        self.user_joke_history = {}

    async def get_fresh_joke(self, user_id: str):
        """Get a fresh joke from APIs, avoiding recently shown jokes"""
        try:
            # Try multiple joke APIs for variety
            apis = [
                'https://official-joke-api.appspot.com/jokes/programming/random',
                'https://official-joke-api.appspot.com/jokes/general/random', 
                'https://official-joke-api.appspot.com/random_joke',
                'https://v2.jokeapi.dev/joke/Programming?blacklistFlags=nsfw,religious,political,racist,sexist,explicit&type=twopart',
                'https://v2.jokeapi.dev/joke/Miscellaneous?blacklistFlags=nsfw,religious,political,racist,sexist,explicit&type=twopart'
            ]
            
            # Try each API until we get a fresh joke
            async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=10)) as session:
                for api_url in apis:
                    try:
                        async with session.get(api_url) as response:
                            if response.status == 200:
                                data = await response.json()
                                joke_text = None
                                
                                # Handle different API response formats
                                if 'setup' in data and 'punchline' in data:
                                    # Official Joke API format
                                    joke_text = f"**{data['setup']}**\n\n{data['punchline']}"
                                elif 'setup' in data and 'delivery' in data:
                                    # JokeAPI format
                                    joke_text = f"**{data['setup']}**\n\n{data['delivery']}"
                                elif isinstance(data, list) and len(data) > 0:
                                    # Array response - take first joke
                                    joke = data[0]
                                    if 'setup' in joke and 'punchline' in joke:
                                        joke_text = f"**{joke['setup']}**\n\n{joke['punchline']}"
                                elif 'joke' in data:
                                    # Single line joke
                                    joke_text = data['joke']
                                
                                if joke_text:
                                    # Initialize user history if needed
                                    if user_id not in self.user_joke_history:
                                        self.user_joke_history[user_id] = []
                                    
                                    # Check if user has seen this joke recently (only check last 10)
                                    recent_jokes = self.user_joke_history[user_id][-10:] if len(self.user_joke_history[user_id]) > 10 else self.user_joke_history[user_id]
                                    
                                    if joke_text not in recent_jokes:
                                        # Add to history and limit to last 15 jokes
                                        self.user_joke_history[user_id].append(joke_text)
                                        if len(self.user_joke_history[user_id]) > 15:
                                            self.user_joke_history[user_id].pop(0)
                                        
                                        logger.info(f"✅ Fresh joke fetched from API: {api_url}")
                                        return joke_text
                                    else:
                                        logger.debug(f"Joke already seen recently, trying next API...")
                                        continue
                    except asyncio.TimeoutError:
                        logger.warning(f"Timeout fetching joke from {api_url}")
                        continue
                    except Exception as api_error:
                        logger.warning(f"Error fetching joke from {api_url}: {api_error}")
                        continue
                        
        except Exception as e:
            logger.warning(f"Failed to fetch joke from any API: {e}")
        
        # Fallback to local jokes if all APIs fail
        logger.info("🔄 Using fallback jokes - APIs unavailable")
        
        # Initialize user history if needed
        if user_id not in self.user_joke_history:
            self.user_joke_history[user_id] = []
        
        # Get jokes not recently seen
        recent_jokes = self.user_joke_history[user_id][-5:] if len(self.user_joke_history[user_id]) > 5 else self.user_joke_history[user_id]
        available_jokes = [joke for joke in self.fallback_jokes if joke not in recent_jokes]
        
        if not available_jokes:
            # Reset history if all jokes have been seen recently
            logger.info("♻️ Resetting joke history - all jokes seen recently")
            self.user_joke_history[user_id] = []
            available_jokes = self.fallback_jokes
        
        selected_joke = random.choice(available_jokes)
        self.user_joke_history[user_id].append(selected_joke)
        if len(self.user_joke_history[user_id]) > 10:
            self.user_joke_history[user_id].pop(0)
        
        return selected_joke

    async def send_social_activity_with_points(self, interaction, recipient, activity_name, custom_responses, gifs):
        """Helper method to send social activity with points deduction"""
        session = get_db_session()
        try:
            sender_id = str(interaction.user.id)
            recipient_id = str(recipient.id)
            
            # Check if trying to send to self
            if sender_id == recipient_id:
                await interaction.response.send_message(
                    "❌ You can't send activities to yourself! Find someone else to share the joy with! 😊",
                    ephemeral=True
                )
                return
            
            # Send the social activity (this handles points deduction and logging)
            success, message, activity_log = send_social_activity(
                session, activity_name, sender_id, recipient_id
            )
            
            if not success:
                await interaction.response.send_message(f"❌ {message}", ephemeral=True)
                return
            
            # Get activity details for display
            activity = session.query(SocialActivity).filter_by(name=activity_name).first()
            
            if not activity:
                await interaction.response.send_message("❌ Activity not found. Please try again!", ephemeral=True)
                return
            
            # Get sender's remaining points
            sender_points = session.query(UserPoints).filter_by(user_id=sender_id).first()
            remaining_points = sender_points.points if sender_points else 0
            
            # Select random response and GIF
            response_message = random.choice(custom_responses)
            gif_url = random.choice(gifs)
            
            # Create embed for channel - Full Width Design
            embed = discord.Embed(
                title="",
                description="",
                color=discord.Color.green()
            )
            
            # Hero Section - Full Width Header
            hero_section = f"""
**{activity.emoji} {activity.display_name.upper()} DELIVERED! {activity.emoji}**
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

💝 **{interaction.user.display_name}** sent {activity.display_name.lower()} to **{recipient.display_name}**!

┏━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┓
┃  💌 **MESSAGE:** {response_message}
┗━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┛

💰 **Points Used:** `{activity.points_cost} points` • **Remaining:** `{remaining_points} points`
            """
            
            embed.add_field(
                name="🎊 SOCIAL ACTIVITY",
                value=hero_section,
                inline=False
            )
            
            # Footer with encouragement
            footer_section = f"""
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
✨ **{activity.description}** • Spread the joy! Use `/give_*` commands to send more treats!
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
            """
            
            embed.add_field(
                name="",
                value=footer_section,
                inline=False
            )
            
            embed.set_image(url=gif_url)
            embed.set_footer(text=f"Spread the joy! • {activity.description}")
            
            await interaction.response.send_message(embed=embed)
            
            # Send DM to recipient
            await self.send_dm_notification(
                recipient, interaction.user, activity.display_name, 
                response_message, gif_url, activity.emoji, activity.points_cost
            )
            
        except Exception as e:
            logger.error(f"Error in send_social_activity_with_points: {e}")
            await interaction.response.send_message(
                "❌ An error occurred while sending the activity. Please try again!",
                ephemeral=True
            )
        finally:
            session.close()

    async def send_dm_notification(self, user, sender, treat_type, message, gif_url, emoji="🎁", points_cost=0):
        try:
            colors = {
                "Chocolate": discord.Color.from_rgb(139, 69, 19),
                "Sweet Chocolate": discord.Color.from_rgb(139, 69, 19),
                "Ice Cream": discord.Color.from_rgb(255, 182, 193),
                "Coffee": discord.Color.from_rgb(101, 67, 33),
                "Fresh Coffee": discord.Color.from_rgb(101, 67, 33),
                "Hug": discord.Color.blue(),
                "Warm Hug": discord.Color.blue(),
                "High Five": discord.Color.green(),
                "Compliment": discord.Color.gold(),
                "Motivation": discord.Color.orange(),
                "Cheer Up Message": discord.Color.yellow(),
                "Beautiful Flower": discord.Color.from_rgb(255, 192, 203),
                "Delicious Cake": discord.Color.from_rgb(255, 218, 185),
                "Gold Star": discord.Color.gold(),
                "Pizza Slice": discord.Color.from_rgb(255, 165, 0)
            }

            treat_color = colors.get(treat_type, discord.Color.green())
            
            dm_embed = discord.Embed(
                title=f"{emoji} Someone Sent You a {treat_type}!",
                description=f"**{sender.display_name}** thought of you and sent you {treat_type.lower()}!",
                color=treat_color
            )
            
            dm_embed.add_field(
                name=f"💌 Your {treat_type} Message:",
                value=message,
                inline=False
            )
            
            dm_embed.set_image(url=gif_url)
            
            dm_embed.add_field(
                name="👤 From:",
                value=f"**{sender.display_name}**",
                inline=True
            )
            
            if points_cost > 0:
                dm_embed.add_field(
                        name="💰 Points Spent:",
                        value=f"{points_cost} points",
                    inline=True
                )
            
            dm_embed.add_field(
                name="💝 Spread the Love:",
                value="Use `/give_*` commands to send treats to others!",
                inline=False
            )
            
            dm_embed.set_footer(text="HR Portal • Social Activities")
            
            await user.send(embed=dm_embed)
            
        except discord.Forbidden:
            logger.warning(f"Could not send DM to {user.display_name} - DMs may be disabled")
        except Exception as e:
            logger.error(f"Error sending DM notification: {e}")

    @app_commands.command(name="give_chocolate", description="Give someone a virtual chocolate treat! (Costs 3 points)")
    @app_commands.describe(user="The person you want to give chocolate to")
    async def give_chocolate(self, interaction: discord.Interaction, user: discord.Member):
        await self.send_social_activity_with_points(
            interaction, user, "chocolate", 
            self.chocolate_responses, self.chocolate_gifs
        )

    @app_commands.command(name="give_coffee", description="Give someone a virtual coffee boost! (Costs 2 points)")
    @app_commands.describe(user="The person you want to give coffee to")
    async def give_coffee(self, interaction: discord.Interaction, user: discord.Member):
        await self.send_social_activity_with_points(
            interaction, user, "coffee", 
            self.coffee_responses, self.coffee_gifs
        )

    @app_commands.command(name="give_hug", description="Give someone a virtual hug! (Costs 2 points)")
    @app_commands.describe(user="The person you want to hug")
    async def give_hug(self, interaction: discord.Interaction, user: discord.Member):
        hug_responses = [
            "🤗 Sending you the warmest, coziest hug! You're amazing!",
            "🤗 A big virtual hug coming your way! Hope it brightens your day!",
            "🤗 *Hugs* You deserve all the love and support in the world!",
            "🤗 Here's a comforting hug to remind you that you're valued!",
            "🤗 Virtual hug delivered with extra warmth and care!"
        ]
        await self.send_social_activity_with_points(
            interaction, user, "hug", 
            hug_responses, self.hug_gifs
        )

    @app_commands.command(name="give_flower", description="Give someone a beautiful flower! (Costs 3 points)")
    @app_commands.describe(user="The person you want to give a flower to")
    async def give_flower(self, interaction: discord.Interaction, user: discord.Member):
        flower_responses = [
            "🌸 Here's a beautiful flower to brighten your day!",
            "🌸 A lovely flower with appreciation and gratitude!",
            "🌸 This flower represents how much you're valued!",
            "🌸 Sending you nature's beauty - you deserve it!",
            "🌸 A delicate flower for someone truly special!"
        ]
        flower_gifs = [
            "https://media.giphy.com/media/v1.Y2lkPTc5MGI3NjExc21qbmNibXAybHNzY2x2ZndlbGR2OW5pbHRxc2dueXNwOGR0NHJsZiZlcD12MV9naWZzX3NlYXJjaCZjdD1n/PCDrjJnpj0nutNvqkE/giphy.gif",
            "https://media.giphy.com/media/v1.Y2lkPTc5MGI3NjExc21qbmNibXAybHNzY2x2ZndlbGR2OW5pbHRxc2dueXNwOGR0NHJsZiZlcD12MV9naWZzX3NlYXJjaCZjdD1n/iF8zmKrFWTjpwVD8Hc/giphy.gif",
            "https://media.giphy.com/media/v1.Y2lkPTc5MGI3NjExc21qbmNibXAybHNzY2x2ZndlbGR2OW5pbHRxc2dueXNwOGR0NHJsZiZlcD12MV9naWZzX3NlYXJjaCZjdD1n/LYRSRTWa9oD8fdvV4C/giphy.gif",
            "https://media.giphy.com/media/v1.Y2lkPTc5MGI3NjExc21qbmNibXAybHNzY2x2ZndlbGR2OW5pbHRxc2dueXNwOGR0NHJsZiZlcD12MV9naWZzX3NlYXJjaCZjdD1n/LYRSRTWa9oD8fdvV4C/giphy.gif",
            "https://media.giphy.com/media/v1.Y2lkPWVjZjA1ZTQ3czAyN296eGw3bGthZ3Nqbm8wN256c3V6aDh6cmdxcTFhZmFxNTN5YSZlcD12MV9naWZzX3JlbGF0ZWQmY3Q9Zw/l0Ex8TAzURLBUITTi/giphy.gif"
        ]
        await self.send_social_activity_with_points(
            interaction, user, "flower", 
            flower_responses, flower_gifs
        )

    @app_commands.command(name="give_cake", description="Give someone a delicious cake! (Costs 5 points)")
    @app_commands.describe(user="The person you want to give cake to")
    async def give_cake(self, interaction: discord.Interaction, user: discord.Member):
        cake_responses = [
            "🍰 Here's a slice of celebration cake just for you!",
            "🍰 Sweet cake to celebrate how awesome you are!",
            "🍰 A delicious treat because you deserve the best!",
            "🍰 Cake time! Let's celebrate your amazing work!",
            "🍰 The sweetest cake for the sweetest person!"
        ]
        cake_gifs = [
            "https://media.giphy.com/media/v1.Y2lkPTc5MGI3NjExdTJnZDk3YjE1cGp6MnppYnl2c3k2dnJ5ZHZtNTVuNWNiM2lsMmhqNiZlcD12MV9naWZzX3NlYXJjaCZjdD1n/Im6d35ebkCIiGzonjI/giphy.gif",
            "https://media.giphy.com/media/v1.Y2lkPTc5MGI3NjExdTJnZDk3YjE1cGp6MnppYnl2c3k2dnJ5ZHZtNTVuNWNiM2lsMmhqNiZlcD12MV9naWZzX3NlYXJjaCZjdD1n/100faJJ1avrC7u/giphy.gif",
            "https://media.giphy.com/media/v1.Y2lkPWVjZjA1ZTQ3eHN6ejMweW42cGc0bHk1OXZibnltb2ZnNGcxcHZpeHp1dGtmMXp1aSZlcD12MV9naWZzX3NlYXJjaCZjdD1n/QSLhmoYmLUEF2/giphy.gif",
            "https://media.giphy.com/media/v1.Y2lkPTc5MGI3NjExdTJnZDk3YjE1cGp6MnppYnl2c3k2dnJ5ZHZtNTVuNWNiM2lsMmhqNiZlcD12MV9naWZzX3NlYXJjaCZjdD1n/45gODt1krqCOI/giphy.gif  ",
            "https://media.giphy.com/media/v1.Y2lkPTc5MGI3NjExdTJnZDk3YjE1cGp6MnppYnl2c3k2dnJ5ZHZtNTVuNWNiM2lsMmhqNiZlcD12MV9naWZzX3NlYXJjaCZjdD1n/He4wudo59enf2/giphy.gif"
        ]
        await self.send_social_activity_with_points(
            interaction, user, "cake", 
            cake_responses, cake_gifs
        )

    @app_commands.command(name="high_five", description="Give someone a virtual high five! (Costs 1 point)")
    @app_commands.describe(user="The person you want to high five")
    async def high_five(self, interaction: discord.Interaction, user: discord.Member):
        await self.send_social_activity_with_points(
            interaction, user, "highfive", 
            ["🙏 High five! You're doing great!", "🙏 *High five* Keep up the excellent work!", "🙏 Virtual high five for being awesome!"], 
            self.highfive_gifs
        )

    @app_commands.command(name="give_star", description="Award someone a gold star! (Costs 4 points)")
    @app_commands.describe(user="The person you want to give a star to")
    async def give_star(self, interaction: discord.Interaction, user: discord.Member):
        star_responses = [
            "⭐ You've earned a shining gold star for excellence!",
            "⭐ A well-deserved star for your outstanding work!",
            "⭐ This star represents your amazing contributions!",
            "⭐ Gold star awarded for being absolutely fantastic!",
            "⭐ You're a star - here's proof!"
        ]
        star_gifs = [
            "https://media.giphy.com/media/v1.Y2lkPTc5MGI3NjExajd3ZDk5NnMyamt6cXJlemc3YXd5dzBrc3dieWh0cWo1M3dzazdubiZlcD12MV9naWZzX3NlYXJjaCZjdD1n/l4pTeSVeMlLSXVhm0/giphy.gif",
            "https://media.giphy.com/media/v1.Y2lkPTc5MGI3NjExajd3ZDk5NnMyamt6cXJlemc3YXd5dzBrc3dieWh0cWo1M3dzazdubiZlcD12MV9naWZzX3NlYXJjaCZjdD1n/nFtGw3kDPKZcI2mN8V/giphy.gif",
            "https://media.giphy.com/media/v1.Y2lkPTc5MGI3NjExajd3ZDk5NnMyamt6cXJlemc3YXd5dzBrc3dieWh0cWo1M3dzazdubiZlcD12MV9naWZzX3NlYXJjaCZjdD1n/XaFhFM2lVRoVa/giphy.gif",
            "https://media.giphy.com/media/v1.Y2lkPWVjZjA1ZTQ3OXZmb3NiaGFsZm4xaTRsOGc5cHZyMWxreGdvbTNma28yam4wM3BmbyZlcD12MV9naWZzX3NlYXJjaCZjdD1n/y1CzPTVlDOOGSi4zbw/giphy.gif",
            "https://media1.giphy.com/media/v1.Y2lkPTc5MGI3NjExNWMxbHFyMDI0MGhraG5sc3M1aXhlYzVmcXQzeGFoZWhzbXllZ2JzdyZlcD12MV9pbnRlcm5hbF9naWZfYnlfaWQmY3Q9Zw/0bxbEgF8kR9BHfcHlX/giphy.gif"
        ]
        await self.send_social_activity_with_points(
            interaction, user, "star", 
            star_responses, star_gifs
        )

    @app_commands.command(name="give_pizza", description="Share a pizza slice! (Costs 4 points)")
    @app_commands.describe(user="The person you want to share pizza with")
    async def give_pizza(self, interaction: discord.Interaction, user: discord.Member):
        pizza_responses = [
            "🍕 Here's a delicious pizza slice just for you!",
            "🍕 Pizza time! The best kind of sharing!",
            "🍕 A tasty slice because you're awesome!",
            "🍕 Nothing says friendship like sharing pizza!",
            "🍕 Hot, cheesy, and made with appreciation!"
        ]
        pizza_gifs = [
            "https://media.giphy.com/media/v1.Y2lkPTc5MGI3NjExOHN3cXhiNTJhZWc3dnd6NmQ2Y3F5Z2NnbHZoazlid3p2YW1tMThnZiZlcD12MV9naWZzX3NlYXJjaCZjdD1n/9fuvOqZ8tbZOU/giphy.gif",
            "https://media.giphy.com/media/v1.Y2lkPTc5MGI3NjExOHN3cXhiNTJhZWc3dnd6NmQ2Y3F5Z2NnbHZoazlid3p2YW1tMThnZiZlcD12MV9naWZzX3NlYXJjaCZjdD1n/iJa6kOfJ3qN7a/giphy.gif",
            "https://media.giphy.com/media/v1.Y2lkPTc5MGI3NjExOHN3cXhiNTJhZWc3dnd6NmQ2Y3F5Z2NnbHZoazlid3p2YW1tMThnZiZlcD12MV9naWZzX3NlYXJjaCZjdD1n/Oiz9U1yySV2vxSDiH6/giphy.gif",
            "https://media.giphy.com/media/v1.Y2lkPTc5MGI3NjExOHN3cXhiNTJhZWc3dnd6NmQ2Y3F5Z2NnbHZoazlid3p2YW1tMThnZiZlcD12MV9naWZzX3NlYXJjaCZjdD1n/Oiz9U1yySV2vxSDiH6/giphy.gif",
            "https://media.giphy.com/media/v1.Y2lkPWVjZjA1ZTQ3eXlpaWp6cmlvZ2d4ZzU4dWxkcGlpeWQwYWF0bDl6MnNxOXp5aHp5ciZlcD12MV9naWZzX3NlYXJjaCZjdD1n/sT6vvwE0TFNxm/giphy.gif"
        ]
        await self.send_social_activity_with_points(
            interaction, user, "pizza", 
            pizza_responses, pizza_gifs
        )

    @app_commands.command(name="compliment", description="Give someone a genuine compliment!")
    @app_commands.describe(user="The person you want to compliment")
    async def compliment(self, interaction: discord.Interaction, user: discord.Member):
        try:
            compliment_text = random.choice(self.compliments)
            gif_url = random.choice(self.compliment_gifs)
            
            if user.id == interaction.user.id:
                embed = discord.Embed(
                    title="💝 Self-Appreciation!",
                    description=f"You're practicing self-love! Here's a reminder:\n\n{compliment_text}",
                    color=discord.Color.gold()
                )
            else:
                embed = discord.Embed(
                    title="💝 Compliment Sent Successfully!",
                    description=f"You sent **{user.display_name}** a heartfelt compliment! 💝\n\nThey'll receive a private message with your uplifting words!",
                    color=discord.Color.gold()
                )
                
                # Send DM to recipient
                try:
                    dm_embed = discord.Embed(
                        title="💝 You Received a Compliment!",
                        description=f"**{interaction.user.display_name}** sent you a heartfelt compliment:\n\n*{compliment_text}*",
                        color=discord.Color.gold()
                    )
                    dm_embed.set_image(url=gif_url)
                    dm_embed.set_footer(text="You're amazing! ✨")
                    await user.send(embed=dm_embed)
                except:
                    pass  # User has DMs disabled
            
            embed.set_image(url=gif_url)
            embed.set_footer(text="Building each other up, one compliment at a time! ✨")
            await interaction.response.send_message(embed=embed, ephemeral=True)
            
        except Exception as e:
            logger.error(f"Error in compliment command: {e}")
            await interaction.response.send_message("❌ Failed to deliver compliment. Try again!", ephemeral=True)

    @app_commands.command(name="motivate", description="Get or give some motivation!")
    @app_commands.describe(user="The person you want to motivate (optional)")
    async def motivate(self, interaction: discord.Interaction, user: discord.Member = None):
        try:
            motivational_quotes = [
                "🚀 You've got this! Every challenge is just a stepping stone to success!",
                "💪 Believe in yourself - you're more capable than you know!",
                "⭐ Great things never come from comfort zones. Keep pushing!",
                "🌟 Your potential is limitless. Keep reaching for the stars!",
                "🔥 Turn your obstacles into opportunities!",
                "💎 Pressure makes diamonds. You're becoming stronger!",
                "🎯 Focus on progress, not perfection!",
                "🌈 After every storm comes a rainbow. Keep going!"
            ]
            
            quote = random.choice(motivational_quotes)
            gif_url = random.choice(self.motivation_gifs)
            
            if user is None:
                embed = discord.Embed(
                    title="💪 Motivation Boost!",
                    description=f"Hey **{interaction.user.display_name}**!\n\n{quote}",
                    color=discord.Color.orange()
                )
            else:
                if user.id == interaction.user.id:
                    embed = discord.Embed(
                        title="💪 Self-Motivation!",
                        description=f"You're giving yourself a pep talk!\n\n{quote}",
                        color=discord.Color.orange()
                    )
                else:
                    embed = discord.Embed(
                        title="💪 Motivation Sent Successfully!",
                        description=f"You sent **{user.display_name}** some motivation! 💪\n\nThey'll receive a private message with your inspiring words!",
                        color=discord.Color.orange()
                    )
                    
                    # Send DM to recipient
                    try:
                        dm_embed = discord.Embed(
                            title="💪 You Received Motivation!",
                            description=f"**{interaction.user.display_name}** sent you some motivation:\n\n*{quote}*",
                            color=discord.Color.orange()
                        )
                        dm_embed.set_image(url=gif_url)
                        dm_embed.set_footer(text="You're unstoppable! 🚀")
                        await user.send(embed=dm_embed)
                    except:
                        pass  # User has DMs disabled
            
            embed.set_image(url=gif_url)
            embed.set_footer(text="You're unstoppable! 🚀")
            await interaction.response.send_message(embed=embed, ephemeral=True)
            
        except Exception as e:
            logger.error(f"Error in motivate command: {e}")
            await interaction.response.send_message("❌ Failed to deliver motivation. Try again!", ephemeral=True)

    @app_commands.command(name="random_joke", description="Get a random programming joke!")
    async def random_joke(self, interaction: discord.Interaction):
        try:
            # Defer the response since API calls might take time
            await interaction.response.defer(ephemeral=True)
            
            joke = await self.get_fresh_joke(str(interaction.user.id))
            gif_url = random.choice(self.joke_gifs)
            
            embed = discord.Embed(
                title="😄 Fresh Joke Delivered!",
                description=joke,
                color=discord.Color.purple()
            )
            embed.set_image(url=gif_url)
            
            # Add a fun footer indicating if it's from API or fallback
            if joke.startswith("**"):
                embed.set_footer(text="🌐 Fresh from the internet! • Laughter is the best debugging tool! 😂")
            else:
                embed.set_footer(text="📚 From our curated collection! • Laughter is the best debugging tool! 😂")
            
            await interaction.followup.send(embed=embed)
            
        except Exception as e:
            logger.error(f"Error in random_joke command: {e}")
            try:
                await interaction.followup.send("❌ Failed to deliver joke. Try again!")
            except:
                await interaction.response.send_message("❌ Failed to deliver joke. Try again!", ephemeral=True)

    @app_commands.command(name="cheer_up", description="Send some cheer to brighten someone's day!")
    @app_commands.describe(user="The person you want to cheer up")
    async def cheer_up(self, interaction: discord.Interaction, user: discord.Member):
        try:
            cheer_messages = [
                "🌟 Hey there, superstar! You're doing better than you think!",
                "🌈 Tough times don't last, but tough people like you do!",
                "☀️ You bring so much light to this world, even on cloudy days!",
                "🦋 Just like a butterfly, you're transforming into something beautiful!",
                "💖 You're valued, appreciated, and absolutely wonderful!",
                "🌸 Tomorrow is a fresh start full of new possibilities!",
                "⭐ You're braver than you believe and stronger than you seem!",
                "🎈 Sending you a virtual balloon of happiness and hope!"
            ]
            
            cheer_msg = random.choice(cheer_messages)
            gif_url = random.choice(self.cheer_gifs)
            
            if user.id == interaction.user.id:
                embed = discord.Embed(
                    title="🌟 Self-Care Cheer!",
                    description=f"You're taking care of yourself emotionally!\n\n{cheer_msg}",
                    color=discord.Color.yellow()
                )
            else:
                embed = discord.Embed(
                    title="🌟 Cheer Up Message Sent Successfully!",
                    description=f"You sent **{user.display_name}** some uplifting cheer! 🌟\n\nThey'll receive a private message with your encouraging words!",
                    color=discord.Color.yellow()
                )
                
                # Send DM to recipient
                try:
                    dm_embed = discord.Embed(
                        title="🌟 Someone Wants to Cheer You Up!",
                        description=f"**{interaction.user.display_name}** sent you some cheer:\n\n*{cheer_msg}*",
                        color=discord.Color.yellow()
                    )
                    dm_embed.set_image(url=gif_url)
                    dm_embed.set_footer(text="Spreading sunshine and smiles! ☀️")
                    await user.send(embed=dm_embed)
                except:
                    pass  # User has DMs disabled
            
            embed.set_image(url=gif_url)
            embed.set_footer(text="Spreading sunshine and smiles! ☀️")
            await interaction.response.send_message(embed=embed, ephemeral=True)
            
        except Exception as e:
            logger.error(f"Error in cheer_up command: {e}")
            await interaction.response.send_message("❌ Failed to deliver cheer. Try again!", ephemeral=True)

    @app_commands.command(name="social_stats", description="Check your social activity statistics!")
    async def social_stats(self, interaction: discord.Interaction):
        """Show user's social activity statistics"""
        session = get_db_session()
        try:
            user_id = str(interaction.user.id)
            
            # Get user's current points
            user_points = session.query(UserPoints).filter_by(user_id=user_id).first()
            current_points = user_points.points if user_points else 0
            
            # Get social activity stats
            stats = get_user_social_stats(session, user_id)
            
            # Get all available activities with their costs
            activities = session.query(SocialActivity).filter_by(is_active=True).order_by(SocialActivity.points_cost).all()
            
            embed = discord.Embed(
                title="📊 Your Social Activity Stats",
                description=f"Here's a summary of your social interactions!",
                color=discord.Color.blue()
            )
            
            # Current points
            embed.add_field(
                name="💰 Current Points",
                value=f"**{current_points}** points",
                inline=True
            )
            
            # Activities sent and received
            embed.add_field(
                name="📤 Activities Sent",
                value=f"**{stats['sent_count']}** activities",
                inline=True
            )
            
            embed.add_field(
                name="📥 Activities Received",
                value=f"**{stats['received_count']}** activities",
                inline=True
            )
            
            # Points spent on social activities
            embed.add_field(
                name="💸 Points Spent on Social Activities",
                value=f"**{stats['total_points_spent']}** points",
                inline=True
            )
            
            # Most popular activity
            if stats['most_popular_activity']:
                embed.add_field(
                    name="⭐ Your Favorite Activity",
                    value=f"**{stats['most_popular_activity']}** ({stats['popularity_count']} times)",
                    inline=True
                )
            else:
                embed.add_field(
                    name="⭐ Your Favorite Activity",
                    value="None yet - start spreading joy!",
                    inline=True
                )
            
            # Available activities list
            if activities:
                activity_list = []
                for activity in activities:
                    activity_list.append(f"{activity.emoji} **{activity.display_name}** - {activity.points_cost} points")
                
                embed.add_field(
                    name="🎁 Available Activities",
                    value="\n".join(activity_list[:8]) + ("\n*...and more!*" if len(activity_list) > 8 else ""),
                    inline=False
                )
            
            embed.set_footer(text="Use /give_* commands to send activities to others!")
            
            await interaction.response.send_message(embed=embed, ephemeral=True)
            
        except Exception as e:
            logger.error(f"Error in social_stats command: {e}")
            await interaction.response.send_message(
                "❌ An error occurred while fetching your stats. Please try again!",
                ephemeral=True
            )
        finally:
            session.close()

async def setup(bot):
    await bot.add_cog(Treats(bot)) 