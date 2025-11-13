import uuid
import json
import hmac
import hashlib
from datetime import datetime
from typing import Dict, Any, Optional

from fastapi import BackgroundTasks

from config.settings import settings
from core.database import db_manager
from core.rag_system import rag_system
from core.email_service import email_service
from services.rasa_service import rasa_service
from services.rocketchat_service import rocketchat_service

class MessageProcessor:
    def __init__(self):
        self.processed_message_ids = set()
        self.processed_bot_message_ids = set()
        self.rooms_with_agents = set()

    def verify_webhook_signature(self, secret: str, received_token: str, payload_bytes: bytes) -> bool:
        """Verify the webhook signature from Rocket.Chat."""
        return received_token == secret

    def is_agent_assigned(self, event_data: dict) -> bool:
        """Check if a human agent (not bot) is assigned to this conversation"""
        if self.is_chat_closed(event_data):
            return False
        
        room_id = None
        
        if event_data.get('room') and isinstance(event_data['room'], dict):
            room_id = event_data['room'].get('_id')
        elif event_data.get('rid'):
            room_id = event_data.get('rid')
        elif event_data.get('_id'):
            room_id = event_data.get('_id')
        
        if room_id and room_id in self.rooms_with_agents:
            return True
        
        served_by = event_data.get('room', {}).get('servedBy')
        if served_by and isinstance(served_by, dict):
            agent_username = served_by.get('username', '')
            agent_name = served_by.get('name', '')
            agent_id = served_by.get('_id', '')
            
            if (agent_username and 
                agent_username != 'glaston' and 
                agent_username != 'smackbot' and
                not agent_username.startswith('guest-') and
                agent_id != 'glaston'):
                print(f" Human agent assigned: {agent_name} ({agent_username})")
                if room_id:
                    self.rooms_with_agents.add(room_id)
                return True
        
        if event_data.get('messages') and isinstance(event_data['messages'], list):
            for message in event_data['messages']:
                user_info = message.get('u', {})
                user_username = user_info.get('username', '')
                user_name = user_info.get('name', '')
                user_id = user_info.get('_id', '')
                msg_text = message.get('msg', '')
                
                if (not user_username or 
                    user_username == 'glaston' or 
                    user_username == 'smackbot' or
                    user_username.startswith('guest-')):
                    continue
                
                if (user_username and 
                    not user_username.startswith('guest-') and 
                    user_username != 'glaston' and
                    user_username != 'smackbot' and
                    user_id != 'glaston' and
                    msg_text not in ['Joined the channel', 'Left the channel']):
                    print(f" Message from human agent: {user_name} ({user_username}) - '{msg_text}'")
                    if room_id:
                        self.rooms_with_agents.add(room_id)
                    return True
        
        return False

    def is_chat_closed(self, event_data: dict) -> bool:
        """Check if a chat is closed using multiple detection methods"""
        if event_data.get('closedAt') or event_data.get('closer'):
            return True
        
        if event_data.get('messages') and isinstance(event_data['messages'], list):
            for message in event_data['messages']:
                if message.get('closingMessage'):
                    return True
                msg_text = message.get('msg', '')
                if ('closed by' in msg_text.lower() or 
                    'conversation ended' in msg_text.lower() or
                    'chat closed' in msg_text.lower()):
                    return True
        
        event_type = event_data.get('type', '')
        if event_type in ['LivechatSession', 'LivechatClosed', 'LivechatSession']:
            if event_data.get('closedAt') or event_data.get('closer'):
                return True
        
        if event_data.get('room', {}).get('closer'):
            return True
        
        return False

    def get_closure_reason(self, event_data: dict) -> str:
        """Get the reason why the chat was closed"""
        if event_data.get('closer'):
            return f"Closed by {event_data.get('closer')}"
        
        if event_data.get('room', {}).get('closer'):
            return f"Closed by {event_data.get('room', {}).get('closer')}"
        
        if event_data.get('closedAt'):
            return "Chat was closed"
        
        return "Chat ended"

    async def store_agent_assignment(self, room_id: str, event_data: dict):
        """Store agent assignment information in the conversation (avoid duplicates)"""
        try:
            agent_name = "Unknown Agent"
            agent_username = "unknown"
            
            if event_data.get('room', {}).get('servedBy'):
                agent_info = event_data['room']['servedBy']
                agent_name = agent_info.get('name', 'Unknown Agent')
                agent_username = agent_info.get('username', 'unknown')
            elif event_data.get('messages'):
                for message in event_data.get('messages', []):
                    user_info = message.get('u', {})
                    if (user_info and 
                        user_info.get('username') and 
                        not user_info.get('username').startswith('guest-') and
                        user_info.get('username') != 'glaston' and
                        user_info.get('username') != 'smackbot'):
                        agent_name = user_info.get('name', 'Unknown Agent')
                        agent_username = user_info.get('username', 'unknown')
                        break
            
            result = await db_manager.db_pool.acquire().fetchrow(
                "SELECT messages FROM conversations WHERE room_id = $1",
                room_id
            )
            
            if result:
                messages = result['messages']
                if isinstance(messages, str):
                    messages = json.loads(messages)
                
                assignment_exists = False
                for msg in messages:
                    if (msg.get('sender_type') == 'system' and 
                        f'Agent {agent_name}' in msg.get('message_text', '') and
                        'assigned to conversation' in msg.get('message_text', '')):
                        assignment_exists = True
                        break
                
                if not assignment_exists:
                    assignment_message = {
                        'message_id': str(uuid.uuid4()),
                        'sender_type': 'system',
                        'sender_name': 'System',
                        'sender_username': 'system',
                        'message_text': f'Agent {agent_name} ({agent_username}) assigned to conversation',
                        'timestamp': datetime.now().strftime('%Y-%m-%d %H:%M:%S')
                    }
                    
                    messages.append(assignment_message)
                    
                    await db_manager.db_pool.acquire().execute(
                        "UPDATE conversations SET messages = $1::jsonb WHERE room_id = $2",
                        json.dumps(messages), room_id
                    )
                    
                    print(f" Agent assignment stored: {agent_name} ({agent_username})")
                else:
                    print(f"ℹAgent assignment already exists: {agent_name} ({agent_username})")
                
        except Exception as e:
            print(f"❌ Error storing agent assignment: {e}")

    async def process_all_events(self, background_tasks: BackgroundTasks, event_data: dict):
        """Process all events to detect where customer messages are located"""
        try:
            event_type = event_data.get('type', 'Unknown')
            print(f"Processing event type: {event_type}")
            
            room_id = None
            if event_data.get('room') and isinstance(event_data['room'], dict):
                room_id = event_data['room'].get('_id')
            elif event_data.get('rid'):
                room_id = event_data.get('rid')
            elif event_data.get('_id'):
                room_id = event_data.get('_id')
            
            visitor_info = event_data.get('visitor', {})
            if room_id and db_manager.db_pool:
                await db_manager.store_conversation_start(room_id, visitor_info)
            
            agent_assigned = self.is_agent_assigned(event_data)
            if agent_assigned:
                print("🤵 Human agent is assigned to this conversation")
                if db_manager.db_pool and room_id:
                    await self.store_agent_assignment(room_id, event_data)
                print("👀 Agent assigned, processing messages to capture conversation...")
            
            if self.is_chat_closed(event_data):
                print(f"Conversation is closed: {self.get_closure_reason(event_data)}")
                if room_id:
                    self.rooms_with_agents.add(room_id)
                    if db_manager.db_pool:
                        conversation_data = await db_manager.end_conversation(room_id)
                        if conversation_data:
                            agent_assigned_db = await db_manager.was_agent_assigned_to_conversation(room_id)
                            is_missed_chat = not agent_assigned_db
                            
                            chat_type = "Missed Chat" if is_missed_chat else "Agent Assisted Chat"
                            print(f"📧 Preparing to send {chat_type} transcript for room {room_id}")
                            
                            background_tasks.add_task(email_service.send_email_with_transcript, conversation_data, is_missed_chat)
                        else:
                            print(f" No conversation data found for room {room_id}")
                return {"status": "ok"}
            
            message_found = False
            message_text = None
            message_id = None
            sender_info = None
            
            if event_data.get('message') and isinstance(event_data['message'], dict):
                message_text = event_data['message'].get('msg')
                message_id = event_data['message'].get('_id')
                if message_text:
                    message_found = True
                    print(f"Found message in 'message' field: {message_text}")
            
            if not message_found and event_data.get('msg'):
                message_text = event_data.get('msg')
                message_id = event_data.get('_id')
                message_found = True
                print(f"Found message in 'msg' field: {message_text}")
            
            if not message_found and event_data.get('payload') and isinstance(event_data['payload'], dict):
                payload = event_data['payload']
                if payload.get('message') and isinstance(payload['message'], dict):
                    message_text = payload['message'].get('msg')
                    message_id = payload['message'].get('_id')
                    if message_text:
                        message_found = True
                        print(f"Found message in 'payload.message' field: {message_text}")
                elif payload.get('msg'):
                    message_text = payload.get('msg')
                    message_id = payload.get('_id')
                    message_found = True
                    print(f"Found message in 'payload.msg' field: {message_text}")
            
            if not message_found and event_data.get('messages') and isinstance(event_data['messages'], list):
                for message in event_data['messages']:
                    if (isinstance(message, dict) and 
                        message.get('msg') and 
                        message.get('msg') != 'Closed by visitor' and
                        not message.get('closingMessage')):
                        
                        message_text = message.get('msg')
                        message_id = message.get('_id')
                        message_found = True
                        print(f"Found message in 'messages' array: {message_text}")
                        break
            
            if message_found and room_id and message_text and message_id:
                if message_id in self.processed_message_ids:
                    print(f"Already processed message {message_id}, skipping...")
                    return {"status": "ok"}
                
                self.processed_message_ids.add(message_id)
                print(f"Processing message in room {room_id}: '{message_text}'")
                
                if event_data.get('u') and isinstance(event_data['u'], dict):
                    sender_info = event_data['u']
                elif event_data.get('messages') and isinstance(event_data['messages'], list):
                    for msg in event_data['messages']:
                        if isinstance(msg, dict) and msg.get('_id') == message_id and msg.get('u'):
                            sender_info = msg['u']
                            break
                
                if db_manager.db_pool and sender_info:
                    sender_name = sender_info.get('name', 'Unknown')
                    sender_username = sender_info.get('username', 'Unknown')
                    
                    if sender_username == 'glaston' or sender_username == 'smackbot':
                        sender_type = 'bot'
                        print(f"Storing bot message: {message_text}")
                    elif not sender_username.startswith('guest-'):
                        sender_type = 'agent'
                        print(f"Storing agent message: {message_text}")
                    else:
                        sender_type = 'customer'
                        print(f"Storing customer message: {message_text}")
                    
                    message_data = {
                        'message_id': message_id,
                        'sender_type': sender_type,
                        'sender_name': sender_name,
                        'sender_username': sender_username,
                        'message_text': message_text,
                        'timestamp': datetime.now().strftime('%Y-%m-%d %H:%M:%S')
                    }
                    
                    message_exists = await db_manager.check_message_exists(room_id, message_id)
                    if not message_exists:
                        success = await db_manager.add_message_to_conversation(room_id, message_data)
                        if success:
                            print(f" Message stored: {sender_type} - {message_text}")
                        else:
                            print(f" Failed to add message to conversation for room {room_id}")
                    else:
                        print(f"ℹ Message {message_id} already exists in database, skipping")
                
                if agent_assigned:
                    print(" Agent is assigned - skipping Rasa/RAG processing")
                    return {"status": "ok"}
                
                if self.is_agent_assigned(event_data):
                    print("Bot silent - human agent was assigned during processing")
                    return {"status": "ok"}
                
                if event_data.get('u') and isinstance(event_data['u'], dict):
                    user_id = event_data['u'].get('_id')
                    if user_id == settings.ROCKETCHAT_ADMIN_USER_ID:
                        print(f"Ignoring bot's own message")
                        return {"status": "ok"}
                
                if event_data.get('messages') and isinstance(event_data['messages'], list):
                    for msg in event_data['messages']:
                        if (isinstance(msg, dict) and msg.get('_id') == message_id and 
                            msg.get('u') and isinstance(msg['u'], dict)):
                            user_id = msg['u'].get('_id')
                            if user_id == settings.ROCKETCHAT_ADMIN_USER_ID:
                                print(f"Ignoring bot's own message from messages array")
                                return {"status": "ok"}
                
                if sender_info:
                    user_username = sender_info.get('username', '')
                    user_id = sender_info.get('_id', '')
                    if user_username and not user_username.startswith('guest-'):
                        print(f"Ignoring message from agent/user: {user_username}")
                        if room_id:
                            self.rooms_with_agents.add(room_id)
                        return {"status": "ok"}
                
                sender_id = f"rocketchat_{room_id}"
                print(f"Forwarding to Rasa/RAG...")
                background_tasks.add_task(
                    self.process_rasa_response, room_id, sender_id, message_text, message_id, sender_info
                )
            else:
                print(f"No customer message found in this event")
                
        except Exception as e:
            print(f"Error processing event: {e}")
            import traceback
            traceback.print_exc()

        return {"status": "ok"}

    async def process_rasa_response(self, room_id: str, sender_id: str, message_text: str, message_id: str, sender_info: dict = None):
        """Get Rasa's response and use RAG only if confidence is low"""
        print(f"Processing message: '{message_text}'")
        
        rasa_confidence = await rasa_service.get_rasa_confidence(sender_id, message_text)
        confidence_score = rasa_confidence['intent']['confidence'] if 'intent' in rasa_confidence else 0.0
        
        print(f"Rasa confidence: {confidence_score:.3f} (Threshold: {settings.RASA_CONFIDENCE_THRESHOLD})")
        
        if rasa_service.has_low_confidence(rasa_confidence):
            print(f"Low confidence from Rasa ({confidence_score}), using RAG...")
            rag_response = await rag_system.get_rag_response(message_text)
            print(f"Using RAG response: '{rag_response}'")
            
            if db_manager.db_pool:
                bot_message_id = str(uuid.uuid4())
                if bot_message_id not in self.processed_bot_message_ids:
                    message_data = {
                        'message_id': bot_message_id,
                        'sender_type': 'bot',
                        'sender_name': 'Smackbot',
                        'sender_username': 'smackbot',
                        'message_text': rag_response,
                        'timestamp': datetime.now().strftime('%Y-%m-%d %H:%M:%S')
                    }
                    
                    success = await db_manager.add_message_to_conversation(room_id, message_data)
                    if success:
                        self.processed_bot_message_ids.add(bot_message_id)
                    else:
                        print(f" Failed to add bot response to conversation for room {room_id}")
            
            await rocketchat_service.send_message_to_rocketchat(room_id, rag_response)
        else:
            rasa_responses = await rasa_service.send_message_to_rasa(sender_id, message_text)
            
            if not rasa_responses:
                print("No response from Rasa, using RAG as fallback...")
                rag_response = await rag_system.get_rag_response(message_text)
                print(f"Using RAG fallback response: '{rag_response}'")
                
                if db_manager.db_pool:
                    bot_message_id = str(uuid.uuid4())
                    if bot_message_id not in self.processed_bot_message_ids:
                        message_data = {
                            'message_id': bot_message_id,
                            'sender_type': 'bot',
                            'sender_name': 'Smackbot',
                            'sender_username': 'smackbot',
                            'message_text': rag_response,
                            'timestamp': datetime.now().strftime('%Y-%m-%d %H:%M:%S')
                        }
                        
                        success = await db_manager.add_message_to_conversation(room_id, message_data)
                        if success:
                            self.processed_bot_message_ids.add(bot_message_id)
                        else:
                            print(f" Failed to add bot response to conversation for room {room_id}")
                
                await rocketchat_service.send_message_to_rocketchat(room_id, rag_response)
                return
            
            print(f"Got {len(rasa_responses)} response(s) from Rasa")
            for response in rasa_responses:
                if 'text' in response:
                    print(f"Sending Rasa response: '{response['text']}'")
                    
                    if db_manager.db_pool:
                        bot_message_id = str(uuid.uuid4())
                        if bot_message_id not in self.processed_bot_message_ids:
                            message_data = {
                                'message_id': bot_message_id,
                                'sender_type': 'bot',
                                'sender_name': 'Smackbot',
                                'sender_username': 'smackbot',
                                'message_text': response['text'],
                                'timestamp': datetime.now().strftime('%Y-%m-%d %H:%M:%S')
                            }
                            
                            success = await db_manager.add_message_to_conversation(room_id, message_data)
                            if success:
                                self.processed_bot_message_ids.add(bot_message_id)
                            else:
                                print(f" Failed to add bot response to conversation for room {room_id}")
                    
                    await rocketchat_service.send_message_to_rocketchat(room_id, response['text'])

# Global message processor instance
message_processor = MessageProcessor()