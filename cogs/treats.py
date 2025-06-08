import discord
from discord import app_commands
from discord.ext import commands
import random
import logging
from datetime import datetime

logger = logging.getLogger(__name__)

class Treats(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        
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
        
        self.jokes = [
            "Why don't programmers like nature? It has too many bugs! 🐛",
            "How do you comfort a JavaScript bug? You console it! 🖥️",
            "Why did the developer go broke? Because he used up all his cache! 💰",
            "What's a programmer's favorite hangout place? Foo Bar! 🍺",
            "Why do Java developers wear glasses? Because they can't C#! 👓",
            "How many programmers does it take to change a light bulb? None, that's a hardware problem! 💡",
            "Why do Python programmers prefer dark mode? Because light attracts bugs! 🐍",
            "What do you call a programmer from Finland? Nerdic! 🇫🇮"
        ]
        
        self.fortunes = [
            "🔮 Great success awaits you in your next project!",
            "🔮 A breakthrough idea will come to you soon!",
            "🔮 Your hard work will be recognized and rewarded!",
            "🔮 A new opportunity will present itself this week!",
            "🔮 You will solve a challenging problem with ease!",
            "🔮 Collaboration will bring unexpected benefits!",
            "🔮 Your creativity will shine in upcoming tasks!",
            "🔮 A moment of clarity will guide your decisions!"
        ]

        # Better, more relevant GIF URLs
        self.chocolate_gifs = [
            "https://media.giphy.com/media/xT8qBvgKeMvMGSJNgA/giphy.gif",  # Chocolate bar
            "https://media.giphy.com/media/l0MYt5jPR6QX5pnqM/giphy.gif",  # Chocolate eating
            "https://media.giphy.com/media/26gscNQHswYio5RBu/giphy.gif", # Chocolate melting
            "https://media.giphy.com/media/3o7TKPdUkn2Ru0jP8s/giphy.gif", # Chocolate hearts
            "https://media.giphy.com/media/xT9IgNOOyCwSJK8aFG/giphy.gif"  # Chocolate rain
        ]
        
        self.icecream_gifs = [
            "https://media.giphy.com/media/Pa7jufmXbdsHe/giphy.gif",      # Ice cream eating
            "https://media.giphy.com/media/LmC8JTbQTvwYhF8Gwm/giphy.gif", # Ice cream cone
            "https://media.giphy.com/media/3o7TKPdUkn2Ru0jP8s/giphy.gif", # Ice cream scoop
            "https://media.giphy.com/media/l0HlHFRbmaZtBRhXG/giphy.gif", # Ice cream sundae
            "https://media.giphy.com/media/26gscqh2LdfcUCgdW/giphy.gif"  # Ice cream truck
        ]
        
        self.coffee_gifs = [
            "https://media.giphy.com/media/3o6UBlHJQT19wSgJQk/giphy.gif", # Coffee pouring
            "https://media.giphy.com/media/6XHWT7J5mAda0/giphy.gif",      # Coffee cup steam
            "https://media.giphy.com/media/3oEjHKvjqt5pssL99C/giphy.gif", # Coffee beans
            "https://media.giphy.com/media/l0MYGzh7pUL2SOyty/giphy.gif",  # Coffee brewing
            "https://media.giphy.com/media/26gscSULHGKzjNBew/giphy.gif"   # Coffee mug
        ]
        
        self.hug_gifs = [
            "https://media.giphy.com/media/3M4NpbLCTxBqU/giphy.gif",      # Bear hug
            "https://media.giphy.com/media/l2QDM9Jnim1YVILXa/giphy.gif",  # Group hug
            "https://media.giphy.com/media/ZBQhoZC0nqknSviPqT/giphy.gif", # Warm hug
            "https://media.giphy.com/media/llmZp6fCVb4ju/giphy.gif",      # Comfort hug
            "https://media.giphy.com/media/26gscNpfLv4VRJqRW/giphy.gif"   # Virtual hug
        ]
        
        self.highfive_gifs = [
            "https://media.giphy.com/media/g9582DNuQppxC/giphy.gif",      # High five
            "https://media.giphy.com/media/BcPbK9ci4EU31qUTkR/giphy.gif", # Celebration high five
            "https://media.giphy.com/media/l0MYzLLxlJDfYtzy0/giphy.gif",  # Success high five
            "https://media.giphy.com/media/yoJC2El7xJkYCadlWE/giphy.gif", # Team high five
            "https://media.giphy.com/media/3oz8xIsloV7zOmt81G/giphy.gif"  # Epic high five
        ]
        
        self.motivation_gifs = [
            "https://media.giphy.com/media/3oKIPnAiaMCws8nOsE/giphy.gif", # You can do it
            "https://media.giphy.com/media/l2Je66zG6mAAZxgqI/giphy.gif",  # Motivation
            "https://media.giphy.com/media/3oEjI5VtIhHvK37WYo/giphy.gif", # Success
            "https://media.giphy.com/media/VhWVAa7rUtT3CbNg5E/giphy.gif", # Achievement
            "https://media.giphy.com/media/26gscqh2LdfcUCgdW/giphy.gif"   # Victory
        ]
        
        self.joke_gifs = [
            "https://media.giphy.com/media/3oEjHLzm4BCF8zfPy0/giphy.gif", # Laughing
            "https://media.giphy.com/media/l3q2K5jinAlChoCLS/giphy.gif",   # Funny reaction
            "https://media.giphy.com/media/l0MYGb61gXzKAiQU0/giphy.gif",  # Giggling
            "https://media.giphy.com/media/26gscqh2LdfcUCgdW/giphy.gif",  # LOL
            "https://media.giphy.com/media/3oz8xIsloV7zOmt81G/giphy.gif"  # Comedy
        ]
        
        self.cheer_gifs = [
            "https://media.giphy.com/media/26u4cqiYI30juCOGY/giphy.gif",  # Cheering
            "https://media.giphy.com/media/3oEjI5VtIhHvK37WYo/giphy.gif", # Happy dance
            "https://media.giphy.com/media/l0HlHFRbmaZtBRhXG/giphy.gif",  # Celebration
            "https://media.giphy.com/media/26gscNpfLv4VRJqRW/giphy.gif",  # Joy
            "https://media.giphy.com/media/3oz8xBwn8AU6Bp1hKM/giphy.gif"  # Happiness
        ]
        
        self.fortune_gifs = [
            "https://media.giphy.com/media/l0MYP6WAFfaR7Q1jO/giphy.gif",  # Crystal ball
            "https://media.giphy.com/media/3o7TKMeCOV3oXSb5bq/giphy.gif", # Fortune teller
            "https://media.giphy.com/media/l0HlHFRbmaZtBRhXG/giphy.gif",  # Magic
            "https://media.giphy.com/media/3oEjHKvjqt5pssL99C/giphy.gif", # Mystical
            "https://media.giphy.com/media/26gscqh2LdfcUCgdW/giphy.gif"   # Future
        ]

        self.compliment_gifs = [
            "https://media.giphy.com/media/3oz8xIsloV7zOmt81G/giphy.gif", # You're awesome
            "https://media.giphy.com/media/l0MYzLLxlJDfYtzy0/giphy.gif",  # Great job
            "https://media.giphy.com/media/26u4cqiYI30juCOGY/giphy.gif",  # Amazing
            "https://media.giphy.com/media/3oz8xBwn8AU6Bp1hKM/giphy.gif", # Wonderful
            "https://media.giphy.com/media/26gscNpfLv4VRJqRW/giphy.gif"   # Fantastic
        ]

    async def send_dm_notification(self, user, sender, treat_type, message, gif_url):
       
        try:
           
            colors = {
                "Chocolate": discord.Color.from_rgb(139, 69, 19),
                "Ice Cream": discord.Color.from_rgb(255, 182, 193),
                "Coffee": discord.Color.from_rgb(101, 67, 33),
                "Hug": discord.Color.blue(),
                "High Five": discord.Color.green(),
                "Compliment": discord.Color.gold(),
                "Motivation": discord.Color.orange(),
                "Cheer Up Message": discord.Color.yellow()
            }

            emojis = {
                "Chocolate": "🍫",
                "Ice Cream": "🍦",
                "Coffee": "☕",
                "Hug": "🤗",
                "High Five": "🙌",
                "Compliment": "💝",
                "Motivation": "💪",
                "Cheer Up Message": "🌟"
            }
            
            treat_emoji = emojis.get(treat_type, "🎁")
            treat_color = colors.get(treat_type, discord.Color.green())
            
            dm_embed = discord.Embed(
                title=f"{treat_emoji} Someone Sent You a {treat_type}!",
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
            
            dm_embed.add_field(
                name="🕒 When:",
                value=f"<t:{int(datetime.now().timestamp())}:R>",
                inline=True
            )
            
            dm_embed.set_footer(
                text="Someone was thinking of you! 💝 • Sent via Modexys Bot",
                icon_url=sender.display_avatar.url
            )
            
            await user.send(embed=dm_embed)
            
        except discord.Forbidden:
            logger.info(f"Could not send DM to {user.display_name} - DMs disabled")
        except Exception as e:
            logger.error(f"Error sending DM to {user.display_name}: {e}")

    @app_commands.command(name="give_chocolate", description="Give someone a virtual chocolate treat!")
    @app_commands.describe(user="The person you want to give chocolate to")
    async def give_chocolate(self, interaction: discord.Interaction, user: discord.Member):
        try:
            response_msg = random.choice(self.chocolate_responses)
            gif_url = random.choice(self.chocolate_gifs)
            
            if user.id == interaction.user.id:
                embed = discord.Embed(
                    title="🍫 Self-Care Chocolate!",
                    description=f"You gave yourself some chocolate! Self-love is important too! 💝",
                    color=discord.Color.from_rgb(139, 69, 19)
                )
            else:
                embed = discord.Embed(
                    title="🍫 Chocolate Sent Successfully!",
                    description=f"You sent **{user.display_name}** some delicious chocolate! 🍫\n\nThey'll receive a private message with your sweet surprise!",
                    color=discord.Color.from_rgb(139, 69, 19)
                )
                await self.send_dm_notification(user, interaction.user, "Chocolate", response_msg, gif_url)
            
            embed.set_image(url=gif_url)
            embed.set_footer(text="Spreading sweetness, one chocolate at a time! 🍫")
            await interaction.response.send_message(embed=embed, ephemeral=True)
            
        except Exception as e:
            logger.error(f"Error in give_chocolate command: {e}")
            await interaction.response.send_message("❌ Failed to deliver chocolate. Try again!", ephemeral=True)

    @app_commands.command(name="give_icecream", description="Give someone a virtual ice cream treat!")
    @app_commands.describe(user="The person you want to give ice cream to")
    async def give_icecream(self, interaction: discord.Interaction, user: discord.Member):
        try:
            response_msg = random.choice(self.icecream_responses)
            gif_url = random.choice(self.icecream_gifs)
            
            if user.id == interaction.user.id:
                embed = discord.Embed(
                    title="🍦 Solo Ice Cream Party!",
                    description=f"You treated yourself to ice cream! You deserve it! 🎉",
                    color=discord.Color.from_rgb(255, 182, 193)
                )
            else:
                embed = discord.Embed(
                    title="🍦 Ice Cream Sent Successfully!",
                    description=f"You sent **{user.display_name}** some cool ice cream! 🍨\n\nThey'll receive a private message with your sweet surprise!",
                    color=discord.Color.from_rgb(255, 182, 193)
                )
                await self.send_dm_notification(user, interaction.user, "Ice Cream", response_msg, gif_url)
            
            embed.set_image(url=gif_url)
            embed.set_footer(text="Cooling down the workplace, one scoop at a time! 🍨")
            await interaction.response.send_message(embed=embed, ephemeral=True)
            
        except Exception as e:
            logger.error(f"Error in give_icecream command: {e}")
            await interaction.response.send_message("❌ Failed to deliver ice cream. Try again!", ephemeral=True)

    @app_commands.command(name="give_coffee", description="Give someone a virtual coffee boost!")
    @app_commands.describe(user="The person you want to give coffee to")
    async def give_coffee(self, interaction: discord.Interaction, user: discord.Member):
        try:
            response_msg = random.choice(self.coffee_responses)
            gif_url = random.choice(self.coffee_gifs)
            
            if user.id == interaction.user.id:
                embed = discord.Embed(
                    title="☕ Self-Service Coffee!",
                    description=f"You made yourself a perfect cup of coffee! Time to caffeinate! ⚡",
                    color=discord.Color.from_rgb(101, 67, 33)
                )
            else:
                embed = discord.Embed(
                    title="☕ Coffee Sent Successfully!",
                    description=f"You sent **{user.display_name}** some energizing coffee! ☕\n\nThey'll receive a private message with your caffeinated surprise!",
                    color=discord.Color.from_rgb(101, 67, 33)
                )
                await self.send_dm_notification(user, interaction.user, "Coffee", response_msg, gif_url)
            
            embed.set_image(url=gif_url)
            embed.set_footer(text="Fueling productivity, one cup at a time! ☕")
            await interaction.response.send_message(embed=embed, ephemeral=True)
            
        except Exception as e:
            logger.error(f"Error in give_coffee command: {e}")
            await interaction.response.send_message("❌ Failed to deliver coffee. Try again!", ephemeral=True)

    @app_commands.command(name="give_hug", description="Give someone a virtual hug!")
    @app_commands.describe(user="The person you want to hug")
    async def give_hug(self, interaction: discord.Interaction, user: discord.Member):
        try:
            hug_msg = "*Sending virtual comfort and support your way!* 💙"
            gif_url = random.choice(self.hug_gifs)
            
            if user.id == interaction.user.id:
                embed = discord.Embed(
                    title="🤗 Self-Hug!",
                    description=f"You gave yourself a warm hug! Sometimes we all need some self-comfort! 💙",
                    color=discord.Color.blue()
                )
            else:
                embed = discord.Embed(
                    title="🤗 Hug Sent Successfully!",
                    description=f"You sent **{user.display_name}** a warm virtual hug! 🤗\n\nThey'll receive a private message with your comforting surprise!",
                    color=discord.Color.blue()
                )
                await self.send_dm_notification(user, interaction.user, "Hug", hug_msg, gif_url)
            
            embed.set_image(url=gif_url)
            embed.set_footer(text="Spreading comfort and warmth! 🤗")
            await interaction.response.send_message(embed=embed, ephemeral=True)
            
        except Exception as e:
            logger.error(f"Error in give_hug command: {e}")
            await interaction.response.send_message("❌ Failed to deliver hug. Try again!", ephemeral=True)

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
                await self.send_dm_notification(user, interaction.user, "Compliment", compliment_text, gif_url)
            
            embed.set_image(url=gif_url)
            embed.set_footer(text="Building each other up, one compliment at a time! ✨")
            await interaction.response.send_message(embed=embed, ephemeral=True)
            
        except Exception as e:
            logger.error(f"Error in compliment command: {e}")
            await interaction.response.send_message("❌ Failed to deliver compliment. Try again!", ephemeral=True)

    @app_commands.command(name="high_five", description="Give someone a virtual high five!")
    @app_commands.describe(user="The person you want to high five")
    async def high_five(self, interaction: discord.Interaction, user: discord.Member):
        try:
            high_five_msg = "*SLAP!* 👋 Great teamwork, you two!"
            gif_url = random.choice(self.highfive_gifs)
            
            if user.id == interaction.user.id:
                embed = discord.Embed(
                    title="🙌 Solo High Five!",
                    description=f"You gave yourself a high five! Celebrating your own achievements! 🎉",
                    color=discord.Color.green()
                )
            else:
                embed = discord.Embed(
                    title="🙌 High Five Sent Successfully!",
                    description=f"You high-fived **{user.display_name}**! 🙌\n\nThey'll receive a private message with your celebratory gesture!",
                    color=discord.Color.green()
                )
                await self.send_dm_notification(user, interaction.user, "High Five", high_five_msg, gif_url)
            
            embed.set_image(url=gif_url)
            embed.set_footer(text="Celebrating wins together! 🙌")
            await interaction.response.send_message(embed=embed, ephemeral=True)
            
        except Exception as e:
            logger.error(f"Error in high_five command: {e}")
            await interaction.response.send_message("❌ Failed to deliver high five. Try again!", ephemeral=True)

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
                    await self.send_dm_notification(user, interaction.user, "Motivation", quote, gif_url)
            
            embed.set_image(url=gif_url)
            embed.set_footer(text="You're unstoppable! 🚀")
            await interaction.response.send_message(embed=embed, ephemeral=True)
            
        except Exception as e:
            logger.error(f"Error in motivate command: {e}")
            await interaction.response.send_message("❌ Failed to deliver motivation. Try again!", ephemeral=True)

    @app_commands.command(name="random_joke", description="Get a random programming joke!")
    async def random_joke(self, interaction: discord.Interaction):
        try:
            joke = random.choice(self.jokes)
            gif_url = random.choice(self.joke_gifs)
            
            embed = discord.Embed(
                title="😄 Random Joke Time!",
                description=joke,
                color=discord.Color.purple()
            )
            embed.set_image(url=gif_url)
            embed.set_footer(text="Laughter is the best debugging tool! 😂")
            await interaction.response.send_message(embed=embed, ephemeral=True)
            
        except Exception as e:
            logger.error(f"Error in random_joke command: {e}")
            await interaction.response.send_message("❌ Failed to deliver joke. Try again!", ephemeral=True)

    @app_commands.command(name="fortune", description="Get your daily fortune!")
    async def fortune(self, interaction: discord.Interaction):
        try:
            fortune = random.choice(self.fortunes)
            gif_url = random.choice(self.fortune_gifs)
            
            embed = discord.Embed(
                title="🔮 Your Fortune",
                description=f"**{interaction.user.display_name}**, {fortune}",
                color=discord.Color.purple()
            )
            embed.set_image(url=gif_url)
            embed.set_footer(text="May fortune smile upon you! ✨")
            await interaction.response.send_message(embed=embed, ephemeral=True)
            
        except Exception as e:
            logger.error(f"Error in fortune command: {e}")
            await interaction.response.send_message("❌ Failed to deliver fortune. Try again!", ephemeral=True)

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
                await self.send_dm_notification(user, interaction.user, "Cheer Up Message", cheer_msg, gif_url)
            
            embed.set_image(url=gif_url)
            embed.set_footer(text="Spreading sunshine and smiles! ☀️")
            await interaction.response.send_message(embed=embed, ephemeral=True)
            
        except Exception as e:
            logger.error(f"Error in cheer_up command: {e}")
            await interaction.response.send_message("❌ Failed to deliver cheer. Try again!", ephemeral=True)

async def setup(bot):
    await bot.add_cog(Treats(bot)) 