import discord
from discord.ext import commands
import logging
import random
import os
from datetime import datetime

logger = logging.getLogger(__name__)

WELCOME_VISUALS = {
    'welcome_gifs': [
        'https://media.giphy.com/media/v1.Y2lkPTc5MGI3NjExYTB5b25jN2FkeHlhbDhrZThxbTBpdG5maDI3dDFhODI2MnZxNWU2aCZlcD12MV9naWZzX3NlYXJjaCZjdD1n/l0MYC0LajbaPoEADu/giphy.gif',  # Welcome/hello GIF
        'https://media.giphy.com/media/v1.Y2lkPTc5MGI3NjExYTB5b25jN2FkeHlhbDhrZThxbTBpdG5maDI3dDFhODI2MnZxNWU2aCZlcD12MV9naWZzX3NlYXJjaCZjdD1n/hr4Ljjyj0L9RYlihLr/giphy.gif',  # Party celebration
        'https://media.giphy.com/media/v1.Y2lkPTc5MGI3NjExYTB5b25jN2FkeHlhbDhrZThxbTBpdG5maDI3dDFhODI2MnZxNWU2aCZlcD12MV9naWZzX3NlYXJjaCZjdD1n/l4JyOCNEfXvVYEqB2/giphy.gif',  # Confetti celebration
        'https://media.giphy.com/media/v1.Y2lkPTc5MGI3NjExYTB5b25jN2FkeHlhbDhrZThxbTBpdG5maDI3dDFhODI2MnZxNWU2aCZlcD12MV9naWZzX3NlYXJjaCZjdD1n/3NjABnBOieYQE4BpkP/giphy.gif',  # Dancing celebration
        'https://media.giphy.com/media/v1.Y2lkPTc5MGI3NjExYTB5b25jN2FkeHlhbDhrZThxbTBpdG5maDI3dDFhODI2MnZxNWU2aCZlcD12MV9naWZzX3NlYXJjaCZjdD1n/dUNNnf1vwvhRuGCBMb/giphy.gif',  # Sparkle celebration
    ],
    'background_images': [
        'https://images.unsplash.com/photo-1519389950473-47ba0277781c?w=800&h=300&fit=crop',  # Team work
        'https://images.unsplash.com/photo-1522071820081-009f0129c71c?w=800&h=300&fit=crop',  # Office team
        'https://images.unsplash.com/photo-1551434678-e076c223a692?w=800&h=300&fit=crop',  # Modern office
        'https://images.unsplash.com/photo-1517245386807-bb43f82c33c4?w=800&h=300&fit=crop',  # Business team
    ],
    'brand_color': 0x7289DA,  # Discord's blurple
    'success_color': 0x43B581,  # Discord's green
    'gold_color': 0xFFD700,
}

class WelcomeSystem(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        
    def get_welcome_channel(self, guild):
       
        welcome_channel_names = ['welcome', 'general', 'main', 'lobby', 'greetings']
        
        
        welcome_channel_id = os.getenv('WELCOME_CHANNEL_ID')
        if welcome_channel_id:
            channel = guild.get_channel(int(welcome_channel_id))
            if channel:
                return channel
        
    
        for name in welcome_channel_names:
            channel = discord.utils.get(guild.text_channels, name=name)
            if channel:
                return channel
        
        
        return guild.text_channels[0] if guild.text_channels else None

    def create_welcome_embed(self, member: discord.Member) -> discord.Embed:
        
        guild = member.guild
        
        # Welcome messages
        welcome_titles = [
            f"🎉 Welcome to {guild.name}!",
            f"🌟 A new star has joined {guild.name}!",
            f"🚀 Welcome aboard, {member.name}!",
            f"✨ {guild.name} just got better!",
            f"🎊 Everyone welcome {member.name}!"
        ]
        
        welcome_descriptions = [
            f"**Hey there, {member.mention}!** 🎈\n*We're thrilled to have you join our amazing community!*",
            f"**Welcome to the family, {member.mention}!** 💫\n*Get ready for an awesome journey with us!*",
            f"**{member.mention}, you're officially part of the team!** 🎯\n*Let's achieve great things together!*",
            f"**A warm welcome to {member.mention}!** 🌈\n*We can't wait to see what you'll bring to our community!*",
            f"**{member.mention} has entered the building!** 🏢\n*Welcome to your new digital workplace!*"
        ]
        
        embed = discord.Embed(
            title=random.choice(welcome_titles),
            description=random.choice(welcome_descriptions),
            color=WELCOME_VISUALS['brand_color'],
            timestamp=datetime.utcnow()
        )
        
        # Set member's avatar as thumbnail
        embed.set_thumbnail(url=member.display_avatar.url)
        
        embed.set_image(url=random.choice(WELCOME_VISUALS['background_images']))
        
        embed.add_field(
            name="👤 Member Info",
            value=f"```yaml\nName: {member.name}\nJoined: {member.joined_at.strftime('%B %d, %Y')}\nAccount Created: {member.created_at.strftime('%B %d, %Y')}```",
            inline=True
        )
        
        embed.add_field(
            name="🏠 Server Info",
            value=f"```yaml\nServer: {guild.name}\nTotal Members: {guild.member_count}\nYou are member #{guild.member_count}```",
            inline=True
        )
        
        
        embed.add_field(
            name="🚀 Getting Started",
            value="```diff\n+ Use /help to see all commands\n+ Use /checkin to start tracking attendance\n+ Use /points to check your level\n+ Use /request_leave for time off```",
            inline=False
        )
        
        
        embed.add_field(
            name="📋 Quick Guidelines",
            value="```\n• Be respectful to everyone\n• Use appropriate channels\n• Have fun and be productive!\n• Ask questions - we're here to help!```",
            inline=False
        )
        
       
        fun_messages = [
            "Ready to make some magic happen? ✨",
            "Your journey to excellence starts here! 🌟",
            "Welcome to the best team ever! 💪",
            "Let's build something amazing together! 🚀",
            "You're going to love it here! 💝"
        ]
        
        embed.set_footer(
            text=f"{random.choice(fun_messages)} • Member #{guild.member_count}",
            icon_url=guild.icon.url if guild.icon else None
        )
        
        return embed

    def create_member_milestone_embed(self, guild: discord.Guild, member_count: int) -> discord.Embed:
        
        milestones = [10, 25, 50, 100, 250, 500, 1000]
        
        if member_count in milestones:
            embed = discord.Embed(
                title=f"🎊 MILESTONE REACHED! 🎊",
                description=f"**{guild.name} now has {member_count} members!**\n*What an amazing achievement!*",
                color=WELCOME_VISUALS['gold_color']
            )
            embed.set_image(url='https://media.giphy.com/media/g9582DNuQppxC/giphy.gif')  # Fireworks
            embed.add_field(
                name="🏆 Celebration Time!",
                value=f"```\nWe've reached {member_count} amazing members!\nThank you all for being part of this journey!```",
                inline=False
            )
            return embed
        return None

    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member):
       
        try:
            guild = member.guild
            welcome_channel = self.get_welcome_channel(guild)
            
            if not welcome_channel:
                logger.warning(f"No welcome channel found in {guild.name}")
                return
            
            
            welcome_embed = self.create_welcome_embed(member)
                       
            welcome_gif = random.choice(WELCOME_VISUALS['welcome_gifs'])
                     
            gif_embed = discord.Embed(color=WELCOME_VISUALS['success_color'])
            gif_embed.set_image(url=welcome_gif)
                       
            await welcome_channel.send(embed=gif_embed)
            await welcome_channel.send(embed=welcome_embed)
                      
            milestone_embed = self.create_member_milestone_embed(guild, guild.member_count)
            if milestone_embed:
                await welcome_channel.send(embed=milestone_embed)
                  
            logger.info(f"Welcomed new member: {member.name} ({member.id}) to {guild.name}")
           
            try:
                dm_embed = discord.Embed(
                    title=f"🎉 Welcome to {guild.name}!",
                    description=f"**Hi {member.name}!** 👋\n\nWelcome to our amazing community! Here are a few quick tips to get you started:",
                    color=WELCOME_VISUALS['brand_color']
                )
                dm_embed.add_field(
                    name="🚀 Quick Start Commands",
                    value="```\n/help - See all available commands\n/checkin - Start your workday\n/points - Check your level```",
                    inline=False
                )
                dm_embed.add_field(
                    name="💡 Pro Tips",
                    value="• Check out the welcome channel for server info\n• Feel free to ask questions anytime\n• Use slash commands (/) for bot interaction",
                    inline=False
                )
                dm_embed.set_thumbnail(url=guild.icon.url if guild.icon else member.display_avatar.url)
                dm_embed.set_footer(text="We're excited to have you here! 🌟")
                
                await member.send(embed=dm_embed)
                logger.info(f"Sent welcome DM to {member.name}")
                
            except discord.Forbidden:
                logger.info(f"Could not send DM to {member.name} (DMs disabled)")
            except Exception as e:
                logger.error(f"Error sending welcome DM: {e}")
                
        except Exception as e:
            logger.error(f"Error in welcome system: {e}")

    @commands.Cog.listener()
    async def on_member_remove(self, member: discord.Member):
       
        try:
            guild = member.guild
            welcome_channel = self.get_welcome_channel(guild)
            
            if not welcome_channel:
                return
                
            farewell_embed = discord.Embed(
                title="👋 Farewell",
                description=f"**{member.name}** has left {guild.name}.\n*We'll miss you! Feel free to come back anytime.*",
                color=0x95A5A6  
            )
            farewell_embed.set_thumbnail(url=member.display_avatar.url)
            farewell_embed.add_field(
                name="📊 Server Stats",
                value=f"```\nMembers remaining: {guild.member_count}```",
                inline=False
            )
            farewell_embed.set_footer(text="Thanks for being part of our community! 💫")
            
            await welcome_channel.send(embed=farewell_embed)
            logger.info(f"Member left: {member.name} ({member.id}) from {guild.name}")
            
        except Exception as e:
            logger.error(f"Error in farewell system: {e}")

async def setup(bot):
    await bot.add_cog(WelcomeSystem(bot)) 