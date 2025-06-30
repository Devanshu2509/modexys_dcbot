# 🔔 Notification System - HR Portal

A comprehensive notification system for the Discord Bot HR Portal that provides real-time updates and user-customizable notification preferences.

## 📋 Features

### 🌐 Web Notifications
- **In-app notifications** displayed in the web interface
- **Real-time notification center** with filtering and management
- **Notification badges** in navigation showing unread counts
- **Priority levels** (low, normal, high, urgent) with visual indicators
- **Action buttons** for quick navigation to related content
- **Expiration support** for time-sensitive notifications

### ⚙️ User Preferences
- **Granular notification settings** for different notification types
- **Separate controls** for web and Discord notifications
- **Quiet hours** to prevent notifications during specified times
- **Per-category toggles** (tasks, leaves, rewards, social activities, system)

### 🎯 Notification Types
- **Task Notifications**: New assignments, status updates, completions
- **Leave Management**: Approval/rejection notifications
- **Rewards**: Redemption confirmations and point updates
- **Social Activities**: Interactions and social features
- **System Messages**: Announcements and important updates

### 📱 Integration
- **Discord Integration**: Seamless integration with existing Discord bot notifications
- **Database Persistence**: All notifications stored in database with full history
- **API Endpoints**: RESTful API for notification management
- **Template Integration**: Built into existing UI with modern design

## 🗃️ Database Schema

### WebNotification Table
```sql
- id (Primary Key)
- user_id (Discord User ID)
- title (Notification title)
- message (Notification content)
- notification_type (task, leave, reward, social, system)
- priority (low, normal, high, urgent)
- icon (Emoji or icon identifier)
- color (UI color theme)
- action_url (Optional link for action button)
- action_text (Text for action button)
- is_read (Read status)
- is_dismissed (Dismissed status)
- read_at (Timestamp when read)
- expires_at (Optional expiration time)
- related_id (Optional reference to related entity)
- created_at (Creation timestamp)
```

### NotificationPreference Table
```sql
- id (Primary Key)
- user_id (Discord User ID)
- web_enabled (Enable web notifications)
- web_tasks, web_leaves, web_rewards, web_social, web_system (Category toggles)
- discord_enabled (Enable Discord notifications)
- discord_tasks, discord_leaves, discord_rewards, discord_social, discord_system (Category toggles)
- quiet_hours_enabled (Enable quiet hours)
- quiet_hours_start, quiet_hours_end (Quiet hours time range)
- created_at, updated_at (Timestamps)
```

## 🚀 Installation & Setup

### 1. Run Database Migration
```bash
python migrate_notifications.py
```

This will:
- Create the `web_notifications` table
- Create the `notification_preferences` table
- Optionally create sample notifications for testing

### 2. Update Dependencies
The notification system uses existing dependencies. No additional packages required.

### 3. Verify Integration
The system is automatically integrated into:
- Web application routes (`/notifications`, `/notifications/settings`)
- API endpoints (`/api/notifications/*`)
- Navigation (notification bell with badge)
- Template helpers (unread count function)

## 📡 API Endpoints

### Notification Management
- `GET /notifications` - Notification center page
- `GET /notifications/settings` - Settings page
- `GET /api/notifications` - Get notifications (with pagination/filtering)
- `POST /api/notifications/{id}/read` - Mark notification as read
- `POST /api/notifications/{id}/dismiss` - Dismiss notification
- `POST /api/notifications/mark-all-read` - Mark all as read
- `GET /api/notifications/unread-count` - Get unread count

### Settings Management
- `GET /api/notifications/settings` - Get user preferences
- `POST /api/notifications/settings` - Update preferences
- `POST /api/notifications/settings/reset` - Reset to defaults

## 🔧 Usage Examples

### Creating Notifications Programmatically

```python
from models.database import create_web_notification, notify_task_assigned

# Create a custom notification
notification = create_web_notification(
    session=session,
    user_id="123456789",
    title="Custom Notification",
    message="This is a custom notification message",
    notification_type='system',
    priority='high',
    icon='⚠️',
    color='red',
    action_url='/dashboard',
    action_text='View Dashboard'
)

# Use pre-built notification templates
notify_task_assigned(session, user_id, "Task Title", task_id)
notify_leave_status(session, user_id, 'approved', leave_id)
notify_reward_redeemed(session, user_id, "Reward Name", 100)
```

### Template Integration

```html
<!-- Get unread count in templates -->
{% set unread_count = get_unread_notification_count_template() %}

<!-- Display notification badge -->
{% if unread_count > 0 %}
<span class="notification-badge">{{ unread_count }}</span>
{% endif %}
```

### JavaScript API Usage

```javascript
// Mark notification as read
fetch(`/api/notifications/${notificationId}/read`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' }
});

// Get unread count
fetch('/api/notifications/unread-count')
    .then(response => response.json())
    .then(data => console.log('Unread count:', data.count));
```

## 🎨 UI Components

### Notification Center
- **Statistics Dashboard**: Total, unread, high priority, and daily counts
- **Filter Options**: All, unread only, by category
- **Notification List**: Chronological list with actions
- **Bulk Actions**: Mark all read, settings access

### Notification Settings
- **Web Notifications**: Enable/disable with category controls
- **Discord Notifications**: Separate settings for Discord integration
- **Quiet Hours**: Time-based notification suppression
- **Reset Options**: Restore default settings

### Navigation Integration
- **Notification Bell**: Header icon with unread badge
- **Sidebar Link**: Dedicated notifications section
- **Real-time Updates**: Auto-refreshing unread counts

## 🔄 Integration Points

### Existing Features Enhanced
1. **Task Assignment**: Creates web notifications when tasks are assigned
2. **Leave Management**: Notifies users of approval/rejection decisions
3. **Reward System**: Confirms successful redemptions
4. **Social Activities**: Future integration for social interactions

### Discord Bot Integration
- **Dual Notifications**: Both web and Discord notifications
- **Preference Respect**: Users can choose notification channels
- **Consistent Messaging**: Coordinated notification content

## 🛠️ Customization

### Adding New Notification Types
1. Add new type to `notification_type` enum values
2. Create helper function in `models/database.py`
3. Add category toggle to preferences table
4. Update settings template
5. Integrate into relevant application flows

### Custom Templates
The notification system uses these templates:
- `templates/notifications.html` - Notification center
- `templates/notification_settings.html` - Settings page
- `templates/base.html` - Navigation integration

### Styling
Uses Tailwind CSS with:
- Responsive design for mobile/desktop
- Dark mode support ready
- Consistent color scheme
- Smooth animations and transitions

## 📊 Analytics & Monitoring

### Built-in Statistics
- Total notifications sent
- Unread notification counts
- High priority notification tracking
- Daily read statistics

### Database Cleanup
- Automatic expired notification removal
- Configurable retention policies
- Dismissed notification archiving

## 🔒 Security & Privacy

### Access Control
- User-specific notifications only
- Session-based authentication required
- API endpoint authorization

### Data Privacy
- Notifications tied to Discord User IDs
- No sensitive data in notification content
- User-controlled retention via dismissal

## 🚨 Troubleshooting

### Common Issues

1. **Notifications not appearing**
   - Check user preferences settings
   - Verify database migration completed
   - Ensure user has valid Discord ID

2. **Unread count not updating**
   - Check template helper function
   - Verify JavaScript auto-refresh
   - Clear browser cache

3. **Settings not saving**
   - Check API endpoint responses
   - Verify database permissions
   - Review browser console for errors

### Debug Mode
Enable debug logging to troubleshoot:
```python
import logging
logging.getLogger('models.database').setLevel(logging.DEBUG)
```

## 🔮 Future Enhancements

### Planned Features
- **Email Notifications**: SMTP integration for email alerts
- **Push Notifications**: Browser push notification support
- **Notification Templates**: Admin-configurable message templates
- **Advanced Filtering**: Date ranges, priority filters, search
- **Notification Scheduling**: Delayed and recurring notifications

### Integration Opportunities
- **Calendar Integration**: Meeting and deadline reminders
- **Project Milestones**: Automated project update notifications
- **Performance Metrics**: Achievement and goal notifications
- **Team Communications**: Enhanced social and collaboration features

## 📞 Support

For issues or questions about the notification system:
1. Check this documentation
2. Review the troubleshooting section
3. Examine browser console for errors
4. Check server logs for backend issues

The notification system is designed to be robust, user-friendly, and highly customizable to meet the needs of your HR portal users. 