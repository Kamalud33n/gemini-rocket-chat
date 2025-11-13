import requests
from config.settings import settings

class RasaService:
    def __init__(self):
        self.server_url = settings.RASA_SERVER_URL
        self.model_url = settings.RASA_MODEL_URL
        self.confidence_threshold = settings.RASA_CONFIDENCE_THRESHOLD

    async def send_message_to_rasa(self, sender_id: str, message_text: str):
        """Send a user message to Rasa and get the bot's response with better error handling"""
        payload = {
            "sender": sender_id,
            "message": message_text
        }
        try:
            response = requests.post(self.server_url, json=payload, timeout=5)
            response.raise_for_status()
            return response.json()
        except requests.exceptions.RequestException as e:
            print(f"Error communicating with Rasa: {e}")
            return []
        except Exception as e:
            print(f"Unexpected error communicating with Rasa: {e}")
            return []

    async def get_rasa_confidence(self, sender_id: str, message_text: str):
        """Get confidence score from Rasa with better error handling"""
        payload = {
            "text": message_text
        }
        try:
            response = requests.post(self.model_url, json=payload, timeout=5)
            response.raise_for_status()
            return response.json()
        except requests.exceptions.RequestException as e:
            print(f"Error getting confidence from Rasa: {e}")
            return {"intent": {"confidence": 0.1, "name": "fallback"}}
        except Exception as e:
            print(f"Unexpected error getting Rasa confidence: {e}")
            return {"intent": {"confidence": 0.1, "name": "fallback"}}

    def has_low_confidence(self, rasa_response: dict) -> bool:
        """Check if Rasa response has low confidence"""
        if 'intent' in rasa_response and 'confidence' in rasa_response['intent']:
            confidence = rasa_response['intent']['confidence']
            print(f"Rasa confidence: {confidence}")
            return confidence < self.confidence_threshold
        return True

# Global Rasa service instance
rasa_service = RasaService()