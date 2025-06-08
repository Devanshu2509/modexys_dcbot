import discord
from discord import app_commands
from discord.ext import commands
from models.database import UserPoints, Reward, Task, get_db_session
from datetime import datetime
import logging
import math
import os

logger = logging.getLogger(__name__)

# Visual constants for gamification
GAME_VISUALS = {
    'points_gif': 'https://media.giphy.com/media/3oriNYQX2lC6dfW2Ji/giphy.gif',  # Coins/points GIF
    'leaderboard_gif': 'https://media.giphy.com/media/26tPoyDhjiJ2g7rEs/giphy.gif',  # Trophy/winner GIF
    'levelup_gif': 'https://media.giphy.com/media/35HTaxVJWzp2QOShct/giphy.gif',  # Level up celebration
    'crown_image': 'https://images.unsplash.com/photo-1578662996442-48f60103fc96?w=800&h=400&fit=crop',
    'gold_color': 0xFFD700,
    'silver_color': 0xC0C0C0,
    'bronze_color': 0xCD7F32,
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

def create_xp_bar(current_points: int, level: int) -> str:
    """Create a visual XP progress bar"""
    points_in_level = current_points % 100
    progress = int(points_in_level / 10)
    bar = "█" * progress + "░" * (10 - progress)
    return f"[{bar}] {points_in_level}/100 XP"

class GamificationSystem(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    async def _get_or_create_user_points(self, session, user_id: str) -> UserPoints:
        """Get or create user points record"""
        user_points = session.query(UserPoints).filter_by(user_id=user_id).first()
        if not user_points:
            user_points = UserPoints(user_id=user_id)
            session.add(user_points)
            session.commit()
        return user_points

    async def _calculate_level(self, points: int) -> int:
        """Calculate level based on points"""
        return math.floor(math.sqrt(points / 100)) + 1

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
                embed.add_field(name="📊 Progress", value="```\n[░░░░░░░░░░] 0/100 XP```", inline=False)
                embed.set_footer(text="Complete tasks and check-in daily to earn points! ✨")
                embed.set_image(url="https://media.giphy.com/media/l0HlBO7eyXzSZkJri/giphy.gif")  # Adventure GIF
            else:
                level = (user_points.points // 100) + 1
                points_to_next = 100 - (user_points.points % 100)
                level_badge = create_level_badge(level)
                xp_bar = create_xp_bar(user_points.points, level)
                
                embed = discord.Embed(
                    title="🎮 Your Gaming Profile",
                    color=GAME_VISUALS['level_colors'][min(level-1, len(GAME_VISUALS['level_colors'])-1)]
                )
                embed.set_author(name=f"⚡ {interaction.user.name}", icon_url=interaction.user.display_avatar.url)
                embed.set_thumbnail(url=interaction.user.display_avatar.url)
                
                # Points section with visual styling
                embed.add_field(
                    name="💰 Current Points", 
                    value=f"```yaml\n{user_points.points:,} points```", 
                    inline=True
                )
                
                # Level section with badge
                embed.add_field(
                    name="🏆 Current Level", 
                    value=f"```yaml\n{level_badge}\nLevel {level}```", 
                    inline=True
                )
                
                # Next level progress
                embed.add_field(
                    name="🎯 Next Level", 
                    value=f"```yaml\n{points_to_next} points needed```", 
                    inline=True
                )
                
                # XP Progress bar
                embed.add_field(
                    name="📊 Level Progress", 
                    value=f"```\n{xp_bar}```", 
                    inline=False
                )
                
                # Add achievements based on level
                if level >= 10:
                    embed.add_field(name="🏆 Achievement", value="**Master Achiever** 🔥", inline=True)
                elif level >= 5:
                    embed.add_field(name="⭐ Achievement", value="**Rising Star** 🚀", inline=True)
                
                embed.set_image(url=GAME_VISUALS['points_gif'])
                embed.set_footer(text=f"Keep going! You're {points_to_next} points away from leveling up! 💪")
            
            await interaction.response.send_message(embed=embed)
            
        except Exception as e:
            logger.error(f"Error checking points: {e}")
            error_embed = discord.Embed(
                title="❌ Oops! Points Error",
                description="Couldn't fetch your points right now! 🔄",
                color=0xFF6B6B
            )
            error_embed.set_thumbnail(url="https://media.giphy.com/media/14uQ3cOFteDaU/giphy.gif")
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
                        level = (user_points.points // 100) + 1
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
            
            old_level = (user_points.points // 100) + 1
            user_points.points += points
            new_level = (user_points.points // 100) + 1
            
            session.commit()
            
            #award embed
            embed = discord.Embed(
                title="✨ Points Awarded Successfully!",
                description=f"**{user.name} has been rewarded!** 🎊",
                color=GAME_VISUALS['level_colors'][min(new_level-1, len(GAME_VISUALS['level_colors'])-1)]
            )
            
            embed.set_author(name=f"🎯 Admin Action by {interaction.user.name}", icon_url=interaction.user.display_avatar.url)
            embed.set_thumbnail(url=user.display_avatar.url)
            
            # Points details with beautiful styling
            embed.add_field(
                name="🎁 Points Awarded", 
                value=f"```yaml\n+{points:,} points```", 
                inline=True
            )
            embed.add_field(
                name="💰 New Total", 
                value=f"```yaml\n{user_points.points:,} points```", 
                inline=True
            )
            embed.add_field(
                name="🏆 Current Level", 
                value=f"```yaml\n{create_level_badge(new_level)}\nLevel {new_level}```", 
                inline=True
            )
            
            embed.add_field(
                name="📝 Reason", 
                value=f"```\n{reason}```", 
                inline=False
            )
            
            # XP Progress bar
            xp_bar = create_xp_bar(user_points.points, new_level)
            embed.add_field(
                name="📊 Level Progress", 
                value=f"```\n{xp_bar}```", 
                inline=False
            )
            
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
            if points_required <= 0:
                error_embed = discord.Embed(
                    title="⚠️ Invalid Points Requirement",
                    description="**Points required must be positive!** 🔢\n*Rewards need to cost at least 1 point.*",
                    color=0xFF6B6B
                )
                error_embed.set_thumbnail(url="https://media.giphy.com/media/14uQ3cOFteDaU/giphy.gif")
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
            
            await interaction.response.send_message(embed=embed)
            
        except Exception as e:
            logger.error(f"Error creating reward: {e}")
            error_embed = discord.Embed(
                title="❌ Failed to Create Reward",
                description="Something went wrong while creating the reward! 🔄",
                color=0xFF6B6B
            )
            await interaction.response.send_message(embed=error_embed, ephemeral=True)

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
                user_level = (user_points.points // 100) + 1
                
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
            embed.set_image(url="https://media.giphy.com/media/artj92V8o75VPL7AeQ/giphy.gif")  # Celebration/purchase GIF
            embed.set_footer(text="🎯 Enjoy your reward! Contact an admin for fulfillment.")
            
            await interaction.response.send_message(embed=embed)
            
            # Notify admins with beautiful notification
            admin_embed = discord.Embed(
                title="🎁 Reward Redemption Alert",
                description=f"**{interaction.user.name} has redeemed a reward!** 🛍️",
                color=GAME_VISUALS['info_color']
            )
            admin_embed.set_thumbnail(url=interaction.user.display_avatar.url)
            admin_embed.add_field(name="👤 User", value=interaction.user.mention, inline=True)
            admin_embed.add_field(name="🎁 Reward", value=reward.name, inline=True)
            admin_embed.add_field(name="💸 Points Spent", value=f"{reward.points_required:,}", inline=True)
            admin_embed.add_field(name="💰 User's Remaining Points", value=f"{user_points.points:,}", inline=True)
            admin_embed.add_field(name="📝 Reward Details", value=reward.description, inline=False)
            admin_embed.set_footer(text="Please fulfill this reward for the user! 🚀")
            
            # Send notification to administrators
            for member in interaction.guild.members:
                if member.guild_permissions.administrator and not member.bot:
                    try:
                        await member.send(embed=admin_embed)
                    except:
                        pass  # User has DMs disabled
            
        except Exception as e:
            logger.error(f"Error redeeming reward: {e}")
            error_embed = discord.Embed(
                title="❌ Redemption Failed",
                description="Something went wrong while redeeming your reward! 🔄",
                color=0xFF6B6B
            )
            await interaction.response.send_message(embed=error_embed, ephemeral=True)

async def setup(bot):
    await bot.add_cog(GamificationSystem(bot)) 