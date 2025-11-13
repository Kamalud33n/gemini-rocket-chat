import uuid
import json
import asyncpg
from typing import Optional, Dict, Any, List
from datetime import datetime
from config.settings import settings

class DatabaseManager:
    def __init__(self):
        self.db_pool = None

    async def init_db(self):
        """Initialize database connection pool"""
        try:
            self.db_pool = await asyncpg.create_pool(
                host=settings.POSTGRES_CONFIG["host"],
                port=settings.POSTGRES_CONFIG["port"],
                database=settings.POSTGRES_CONFIG["database"],
                user=settings.POSTGRES_CONFIG["user"],
                password=settings.POSTGRES_CONFIG["password"],
                min_size=1,
                max_size=10
            )
            print("Database connection pool created successfully")
            await self.create_tables()
            
        except Exception as e:
            print(f" Error connecting to database: {e}")
            self.db_pool = None

    async def create_tables(self):
        """Create necessary tables if they don't exist"""
        try:
            async with self.db_pool.acquire() as connection:
                await connection.execute('''
                    CREATE TABLE IF NOT EXISTS conversations (
                        id UUID PRIMARY KEY,
                        room_id TEXT NOT NULL,
                        visitor_name TEXT,
                        visitor_username TEXT,
                        started_at TIMESTAMP DEFAULT NOW(),
                        ended_at TIMESTAMP,
                        status TEXT DEFAULT 'active',
                        messages JSONB DEFAULT '[]'::jsonb,
                        created_at TIMESTAMP DEFAULT NOW()
                    )
                ''')
                
                await connection.execute('''
                    CREATE INDEX IF NOT EXISTS idx_conversations_room_id ON conversations(room_id)
                ''')
                await connection.execute('''
                    CREATE INDEX IF NOT EXISTS idx_conversations_status ON conversations(status)
                ''')
                await connection.execute('''
                    CREATE INDEX IF NOT EXISTS idx_conversations_ended_at ON conversations(ended_at)
                ''')
                
                print(" Database tables created/verified successfully")
                
        except Exception as e:
            print(f" Error creating tables: {e}")

    async def store_conversation_start(self, room_id: str, visitor_info: dict = None):
        """Store a new conversation start"""
        try:
            async with self.db_pool.acquire() as connection:
                existing = await connection.fetchrow(
                    "SELECT id FROM conversations WHERE room_id = $1 AND status = 'active'",
                    room_id
                )
                
                if not existing:
                    conversation_id = uuid.uuid4()
                    visitor_name = visitor_info.get('name', 'Unknown') if visitor_info else 'Unknown'
                    visitor_username = visitor_info.get('username', 'Unknown') if visitor_info else 'Unknown'
                    
                    await connection.execute(
                        """
                        INSERT INTO conversations (id, room_id, visitor_name, visitor_username, status, messages) 
                        VALUES ($1, $2, $3, $4, $5, $6::jsonb)
                        """,
                        conversation_id, room_id, visitor_name, visitor_username, 'active', json.dumps([])
                    )
                    print(f" New conversation started: {conversation_id}")
                    return conversation_id
                else:
                    print(f"ℹ Active conversation already exists: {existing['id']}")
                    return existing['id']
                    
        except Exception as e:
            print(f" Error storing conversation start: {e}")
            return None

    async def add_message_to_conversation(self, room_id: str, message_data: dict):
        """Add a message to the conversation JSON array"""
        try:
            async with self.db_pool.acquire() as connection:
                conversation_id = await self.store_conversation_start(room_id, {})
                if not conversation_id:
                    return False
                
                result = await connection.fetchrow(
                    "SELECT messages FROM conversations WHERE room_id = $1 AND status = 'active'",
                    room_id
                )
                
                if result:
                    messages = result['messages']
                    if messages is None:
                        messages = []
                    elif isinstance(messages, str):
                        messages = json.loads(messages)
                    
                    messages.append(message_data)
                    
                    await connection.execute(
                        "UPDATE conversations SET messages = $1::jsonb WHERE room_id = $2 AND status = 'active'",
                        json.dumps(messages), room_id
                    )
                    print(f" Message added to conversation in room {room_id}")
                    return True
                else:
                    print(f" No active conversation found for room {room_id}")
                    return False
                    
        except Exception as e:
            print(f" Error adding message to conversation: {e}")
            import traceback
            traceback.print_exc()
            return False

    async def end_conversation(self, room_id: str):
        """Mark conversation as ended and return the conversation data"""
        try:
            async with self.db_pool.acquire() as connection:
                conversation = await connection.fetchrow(
                    "SELECT id, room_id, visitor_name, visitor_username, started_at, messages FROM conversations WHERE room_id = $1 AND status = 'active'",
                    room_id
                )
                
                if conversation:
                    await connection.execute(
                        "UPDATE conversations SET status = 'ended', ended_at = NOW() WHERE room_id = $1 AND status = 'active'",
                        room_id
                    )
                    print(f"✅ Conversation ended for room {room_id}")
                    
                    conv_dict = dict(conversation)
                    if isinstance(conv_dict['messages'], str):
                        conv_dict['messages'] = json.loads(conv_dict['messages'])
                    return conv_dict
                else:
                    print(f" No active conversation found for room {room_id}")
                    return None
                    
        except Exception as e:
            print(f" Error ending conversation: {e}")
            return None

    async def was_agent_assigned_to_conversation(self, room_id: str) -> bool:
        """Check if any human agent was assigned to this conversation"""
        try:
            async with self.db_pool.acquire() as connection:
                result = await connection.fetchrow(
                    "SELECT messages FROM conversations WHERE room_id = $1",
                    room_id
                )
                
                if result:
                    messages = result['messages']
                    if isinstance(messages, str):
                        messages = json.loads(messages)
                    
                    for msg in messages:
                        if (msg.get('sender_type') == 'agent' and 
                            msg.get('sender_username') != 'glaston' and 
                            msg.get('sender_username') != 'smackbot'):
                            return True
                    
                    for msg in messages:
                        if (msg.get('sender_type') == 'agent' or 
                            (msg.get('sender_username') and 
                             not msg.get('sender_username').startswith('guest-') and
                             msg.get('sender_username') != 'glaston' and
                             msg.get('sender_username') != 'smackbot')):
                            return True
                
                return False
                
        except Exception as e:
            print(f" Error checking agent assignment: {e}")
            return False

    async def check_message_exists(self, room_id: str, message_id: str) -> bool:
        """Check if a message already exists in the conversation"""
        try:
            async with self.db_pool.acquire() as connection:
                result = await connection.fetchrow(
                    "SELECT messages FROM conversations WHERE room_id = $1",
                    room_id
                )
                
                if result:
                    messages = result['messages']
                    if isinstance(messages, str):
                        messages = json.loads(messages)
                    
                    for msg in messages:
                        if msg.get('message_id') == message_id:
                            return True
                
                return False
                
        except Exception as e:
            print(f" Error checking message existence: {e}")
            return False

    async def close(self):
        """Close database connection"""
        if self.db_pool:
            await self.db_pool.close()

# Global database instance
db_manager = DatabaseManager()