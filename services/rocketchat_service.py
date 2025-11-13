import requests
from config.settings import settings

class RocketChatService:
    def __init__(self):
        self.base_url = settings.ROCKETCHAT_URL
        self.admin_user_id = settings.ROCKETCHAT_ADMIN_USER_ID
        self.admin_auth_token = settings.ROCKETCHAT_ADMIN_AUTH_TOKEN

    async def send_message_to_rocketchat(self, room_id: str, text: str):
        """Send a message back to a Rocket.Chat livechat room"""
        url = f"{self.base_url}/api/v1/chat.sendMessage"
        headers = {
            "X-User-Id": self.admin_user_id,
            "X-Auth-Token": self.admin_auth_token,
            "Content-Type": "application/json"
        }
        payload = {
            "message": {
                "rid": room_id,
                "msg": text
            }
        }
        try:
            response = requests.post(url, json=payload, headers=headers)
            response.raise_for_status()
            print(f"Bot replied in room {room_id}")
            return True
        except requests.exceptions.RequestException as e:
            print(f"Error sending message to Rocket.Chat: {e}")
            return False

# Global RocketChat service instance
rocketchat_service = RocketChatService()