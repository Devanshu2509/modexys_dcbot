import discord
from discord import app_commands
from discord.ext import commands
from models.database import UserPoints, Reward, Task, get_db_session
from datetime import datetime
import logging
import math
import os
import json

logger = logging.getLogger(__name__)

# Load rewards settings from JSON file
def load_rewards_settings():
    """Load rewards settings from JSON file with fallback defaults"""
    default_settings = {
        'task_completion_points': 20,
        'project_completion_bonus': 50,
        'high_priority_multiplier': 2.0,
        'deadline_bonus': 5,
        'min_points_required': 50,
        'max_points_required': 2000,
        'auto_approve_rewards': True,
        'allow_partial_redemption': False,
        'notify_points_earned': True,
        'notify_reward_redeemed': True,
        'notify_new_rewards': True,
        'weekly_points_summary': False,
        'enable_levels': True,
        'points_per_level': 100,
        'max_level': 20
    }
    
    try:
        settings_file = 'rewards_settings.json'
        if os.path.exists(settings_file):
            with open(settings_file, 'r') as f:
                saved_settings = json.load(f)
                default_settings.update(saved_settings)
                logger.info("Loaded rewards settings from JSON file")
        else:
            logger.warning("Rewards settings file not found, using defaults")
    except Exception as e:
        logger.error(f"Error loading rewards settings: {e}")
    
    return default_settings

# Visual constants for gamification
GAME_VISUALS = {
    'points_gif': 'https://media.giphy.com/media/v1.Y2lkPTc5MGI3NjExbzNwdTV0dzczMDE1NmxybWc0M3RndnM4a2ZwMjB6N3FsdXJpd2ppaSZlcD12MV9naWZzX3NlYXJjaCZjdD1n/1Sxi0VHTSfXNgjrLvt/giphy.gif',  # Coins/points GIF
    'leaderboard_gif': 'https://media.giphy.com/media/v1.Y2lkPTc5MGI3NjExbzNwdTV0dzczMDE1NmxybWc0M3RndnM4a2ZwMjB6N3FsdXJpd2ppaSZlcD12MV9naWZzX3NlYXJjaCZjdD1n/1Sxi0VHTSfXNgjrLvt/giphy.gif',  # Trophy/winner GIF
    'levelup_gif': 'https://media.giphy.com/media/v1.Y2lkPTc5MGI3NjExZTE1ZDlqMjVnNmJzbDFkZWwxdGxuMGV6eXZlMHFkdGg3NHI1NHZhaiZlcD12MV9naWZzX3NlYXJjaCZjdD1n/E47JKwZnxvHuPjPkn1/giphy.gif',  # Level up celebration
    'crown_image': 'https://images.unsplash.com/photo-1578662996442-48f60103fc96?w=800&h=400&fit=crop',
    'gold_color': 0xFFD700,
    'silver_color': 0xC0C0C0,
    'bronze_color': 0xCD7F32,
    'success_color': 0x2ECC71,
    'info_color': 0x3498DB,
    'level_colors': [0x95A5A6, 0x3498DB, 0x9B59B6, 0xE67E22, 0xE74C3C, 0xF1C40F, 0x2ECC71, 0x1ABC9C]
}

def create_level_badge(level: int) -> str:
    """Create a visual level badge"""
    if level >= 20:
        return "👑 Legendary"
    elif level >= 15:
        return "💎 Diamond"
    elif level >= 10:
        return "🔥 Master"
    elif level >= 7:
        return "⭐ Expert"
    elif level >= 5:
        return "🚀 Advanced"
    elif level >= 3:
        return "🌟 Intermediate"
    else:
        return "🌱 Beginner"

def create_xp_bar(points: int, level: int) -> str:
    """Create visual XP progress bar using settings"""
    settings = load_rewards_settings()
    points_per_level = settings.get('points_per_level', 100)
    
    points_in_level = points % points_per_level
    progress = points_in_level / points_per_level
    filled = int(progress * 10)
    empty = 10 - filled
    
    bar = "█" * filled + "░" * empty
    return f"[{bar}] {points_in_level}/{points_per_level} XP"

class GamificationSystem(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.settings = load_rewards_settings()

    def reload_settings(self):
        """Reload settings from file"""
        self.settings = load_rewards_settings()
        logger.info("Rewards settings reloaded")

    async def _get_or_create_user_points(self, session, user_id: str) -> UserPoints:
        """Get or create user points record"""
        user_points = session.query(UserPoints).filter_by(user_id=user_id).first()
        if not user_points:
            user_points = UserPoints(user_id=user_id)
            session.add(user_points)
            session.commit()
        return user_points

    async def _calculate_level(self, points: int) -> int:
        """Calculate level based on points using settings"""
        points_per_level = self.settings.get('points_per_level', 100)
        max_level = self.settings.get('max_level', 20)
        
        calculated_level = (points // points_per_level) + 1
        return min(calculated_level, max_level)

    async def award_points_for_action(self, user_id: str, action_type: str, details: dict = None):
        """Award points for various actions based on settings"""
        points_to_award = 0
        
        if action_type == 'task_completion':
            points_to_award = self.settings.get('task_completion_points', 20)
            
            # Apply multipliers
            if details and details.get('priority') == 'high':
                multiplier = self.settings.get('high_priority_multiplier', 2.0)
                points_to_award = int(points_to_award * multiplier)
            
            if details and details.get('completed_early'):
                bonus = self.settings.get('deadline_bonus', 5)
                points_to_award += bonus
                
        elif action_type == 'project_completion':
            points_to_award = self.settings.get('project_completion_bonus', 50)
        
        if points_to_award > 0:
            try:
                session = get_db_session()
                user_points = await self._get_or_create_user_points(session, user_id)
                
                old_level = await self._calculate_level(user_points.points)
                user_points.points += points_to_award
                new_level = await self._calculate_level(user_points.points)
                
                session.commit()
                session.close()
                
                # Send notification if enabled
                if self.settings.get('notify_points_earned', True):
                    await self._send_points_notification(user_id, points_to_award, action_type, old_level, new_level)
                
                return {'points_awarded': points_to_award, 'level_up': new_level > old_level}
            except Exception as e:
                logger.error(f"Error awarding points: {e}")
        
        return None

    async def _send_points_notification(self, user_id: str, points: int, action_type: str, old_level: int, new_level: int):
        """Send Discord notification for points earned"""
        try:
            user = await self.bot.fetch_user(int(user_id))
            if user:
                embed = discord.Embed(
                    title="🎉 Points Earned!",
                    description=f"**You've earned {points} points!** ✨",
                    color=GAME_VISUALS['success_color']
                )
                
                action_descriptions = {
                    'task_completion': '📝 Task Completion',
                    'project_completion': '🚀 Project Completion',
                    'attendance': '⏰ Good Attendance',
                    'bonus': '🌟 Special Achievement'
                }
                
                embed.add_field(
                    name="🎯 Earned For",
                    value=action_descriptions.get(action_type, action_type.replace('_', ' ').title()),
                    inline=True
                )
                
                if new_level > old_level:
                    embed.add_field(
                        name="🆙 LEVEL UP!",
                        value=f"Level {old_level} → Level {new_level}",
                        inline=True
                    )
                    embed.set_image(url=GAME_VISUALS['levelup_gif'])
                
                await user.send(embed=embed)
        except Exception as e:
            logger.debug(f"Could not send points notification to user {user_id}: {e}")

    @app_commands.command(name="reload_settings", description="Reload rewards settings from file (Admin only)")
    @app_commands.default_permissions(administrator=True)
    async def reload_settings_command(self, interaction: discord.Interaction):
        """Reload rewards settings from JSON file"""
        try:
            old_settings = self.settings.copy()
            self.reload_settings()
            
            embed = discord.Embed(
                title="⚙️ Settings Reloaded Successfully!",
                description="**Rewards settings have been reloaded from file!** 🔄",
                color=GAME_VISUALS['info_color']
            )
            
            # Show key changes
            changes = []
            for key, new_value in self.settings.items():
                if key in old_settings and old_settings[key] != new_value:
                    changes.append(f"• {key}: {old_settings[key]} → {new_value}")
            
            if changes:
                embed.add_field(
                    name="📝 Settings Changed",
                    value="```\n" + "\n".join(changes[:10]) + "```",
                    inline=False
                )
            else:
                embed.add_field(
                    name="ℹ️ No Changes",
                    value="Settings are already up to date",
                    inline=False
                )
            
            embed.set_footer(text=f"Reloaded by {interaction.user.name}")
            await interaction.response.send_message(embed=embed)
            
        except Exception as e:
            logger.error(f"Error reloading settings: {e}")
            error_embed = discord.Embed(
                title="❌ Failed to Reload Settings",
                description="Something went wrong while reloading settings! 🔄",
                color=0xFF6B6B
            )
            await interaction.response.send_message(embed=error_embed, ephemeral=True)

    @app_commands.command(name="points", description="Check your points and level")
    async def points(self, interaction: discord.Interaction):
        try:
            session = get_db_session()
            user_points = session.query(UserPoints).filter_by(user_id=str(interaction.user.id)).first()
            
            if not user_points:
                embed = discord.Embed(
                    title="🎮 Your Gaming Profile",
                    description="**Welcome to the adventure!** 🌟\n*Time to start earning those points!*",
                    color=GAME_VISUALS['level_colors'][0]
                )
                embed.set_thumbnail(url=interaction.user.display_avatar.url)
                embed.add_field(name="💰 Current Points", value="```yaml\n0 points```", inline=True)
                embed.add_field(name="🏆 Current Level", value="```yaml\n🌱 Level 1 - Beginner```", inline=True)
                
                points_per_level = self.settings.get('points_per_level', 100)
                embed.add_field(name="📊 Progress", value=f"```\n[░░░░░░░░░░] 0/{points_per_level} XP```", inline=False)
                embed.set_footer(text="Complete tasks and check-in daily to earn points! ✨")
                embed.set_image(url="https://media.giphy.com/media/l0HlBO7eyXzSZkJri/giphy.gif")
            else:
                level = await self._calculate_level(user_points.points)
                points_per_level = self.settings.get('points_per_level', 100)
                points_to_next = points_per_level - (user_points.points % points_per_level)
                level_badge = create_level_badge(level)
                xp_bar = create_xp_bar(user_points.points, level)
                current_xp = user_points.points % points_per_level
                
                embed = discord.Embed(
                    title="",
                    description="",
                    color=GAME_VISUALS['level_colors'][min(level-1, len(GAME_VISUALS['level_colors'])-1)]
                )
                
                # Gaming Profile Header - Full Width
                profile_header = f"""
**🎮 {interaction.user.name.upper()}'S GAMING PROFILE 🎮**
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

⚡ **PLAYER STATS** ⚡

┏━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┓
┃  💰 **CURRENT POINTS:** `{user_points.points:,} points`
┃  🏆 **CURRENT LEVEL:** `{level_badge} Level {level}`
┃  🎯 **NEXT LEVEL:** `{points_to_next} points needed`
┗━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┛
                """
                
                embed.add_field(
                    name="⚡ GAMING STATUS",
                    value=profile_header,
                    inline=False
                )
                
                # Progress Section - Full Width
                progress_section = f"""
**📈 LEVEL PROGRESS TO LEVEL {level + 1}:**
{xp_bar}

📊 **{current_xp}/{points_per_level} XP** • **{((current_xp/points_per_level)*100):.1f}%** complete
                """
                
                embed.add_field(
                    name="🎯 EXPERIENCE TRACKER",
                    value=progress_section,
                    inline=False
                )
                
                # Achievement Section - Full Width
                achievement_text = ""
                if level >= 10:
                    achievement_text = "🏆 **MASTER ACHIEVER** 🔥 • You've reached elite status!"
                elif level >= 5:
                    achievement_text = "⭐ **RISING STAR** 🚀 • Keep climbing to greatness!"
                elif level >= 3:
                    achievement_text = "🌟 **SKILLED PERFORMER** • You're making excellent progress!"
                else:
                    achievement_text = "🌱 **GROWING TALENT** • Your journey to excellence has begun!"
                
                achievement_section = f"""
**🏅 CURRENT ACHIEVEMENT STATUS:**
{achievement_text}

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
💪 **Keep going! You're {points_to_next} points away from leveling up!**
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
                """
                
                embed.add_field(
                    name="🏆 ACHIEVEMENTS & MOTIVATION",
                    value=achievement_section,
                    inline=False
                )
                
                embed.set_thumbnail(url=interaction.user.display_avatar.url)
                embed.set_image(url=GAME_VISUALS['points_gif'])
            
            session.close()
            await interaction.response.send_message(embed=embed)
            
        except Exception as e:
            logger.error(f"Error checking points: {e}")
            error_embed = discord.Embed(
                title="❌ Oops! Points Error",
                description="Couldn't fetch your points right now! 🔄",
                color=0xFF6B6B
            )
            error_embed.set_thumbnail(url="https://media.giphy.com/media/3oEjHCWdU7F4hkcudy/giphy.gif")
            await interaction.response.send_message(embed=error_embed, ephemeral=True)

    @app_commands.command(name="leaderboard", description="Show points leaderboard")
    async def leaderboard(self, interaction: discord.Interaction):
        try:
            session = get_db_session()
            top_users = session.query(UserPoints).order_by(UserPoints.points.desc()).limit(10).all()
            
            if not top_users:
                embed = discord.Embed(
                    title="🏆 Points Leaderboard",
                    description="**The competition hasn't started yet!** 🌟\n*Be the first to earn points and claim the crown!*",
                    color=GAME_VISUALS['gold_color']
                )
                embed.set_image(url="https://media.giphy.com/media/l0HlBO7eyXzSZkJri/giphy.gif")
            else:
                embed = discord.Embed(
                    title="🏆 Hall of Fame - Points Leaderboard",
                    description="**🌟 Our top performers! 🌟**",
                    color=GAME_VISUALS['gold_color']
                )
                embed.set_image(url=GAME_VISUALS['crown_image'])
                
                leaderboard_text = ""
                medal_emojis = ["🥇", "🥈", "🥉", "4️⃣", "5️⃣", "6️⃣", "7️⃣", "8️⃣", "9️⃣", "🔟"]
                
                for i, user_points in enumerate(top_users, 1):
                    try:
                        user = await self.bot.fetch_user(int(user_points.user_id))
                        level = await self._calculate_level(user_points.points)
                        level_badge = create_level_badge(level)
                        
                        medal = medal_emojis[i-1] if i <= 10 else "•"
                        if i == 1:
                            leaderboard_text += f"{medal} **{user.name}** - {user_points.points:,} pts ({level_badge})\n"
                        else:
                            leaderboard_text += f"{medal} {user.name} - {user_points.points:,} pts (Level {level})\n"
                    except:
                        leaderboard_text += f"{medal_emojis[i-1]} Unknown User - {user_points.points:,} points\n"
                
                embed.add_field(
                    name="🎯 Top Performers",
                    value=f"```yaml\n{leaderboard_text}```",
                    inline=False
                )
                
                # Add your rank if not in top 10
                user_rank = session.query(UserPoints).filter(
                    UserPoints.points > session.query(UserPoints).filter_by(user_id=str(interaction.user.id)).first().points if session.query(UserPoints).filter_by(user_id=str(interaction.user.id)).first() else 0
                ).count() + 1
                
                if user_rank > 10:
                    embed.add_field(
                        name="📍 Your Position", 
                        value=f"```\nRank #{user_rank}```", 
                        inline=True
                    )
                
                embed.set_footer(text="Keep climbing! Every point counts! 🚀")
            
            session.close()
            await interaction.response.send_message(embed=embed)
            
        except Exception as e:
            logger.error(f"Error showing leaderboard: {e}")
            error_embed = discord.Embed(
                title="❌ Leaderboard Error",
                description="Couldn't load the leaderboard right now! 🔄",
                color=0xFF6B6B
            )
            await interaction.response.send_message(embed=error_embed, ephemeral=True)

    @app_commands.command(name="add_points", description="Add points to a user (Admin only)")
    @app_commands.describe(
        user="User to give points to",
        points="Number of points to add (must be positive)",
        reason="Reason for giving points"
    )
    @app_commands.default_permissions(administrator=True)
    async def add_points(self, interaction: discord.Interaction, user: discord.Member, points: int, reason: str):
        try:
            if points <= 0:
                error_embed = discord.Embed(
                    title="⚠️ Invalid Points Amount",
                    description="**Points must be a positive number!** 🔢\n*Try again with a value greater than 0.*",
                    color=0xFF6B6B
                )
                error_embed.set_thumbnail(url="https://media.giphy.com/media/14uQ3cOFteDaU/giphy.gif")
                await interaction.response.send_message(embed=error_embed, ephemeral=True)
                return
            
            session = get_db_session()
            user_points = await self._get_or_create_user_points(session, str(user.id))
            
            old_level = await self._calculate_level(user_points.points)
            user_points.points += points
            new_level = await self._calculate_level(user_points.points)
            
            session.commit()
            
            #award embed - Full Width Design
            embed = discord.Embed(
                title="",
                description="",
                color=GAME_VISUALS['level_colors'][min(new_level-1, len(GAME_VISUALS['level_colors'])-1)]
            )
            
            # Hero Section - Full Width Header
            hero_section = f"""
**✨ POINTS AWARDED SUCCESSFULLY! ✨**
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

🎯 **{user.name}** has been rewarded by **{interaction.user.name}**!

┏━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┓
┃  **🎁 POINTS AWARDED:** `+{points:,} points`
┃  **💰 NEW TOTAL:** `{user_points.points:,} points`  
┃  **🏆 CURRENT LEVEL:** `{create_level_badge(new_level)} Level {new_level}`
┗━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┛
            """
            
            embed.add_field(
                name="🎊 REWARD SUMMARY",
                value=hero_section,
                inline=False
            )
            
            # Reason Section - Full Width
            embed.add_field(
                name="📝 REASON FOR AWARD",
                value=f"```📋 {reason}```",
                inline=False
            )
            
            # XP Progress bar - Full Width with enhanced visual
            xp_bar = create_xp_bar(user_points.points, new_level)
            points_per_level = self.settings.get('points_per_level', 100)
            current_xp = user_points.points % points_per_level
            points_to_next = points_per_level - current_xp
            
            progress_section = f"""
**Level Progress to Next Level:**
{xp_bar}

📊 **{current_xp}/{points_per_level} XP** • **{points_to_next} points** until Level {new_level + 1}
            """
            
            embed.add_field(
                name="📈 EXPERIENCE PROGRESS",
                value=progress_section,
                inline=False
            )
            
            # Footer with achievement info
            achievement_footer = f"""
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
🌟 **Awarded by {interaction.user.name}** • Keep up the excellent work!
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
            """
            
            embed.add_field(
                name="",
                value=achievement_footer,
                inline=False
            )
            
            embed.set_thumbnail(url=user.display_avatar.url)
            
            # Add celebration GIF
            embed.set_image(url=GAME_VISUALS['levelup_gif'])
            embed.set_footer(text=f"Awarded by {interaction.user.name} • Keep up the great work! 🌟")
            
            await interaction.response.send_message(embed=embed)
            
            # If user leveled up, send congratulations
            if new_level > old_level:
                level_up_embed = discord.Embed(
                    title="🎊 LEVEL UP ACHIEVEMENT!",
                    description=f"**🎉 Congratulations {user.mention}!**\n*You've reached {create_level_badge(new_level)} - Level {new_level}!*",
                    color=GAME_VISUALS['level_colors'][min(new_level-1, len(GAME_VISUALS['level_colors'])-1)]
                )
                level_up_embed.set_image(url="https://media.giphy.com/media/g9582DNuQppxC/giphy.gif")  # Epic level up GIF
                level_up_embed.set_footer(text="🚀 Your hard work is paying off!")
                await interaction.followup.send(embed=level_up_embed)
            
            session.close()
            
        except Exception as e:
            logger.error(f"Error adding points: {e}")
            error_embed = discord.Embed(
                title="❌ Failed to Award Points",
                description="Something went wrong while awarding points! 🔄",
                color=0xFF6B6B
            )
            await interaction.response.send_message(embed=error_embed, ephemeral=True)

    @app_commands.command(name="create_reward", description="Create a new reward (Admin only)")
    @app_commands.describe(
        name="Name of the reward",
        description="Description of what the reward includes",
        points_required="Points required to redeem this reward"
    )
    @app_commands.default_permissions(administrator=True)
    async def create_reward(self, interaction: discord.Interaction, name: str, description: str, points_required: int):
        try:
            # Validate points requirement using settings
            min_points = self.settings.get('min_points_required', 50)
            max_points = self.settings.get('max_points_required', 2000)
            
            if points_required <= 0:
                error_embed = discord.Embed(
                    title="⚠️ Invalid Points Requirement",
                    description="**Points required must be positive!** 🔢\n*Rewards need to cost at least 1 point.*",
                    color=0xFF6B6B
                )
                error_embed.set_thumbnail(url="https://media.giphy.com/media/14uQ3cOFteDaU/giphy.gif")
                await interaction.response.send_message(embed=error_embed, ephemeral=True)
                return
            
            if points_required < min_points:
                error_embed = discord.Embed(
                    title="⚠️ Points Too Low",
                    description=f"**Minimum points required for rewards is {min_points}!** 🔢\n*This ensures rewards maintain their value.*",
                    color=0xFF6B6B
                )
                await interaction.response.send_message(embed=error_embed, ephemeral=True)
                return
            
            if points_required > max_points:
                error_embed = discord.Embed(
                    title="⚠️ Points Too High",
                    description=f"**Maximum points allowed for rewards is {max_points}!** 🔢\n*This prevents excessive point inflation.*",
                    color=0xFF6B6B
                )
                await interaction.response.send_message(embed=error_embed, ephemeral=True)
                return
            
            session = get_db_session()
            reward = Reward(
                name=name,
                description=description,
                points_required=points_required
            )
            
            session.add(reward)
            session.commit()
            
            # Create beautiful reward creation embed
            embed = discord.Embed(
                title="🎁 New Reward Created Successfully!",
                description="**A new reward is now available for redemption!** ✨",
                color=GAME_VISUALS['gold_color']
            )
            
            embed.set_author(name=f"🛠️ Created by {interaction.user.name}", icon_url=interaction.user.display_avatar.url)
            
            embed.add_field(
                name="🏷️ Reward Name", 
                value=f"```yaml\n{name}```", 
                inline=True
            )
            embed.add_field(
                name="💎 Points Required", 
                value=f"```yaml\n{points_required:,} points```", 
                inline=True
            )
            embed.add_field(
                name="📋 Reward ID", 
                value=f"```yaml\n#{reward.id}```", 
                inline=True
            )
            
            embed.add_field(
                name="📝 Description", 
                value=f"```\n{description}```", 
                inline=False
            )
            
            # Add celebration GIF
            embed.set_image(url="https://media.giphy.com/media/3oz8xAFtqoOUUrsh7W/giphy.gif")  # Gift/present GIF
            embed.set_footer(text="Use /rewards to see all available rewards! 🎯")
            
            # Notify about new reward if enabled
            if self.settings.get('notify_new_rewards', True):
                await self._announce_new_reward(interaction.guild, reward)
            
            session.close()
            await interaction.response.send_message(embed=embed)
            
        except Exception as e:
            logger.error(f"Error creating reward: {e}")
            error_embed = discord.Embed(
                title="❌ Failed to Create Reward",
                description="Something went wrong while creating the reward! 🔄",
                color=0xFF6B6B
            )
            await interaction.response.send_message(embed=error_embed, ephemeral=True)

    async def _announce_new_reward(self, guild, reward):
        """Announce new reward to all users if notifications are enabled"""
        try:
            # Find a general channel to announce in
            general_channel = None
            for channel in guild.text_channels:
                if any(name in channel.name.lower() for name in ['general', 'announcements', 'rewards', 'gaming']):
                    general_channel = channel
                    break
            
            if general_channel:
                embed = discord.Embed(
                    title="🎁 New Reward Available!",
                    description=f"**{reward.name}** is now available in the reward shop! ✨",
                    color=GAME_VISUALS['gold_color']
                )
                embed.add_field(name="💎 Cost", value=f"{reward.points_required:,} points", inline=True)
                embed.add_field(name="📝 Description", value=reward.description, inline=False)
                embed.set_footer(text="Use /rewards to see all available rewards!")
                
                await general_channel.send(embed=embed)
        except Exception as e:
            logger.debug(f"Could not announce new reward: {e}")

    @app_commands.command(name="delete_reward", description="Delete a reward from the system (Admin only)")
    @app_commands.describe(reward_id="ID of the reward to delete")
    @app_commands.default_permissions(administrator=True)
    async def delete_reward(self, interaction: discord.Interaction, reward_id: int):
        try:
            session = get_db_session()
            reward = session.query(Reward).filter_by(id=reward_id).first()
            
            if not reward:
                error_embed = discord.Embed(
                    title="❌ Reward Not Found",
                    description=f"**No reward found with ID: #{reward_id}**\n*Check `/rewards` for available rewards!*",
                    color=GAME_VISUALS['level_colors'][4]  # Red color
                )
                error_embed.set_thumbnail(url="https://media.giphy.com/media/14uQ3cOFteDaU/giphy.gif")
                error_embed.add_field(name="💡 Tip", value="Use `/rewards` to see all available rewards and their IDs!", inline=False)
                await interaction.response.send_message(embed=error_embed, ephemeral=True)
                return
            
            # Store reward info before deletion
            reward_name = reward.name
            reward_description = reward.description
            reward_points = reward.points_required
            
            # Delete the reward
            session.delete(reward)
            session.commit()
            
            # Create beautiful deletion confirmation embed
            embed = discord.Embed(
                title="🗑️ Reward Deleted Successfully!",
                description="**The reward has been permanently removed from the system!** ✨",
                color=GAME_VISUALS['level_colors'][4]  # Red color for deletion
            )
            
            embed.set_author(name=f"🛠️ Admin Action by {interaction.user.name}", icon_url=interaction.user.display_avatar.url)
            
            embed.add_field(
                name="🏷️ Deleted Reward", 
                value=f"```yaml\n{reward_name}```", 
                inline=True
            )
            embed.add_field(
                name="💎 Points Required", 
                value=f"```yaml\n{reward_points:,} points```", 
                inline=True
            )
            embed.add_field(
                name="📋 Reward ID", 
                value=f"```yaml\n#{reward_id}```", 
                inline=True
            )
            
            embed.add_field(
                name="📝 Description", 
                value=f"```\n{reward_description}```", 
                inline=False
            )
            
            embed.add_field(
                name="⚠️ Important Note", 
                value="• This action cannot be undone\n• Users can no longer redeem this reward\n• Previously redeemed instances remain valid", 
                inline=False
            )
            
            # Add deletion GIF
            embed.set_image(url="https://media.giphy.com/media/l378bu6ZYmzS6nBrW/giphy.gif")  # Deletion/trash GIF
            embed.set_footer(text="Reward deleted permanently • Use /create_reward to add new rewards")
            
            await interaction.response.send_message(embed=embed)
            
            # Log the deletion
            logger.info(f"Reward '{reward_name}' (ID: {reward_id}) deleted by {interaction.user.name} ({interaction.user.id})")
            
        except Exception as e:
            logger.error(f"Error deleting reward: {e}")
            error_embed = discord.Embed(
                title="❌ Failed to Delete Reward",
                description="Something went wrong while deleting the reward! 🔄",
                color=GAME_VISUALS['level_colors'][4]
            )
            await interaction.response.send_message(embed=error_embed, ephemeral=True)

    @app_commands.command(name="rewards", description="View all available rewards")
    async def list_rewards(self, interaction: discord.Interaction):
        try:
            session = get_db_session()
            rewards = session.query(Reward).filter_by(is_active=True).all()
            
            if not rewards:
                embed = discord.Embed(
                    title="🎁 Reward Shop",
                    description="**No rewards available yet!** 🛍️\n*Administrators can create rewards using `/create_reward`*",
                    color=GAME_VISUALS['gold_color']
                )
                embed.set_image(url="https://media.giphy.com/media/l0HlBO7eyXzSZkJri/giphy.gif")
                embed.set_footer(text="Check back later for exciting rewards! ✨")
            else:
                # Get user's points
                user_points = await self._get_or_create_user_points(session, str(interaction.user.id))
                user_level = await self._calculate_level(user_points.points)
                
                embed = discord.Embed(
                    title="🎁 Reward Shop - Available Rewards",
                    description=f"**Welcome to the Reward Shop!** 🛍️\n*Spend your hard-earned points on amazing rewards!*",
                    color=GAME_VISUALS['gold_color']
                )
                
                embed.set_author(name=f"💰 {interaction.user.name}'s Wallet", icon_url=interaction.user.display_avatar.url)
                embed.set_thumbnail(url=interaction.user.display_avatar.url)
                
                # Show user's current status
                embed.add_field(
                    name="💰 Your Points", 
                    value=f"```yaml\n{user_points.points:,} points```", 
                    inline=True
                )
                embed.add_field(
                    name="🏆 Your Level", 
                    value=f"```yaml\n{create_level_badge(user_level)}\nLevel {user_level}```", 
                    inline=True
                )
                embed.add_field(
                    name="🛒 Available Rewards", 
                    value=f"```yaml\n{len(rewards)} reward{'s' if len(rewards) != 1 else ''}```", 
                    inline=True
                )
                
                # Add separator
                embed.add_field(name="━━━━━━━━━━━━━━━━━━━━━━━━━━", value="", inline=False)
                
                for reward in rewards:
                    can_afford = user_points.points >= reward.points_required
                    status_emoji = "✅" if can_afford else "❌"
                    price_color = "+" if can_afford else "-"
                    
                    embed.add_field(
                        name=f"{status_emoji} {reward.name} (ID: #{reward.id})",
                        value=f"```diff\n{price_color} {reward.points_required:,} points required\n```**Description:** {reward.description}\n{'🎯 **Ready to redeem!**' if can_afford else '💪 **Keep earning points!**'}",
                        inline=False
                    )
                
                embed.set_image(url="https://media.giphy.com/media/3oz8xAFtqoOUUrsh7W/giphy.gif")
                embed.set_footer(text="💡 Use /redeem <reward_id> to redeem a reward!")
            
            await interaction.response.send_message(embed=embed, ephemeral=True)
            
        except Exception as e:
            logger.error(f"Error listing rewards: {e}")
            error_embed = discord.Embed(
                title="❌ Cannot Load Reward Shop",
                description="Couldn't load the reward shop right now! 🔄",
                color=0xFF6B6B
            )
            await interaction.response.send_message(embed=error_embed, ephemeral=True)

    @app_commands.command(name="redeem", description="Redeem a reward with your points")
    @app_commands.describe(reward_id="ID of the reward you want to redeem")
    async def redeem_reward(self, interaction: discord.Interaction, reward_id: int):
        session = None
        try:
            session = get_db_session()
            reward = session.query(Reward).filter_by(id=reward_id, is_active=True).first()
            
            if not reward:
                error_embed = discord.Embed(
                    title="❌ Reward Not Found",
                    description=f"**No reward found with ID: #{reward_id}**\n*Check `/rewards` for available rewards!*",
                    color=0xFF6B6B
                )
                error_embed.set_thumbnail(url="https://media.giphy.com/media/14uQ3cOFteDaU/giphy.gif")
                error_embed.add_field(name="💡 Tip", value="Use `/rewards` to see all available rewards and their IDs!", inline=False)
                await interaction.response.send_message(embed=error_embed, ephemeral=True)
                return
            
            user_points = await self._get_or_create_user_points(session, str(interaction.user.id))
            
            if user_points.points < reward.points_required:
                needed_points = reward.points_required - user_points.points
                error_embed = discord.Embed(
                    title="💸 Insufficient Points",
                    description=f"**You need {needed_points:,} more points to redeem this reward!** 💪",
                    color=0xFF6B6B
                )
                error_embed.set_thumbnail(url=interaction.user.display_avatar.url)
                
                error_embed.add_field(
                    name="💰 Your Points", 
                    value=f"```yaml\n{user_points.points:,} points```", 
                    inline=True
                )
                error_embed.add_field(
                    name="💎 Required Points", 
                    value=f"```yaml\n{reward.points_required:,} points```", 
                    inline=True
                )
                error_embed.add_field(
                    name="📈 Still Needed", 
                    value=f"```yaml\n{needed_points:,} points```", 
                    inline=True
                )
                
                error_embed.set_image(url="https://media.giphy.com/media/l0HlBO7eyXzSZkJri/giphy.gif")
                error_embed.set_footer(text="Keep earning points and come back! 🚀")
                await interaction.response.send_message(embed=error_embed, ephemeral=True)
                return
            
            # Deduct points and process redemption
            user_points.points -= reward.points_required
            
            # Create redemption record for history tracking
            from models.database import RewardRedemption, get_ist_now
            redemption_time = get_ist_now()
            
            redemption = RewardRedemption(
                user_id=str(interaction.user.id),
                reward_id=reward.id,
                points_spent=reward.points_required,
                redeemed_via='discord_bot'
            )
            session.add(redemption)
            
            session.commit()
            
            # Create beautiful redemption embed
            embed = discord.Embed(
                title="🎉 Reward Redeemed Successfully!",
                description=f"**Congratulations!** You've successfully redeemed **{reward.name}**! ✨",
                color=GAME_VISUALS['success_color']
            )
            
            embed.set_author(name=f"🛍️ {interaction.user.name}'s Purchase", icon_url=interaction.user.display_avatar.url)
            embed.set_thumbnail(url=interaction.user.display_avatar.url)
            
            embed.add_field(
                name="🎁 Reward Redeemed", 
                value=f"```yaml\n{reward.name}```", 
                inline=True
            )
            embed.add_field(
                name="💸 Points Spent", 
                value=f"```yaml\n{reward.points_required:,} points```", 
                inline=True
            )
            embed.add_field(
                name="💰 Points Remaining", 
                value=f"```yaml\n{user_points.points:,} points```", 
                inline=True
            )
            
            embed.add_field(
                name="📝 What You Get", 
                value=f"```\n{reward.description}```", 
                inline=False
            )
            
            # Add celebration GIF
            embed.set_image(url="https://media.giphy.com/media/artj92V8o75VPL7AeQ/giphy.gif")
            embed.set_footer(text="🎯 Enjoy your reward! Contact an admin for fulfillment.")
            
            await interaction.response.send_message(embed=embed)
            
            # Notify admins with beautiful notification
            admin_embed = discord.Embed(
                title="🎁 Reward Redemption Alert (Discord Bot)",
                description=f"**{interaction.user.name} has redeemed a reward via Discord bot!** 🛍️",
                color=GAME_VISUALS['info_color']
            )
            admin_embed.set_thumbnail(url=interaction.user.display_avatar.url)
            admin_embed.add_field(name="👤 User", value=interaction.user.mention, inline=True)
            admin_embed.add_field(name="🎁 Reward", value=reward.name, inline=True)
            admin_embed.add_field(name="💸 Points Spent", value=f"{reward.points_required:,}", inline=True)
            admin_embed.add_field(name="💰 User's Remaining Points", value=f"{user_points.points:,}", inline=True)
            admin_embed.add_field(name="📝 Reward Details", value=reward.description, inline=False)
            admin_embed.add_field(name="🤖 Redemption Method", value="Discord Bot Command", inline=True)
            admin_embed.add_field(name="🕐 Timestamp", value=redemption_time.strftime('%Y-%m-%d %H:%M:%S IST'), inline=True)
            admin_embed.set_footer(text="Please fulfill this reward for the user! 🚀")
            
            # Send notification to administrators
            for member in interaction.guild.members:
                if member.guild_permissions.administrator and not member.bot:
                    try:
                        await member.send(embed=admin_embed)
                    except:
                        pass  # User has DMs disabled
            
            logger.info(f"Reward {reward.id} redeemed by user {interaction.user.id} via Discord bot")
            
        except Exception as e:
            logger.error(f"Error redeeming reward via Discord bot: {e}")
            error_embed = discord.Embed(
                title="❌ Redemption Failed",
                description="Something went wrong while redeeming your reward! 🔄",
                color=0xFF6B6B
            )
            await interaction.response.send_message(embed=error_embed, ephemeral=True)
        finally:
            if session:
                session.close()

async def setup(bot):
    await bot.add_cog(GamificationSystem(bot)) 