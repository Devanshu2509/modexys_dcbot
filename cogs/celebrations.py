import discord
from discord import app_commands
from discord.ext import commands, tasks
from models.database import User, get_db_session
from datetime import datetime, timedelta
import logging
from PIL import Image, ImageDraw, ImageFont
import io
import os

logger = logging.getLogger(__name__)

# Visual constants for celebrations
CELEBRATION_VISUALS = {
    'birthday_gif': 'https://media.giphy.com/media/v1.Y2lkPTc5MGI3NjExNXp4bmUyZWJ6czc0YWllc2EwbDZheTFleXBwOTlub2dhdTZ0OWliaSZlcD12MV9naWZzX3NlYXJjaCZjdD1n/pWO49XP9L7TxbgQVib/giphy.gif',  # Birthday celebration GIF
    'anniversary_gif': 'https://media.giphy.com/media/v1.Y2lkPTc5MGI3NjExZ3VkY3VpamlpOTByZjRkeGVqaDh4YTE5eXczNWNmM2l0dHhwbXRueiZlcD12MV9naWZzX3NlYXJjaCZjdD1n/kyLYXonQYYfwYDIeZl/giphy.gif',  # Anniversary celebration GIF
    'calendar_gif': 'https://media.giphy.com/media/v1.Y2lkPTc5MGI3NjExZ3VkY3VpamlpOTByZjRkeGVqaDh4YTE5eXczNWNmM2l0dHhwbXRueiZlcD12MV9naWZzX3NlYXJjaCZjdD1n/kyLYXonQYYfwYDIeZl/giphy.gif',  # Calendar GIF
    'party_image': 'https://images.unsplash.com/photo-1530103862676-de8c9debad1d?w=800&h=400&fit=crop',
    'birthday_color': 0xE91E63,  # Pink
    'anniversary_color': 0x2196F3,  # Blue
    'success_color': 0x4CAF50,  # Green
    'info_color': 0xFF9800,  # Orange
    'error_color': 0xF44336,  # Red
}

class Celebrations(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.check_celebrations.start()

    def cog_unload(self):
        self.check_celebrations.cancel()

    @tasks.loop(hours=24)
    async def check_celebrations(self):
        """Daily check for birthdays and work anniversaries"""
        try:
            # Wait until bot is ready
            await self.bot.wait_until_ready()
            
            today = datetime.utcnow().date()
            session = get_db_session()
            
            # Check birthdays
            birthdays = session.query(User).filter(
                User.birth_date.isnot(None)
            ).all()
            
            for employee in birthdays:
                if employee.birth_date.month == today.month and employee.birth_date.day == today.day:
                    await self.send_birthday_wishes(employee)
            
            # Check work anniversaries
            anniversaries = session.query(User).filter(
                User.join_date.isnot(None)
            ).all()
            
            for employee in anniversaries:
                if employee.join_date.month == today.month and employee.join_date.day == today.day:
                    years = today.year - employee.join_date.year
                    if years > 0:  # Don't celebrate 0 years
                        await self.send_anniversary_wishes(employee, years)
                        
        except Exception as e:
            logger.error(f"Error checking celebrations: {e}")

    async def create_celebration_image(self, name: str, celebration_type: str) -> discord.File:
        """Create a custom celebration image"""
        try:
            # Create a new image with a white background
            width = 800
            height = 400
            image = Image.new('RGB', (width, height), 'white')
            draw = ImageDraw.Draw(image)
            
            # Load a font (you should include a font file in your project)
            try:
                font = ImageFont.truetype("arial.ttf", 60)
                small_font = ImageFont.truetype("arial.ttf", 40)
            except:
                font = ImageFont.load_default()
                small_font = ImageFont.load_default()
            
            # Add text
            if celebration_type == "birthday":
                message = "Happy Birthday!"
                color = "purple"
            else:
                message = "Happy Work Anniversary!"
                color = "blue"
            
            # Center the text
            text_bbox = draw.textbbox((0, 0), message, font=font)
            text_width = text_bbox[2] - text_bbox[0]
            text_height = text_bbox[3] - text_bbox[1]
            
            draw.text(
                ((width - text_width) / 2, height / 3),
                message,
                font=font,
                fill=color
            )
            
            # Add name
            name_bbox = draw.textbbox((0, 0), name, font=small_font)
            name_width = name_bbox[2] - name_bbox[0]
            
            draw.text(
                ((width - name_width) / 2, height * 2 / 3),
                name,
                font=small_font,
                fill="black"
            )
            
            # Save to buffer
            buffer = io.BytesIO()
            image.save(buffer, 'PNG')
            buffer.seek(0)
            
            return discord.File(buffer, f"{celebration_type}_card.png")
            
        except Exception as e:
            logger.error(f"Error creating celebration image: {e}")
            return None

    async def send_birthday_wishes(self, employee: User):
        """Send birthday wishes to an employee"""
        try:
            # Get the user from Discord
            user = await self.bot.fetch_user(int(employee.discord_id))
            if not user:
                return
            
            # Create celebration image
            image = await self.create_celebration_image(employee.real_name or employee.name, "birthday")
            
            # Create embed
            embed = discord.Embed(
                title="🎂 Happy Birthday!",
                description=f"Wishing you a fantastic birthday, {user.mention}! 🎉",
                color=discord.Color.purple()
            )
            
            # Find a celebration channel or send to general
            for guild in self.bot.guilds:
                celebration_channel = discord.utils.get(guild.channels, name='celebrations')
                target_channel = celebration_channel or discord.utils.get(guild.channels, name='general')
                
                if target_channel:
                    if image:
                        await target_channel.send(embed=embed, file=image)
                    else:
                        await target_channel.send(embed=embed)
                    
                    # Send private message
                    try:
                        await user.send("Happy Birthday! 🎂 Wishing you a wonderful day!")
                    except:
                        pass
                    
        except Exception as e:
            logger.error(f"Error sending birthday wishes: {e}")

    async def send_anniversary_wishes(self, employee: User, years: int):
        """Send work anniversary wishes to an employee"""
        try:
            # Get the user from Discord
            user = await self.bot.fetch_user(int(employee.discord_id))
            if not user:
                return
            
            # Create celebration image
            image = await self.create_celebration_image(employee.real_name or employee.name, "anniversary")
            
            # Create embed
            embed = discord.Embed(
                title="🎉 Work Anniversary!",
                description=f"Congratulations {user.mention} on {years} year{'s' if years > 1 else ''} with us! 🌟",
                color=discord.Color.blue()
            )
            
            # Find a celebration channel or send to general
            for guild in self.bot.guilds:
                celebration_channel = discord.utils.get(guild.channels, name='celebrations')
                target_channel = celebration_channel or discord.utils.get(guild.channels, name='general')
                
                if target_channel:
                    if image:
                        await target_channel.send(embed=embed, file=image)
                    else:
                        await target_channel.send(embed=embed)
                    
                    # Send private message
                    try:
                        await user.send(f"Happy {years} Year{'s' if years > 1 else ''} Work Anniversary! 🎉")
                    except:
                        pass
                    
        except Exception as e:
            logger.error(f"Error sending anniversary wishes: {e}")

    @app_commands.command(name="set_birthday", description="Set your birthday for automatic celebrations")
    @app_commands.describe(date="Your birthday in DD-MM format (e.g., 25-12 for December 25)")
    async def set_birthday(self, interaction: discord.Interaction, date: str):
        try:
            # Parse the date
            try:
                # Add a dummy year to parse the date
                birthday = datetime.strptime(f"{date}-2000", "%d-%m-%Y")
            except ValueError:
                error_embed = discord.Embed(
                    title="❌ Invalid Date Format",
                    description="**Please use DD-MM format!** 📅\n*Example: 25-12 for December 25th*",
                    color=CELEBRATION_VISUALS['error_color']
                )
                error_embed.add_field(
                    name="✅ Correct Format", 
                    value="```\n25-12 (December 25)\n01-01 (January 1)\n15-07 (July 15)```", 
                    inline=False
                )
                error_embed.set_thumbnail(url="https://media.giphy.com/media/l2JdU2t5y9fBwdqPC/giphy.gif")
                error_embed.set_footer(text="We can't wait to celebrate with you! 🎉")
                await interaction.response.send_message(embed=error_embed, ephemeral=True)
                return
            
            session = get_db_session()
            employee = session.query(User).filter_by(discord_id=str(interaction.user.id)).first()
            
            if not employee:
                error_embed = discord.Embed(
                    title="❌ No Employee Record",
                    description="**No employee record found!** 📋\n*Please contact HR to set up your profile first.*",
                    color=CELEBRATION_VISUALS['error_color']
                )
                error_embed.set_thumbnail(url="https://media.giphy.com/media/14uQ3cOFteDaU/giphy.gif")
                error_embed.set_footer(text="Contact HR for assistance! 📞")
                await interaction.response.send_message(embed=error_embed, ephemeral=True)
                return
            
            employee.birth_date = birthday
            session.commit()
            
            # Create beautiful confirmation embed
            embed = discord.Embed(
                title="🎂 Birthday Set Successfully!",
                description=f"**Your birthday has been saved!** ✨\n*We'll celebrate you on {birthday.strftime('%B %d')}!*",
                color=CELEBRATION_VISUALS['birthday_color']
            )
            
            embed.set_author(name=f"🎉 {interaction.user.name}'s Birthday", icon_url=interaction.user.display_avatar.url)
            embed.set_thumbnail(url=interaction.user.display_avatar.url)
            
            embed.add_field(
                name="📅 Your Birthday", 
                value=f"```yaml\n{birthday.strftime('%B %d')}```", 
                inline=True
            )
            
            # Calculate days until next birthday
            today = datetime.now().date()
            next_birthday = datetime(today.year, birthday.month, birthday.day).date()
            if next_birthday < today:
                next_birthday = datetime(today.year + 1, birthday.month, birthday.day).date()
            
            days_until = (next_birthday - today).days
            embed.add_field(
                name="⏰ Next Celebration", 
                value=f"```yaml\n{days_until} days away!```", 
                inline=True
            )
            
            embed.add_field(
                name="🎁 What to Expect", 
                value="• Automatic birthday wishes\n• Special celebration messages\n• Custom birthday card\n• Team celebration!", 
                inline=False
            )
            
            embed.set_image(url=CELEBRATION_VISUALS['birthday_gif'])
            embed.set_footer(text="We can't wait to celebrate with you! 🥳")
            
            await interaction.response.send_message(embed=embed)
            
        except Exception as e:
            logger.error(f"Error setting birthday: {e}")
            error_embed = discord.Embed(
                title="❌ Failed to Set Birthday",
                description="Something went wrong while saving your birthday! 🔄",
                color=CELEBRATION_VISUALS['error_color']
            )
            await interaction.response.send_message(embed=error_embed, ephemeral=True)

    @app_commands.command(name="upcoming_celebrations", description="View upcoming birthdays and work anniversaries")
    async def upcoming_celebrations(self, interaction: discord.Interaction):
        try:
            session = get_db_session()
            today = datetime.utcnow().date()
            
            # Get next 30 days of celebrations
            end_date = today + timedelta(days=30)
            
            embed = discord.Embed(
                title="🎉 Upcoming Celebrations",
                description="**Next 30 days of team celebrations!** ✨\n*Mark your calendars for these special occasions!*",
                color=CELEBRATION_VISUALS['info_color']
            )
            
            embed.set_author(name="📅 Celebration Calendar", icon_url=self.bot.user.display_avatar.url)
            embed.set_thumbnail(url="https://media.giphy.com/media/26tn33aiTi1jkl6H6/giphy.gif")  # Calendar icon
            
            # Get birthdays
            birthdays = session.query(User).filter(
                User.birth_date.isnot(None)
            ).all()
            
            upcoming_birthdays = []
            for employee in birthdays:
                # Create this year's birthday date
                birthday_this_year = datetime(
                    year=today.year,
                    month=employee.birth_date.month,
                    day=employee.birth_date.day
                ).date()
                
                # If birthday has passed this year, check next year's date
                if birthday_this_year < today:
                    birthday_this_year = datetime(
                        year=today.year + 1,
                        month=employee.birth_date.month,
                        day=employee.birth_date.day
                    ).date()
                
                # If within next 30 days, add to list
                if today <= birthday_this_year <= end_date:
                    upcoming_birthdays.append((employee, birthday_this_year))
            
            # Sort by date
            upcoming_birthdays.sort(key=lambda x: x[1])
            
            if upcoming_birthdays:
                birthday_text = ""
                for employee, date in upcoming_birthdays:
                    try:
                        user = await self.bot.fetch_user(int(employee.discord_id))
                        if user:
                            days_until = (date - today).days
                            if days_until == 0:
                                timing = "**TODAY!** 🎉"
                            elif days_until == 1:
                                timing = "**Tomorrow!** 🎂"
                            else:
                                timing = f"in {days_until} days"
                            birthday_text += f"🎂 **{user.name}** - {date.strftime('%B %d')} ({timing})\n"
                    except:
                        continue
                
                if birthday_text:
                    embed.add_field(
                        name="🎂 Upcoming Birthdays",
                        value=birthday_text,
                        inline=False
                    )
            
            # Get work anniversaries
            anniversaries = session.query(User).filter(
                User.join_date.isnot(None)
            ).all()
            
            upcoming_anniversaries = []
            for employee in anniversaries:
                # Create this year's anniversary date
                anniversary_this_year = datetime(
                    year=today.year,
                    month=employee.join_date.month,
                    day=employee.join_date.day
                ).date()
                
                # If anniversary has passed this year, check next year's date
                if anniversary_this_year < today:
                    anniversary_this_year = datetime(
                        year=today.year + 1,
                        month=employee.join_date.month,
                        day=employee.join_date.day
                    ).date()
                
                # If within next 30 days, add to list
                if today <= anniversary_this_year <= end_date:
                    years = anniversary_this_year.year - employee.join_date.year
                    if years > 0:  # Don't show 0 year anniversaries
                        upcoming_anniversaries.append((employee, anniversary_this_year, years))
            
            # Sort by date
            upcoming_anniversaries.sort(key=lambda x: x[1])
            
            if upcoming_anniversaries:
                anniversary_text = ""
                for employee, date, years in upcoming_anniversaries:
                    try:
                        user = await self.bot.fetch_user(int(employee.discord_id))
                        if user:
                            days_until = (date - today).days
                            if days_until == 0:
                                timing = "**TODAY!** 🎊"
                            elif days_until == 1:
                                timing = "**Tomorrow!** 🌟"
                            else:
                                timing = f"in {days_until} days"
                            anniversary_text += f"🌟 **{user.name}** - {years} year{'s' if years != 1 else ''} ({timing})\n"
                    except:
                        continue
                
                if anniversary_text:
                    embed.add_field(
                        name="🌟 Upcoming Work Anniversaries",
                        value=anniversary_text,
                        inline=False
                    )
            
            # If no celebrations found
            if not upcoming_birthdays and not upcoming_anniversaries:
                embed.add_field(
                    name="📅 No Upcoming Celebrations",
                    value="*No birthdays or anniversaries in the next 30 days.*\n\nMaybe it's time to set your birthday with `/set_birthday`! 🎂",
                    inline=False
                )
                embed.set_image(url="https://media.giphy.com/media/l0HlBO7eyXzSZkJri/giphy.gif")
            else:
                embed.set_image(url=CELEBRATION_VISUALS['party_image'])
            
            embed.set_footer(text="🎉 Let's celebrate our amazing team! Use /set_birthday to join the fun!")
            
            await interaction.response.send_message(embed=embed)
            
        except Exception as e:
            logger.error(f"Error showing upcoming celebrations: {e}")
            error_embed = discord.Embed(
                title="❌ Cannot Load Celebrations",
                description="Something went wrong while fetching upcoming celebrations! 🔄",
                color=CELEBRATION_VISUALS['error_color']
            )
            await interaction.response.send_message(embed=error_embed, ephemeral=True)

async def setup(bot):
    await bot.add_cog(Celebrations(bot)) 