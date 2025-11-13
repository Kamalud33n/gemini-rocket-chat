import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from datetime import datetime
from html import escape
import json
import asyncio

from config.settings import settings

class EmailService:
    def __init__(self):
        self.smtp_server = settings.SMTP_SERVER
        self.smtp_port = settings.SMTP_PORT
        self.smtp_username = settings.SMTP_USERNAME
        self.smtp_password = settings.SMTP_PASSWORD
        self.email_from = settings.EMAIL_FROM
        self.email_to = settings.EMAIL_TO

    async def generate_conversation_summary(self, messages: list) -> str:
        """Generate a 2-3 line summary of the conversation using Gemini"""
        try:
            if not messages or len(messages) == 0:
                return "No conversation content to summarize."
            
            conversation_text = ""
            for msg in messages:
                sender_type = msg.get('sender_type', '')
                sender_name = msg.get('sender_name', 'Unknown')
                message = msg.get('message_text', '')
                
                if sender_type == 'customer':
                    conversation_text += f"Customer: {message}\n"
                elif sender_type == 'bot':
                    conversation_text += f"Bot: {message}\n"
                elif sender_type == 'agent':
                    conversation_text += f"Agent: {message}\n"
                else:
                    conversation_text += f"{sender_name}: {message}\n"
            
            if len(conversation_text) > 1000:
                conversation_text = conversation_text[:1000] + "..."
            
            # Use Gemini for summarization
            try:
                import google.generativeai as genai
                genai.configure(api_key=settings.GEMINI_API_KEY)
                
                model = genai.GenerativeModel('models/gemini-2.5-flash')
                
                prompt = f"""Please provide a concise 2-3 line summary of this customer support conversation. Focus on: 
1. What the customer needed or was asking about 
2. Key points discussed 
3. The outcome or next steps. 
Provide only the summary, no additional text.

Conversation:
{conversation_text}"""
                
                response = model.generate_content(prompt)
                summary = response.text.strip()
                return summary
                
            except Exception as gemini_error:
                print(f" Error generating summary with Gemini: {gemini_error}")
                return self.create_simple_summary(messages)
                
        except Exception as e:
            print(f" Error generating summary: {e}")
            return self.create_simple_summary(messages)

    def create_simple_summary(self, messages: list) -> str:
        """Create a simple summary without AI"""
        try:
            if not messages:
                return "No conversation to summarize."
            
            customer_messages = []
            for msg in messages:
                if msg.get('sender_type') == 'customer':
                    customer_messages.append(msg.get('message_text', ''))
            
            if not customer_messages:
                return "Customer did not send any messages."
            
            first_message = customer_messages[0]
            if len(first_message) > 100:
                first_message = first_message[:97] + "..."
            
            return f"Customer inquiry: {first_message}"
            
        except Exception as e:
            print(f" Error creating simple summary: {e}")
            return "Summary unavailable"

    def create_conversation_transcript(self, conversation_data: dict, is_missed_chat: bool = False) -> str:
        """Create a formatted transcript of the conversation with summary"""
        if not conversation_data or not conversation_data.get('messages'):
            return "No conversation data found."
        
        messages = conversation_data['messages']
        if isinstance(messages, str):
            messages = json.loads(messages)
        
        # Generate conversation summary
        conversation_summary = asyncio.run(self.generate_conversation_summary(messages))
        
        # Get the first customer message
        first_customer_message = ""
        if messages:
            for msg in messages:
                if msg.get('sender_type') == 'customer':
                    first_customer_message = msg.get('message_text', '')
                    break
        
        # Check if there are any agent messages
        has_agent_messages = any(msg.get('sender_type') == 'agent' for msg in messages)
        
        # Truncate long messages for subject
        if len(first_customer_message) > 50:
            first_customer_message = first_customer_message[:47] + "..."
        
        # Create HTML transcript
        html_content = f"""
        <!DOCTYPE html>
        <html>
        <head>
            <meta charset="UTF-8">
            <title>Chat Transcript - Room {conversation_data.get('room_id', 'Unknown')}</title>
            <style>
                body {{ font-family: Arial, sans-serif; line-height: 1.6; margin: 20px; }}
                .header {{ background-color: #f4f4f4; padding: 15px; border-radius: 5px; margin-bottom: 20px; }}
                .summary {{ background-color: #e8f5e8; padding: 15px; border-radius: 5px; margin-bottom: 20px; border-left: 4px solid #4CAF50; }}
                .missed-chat-warning {{ 
                    background-color: #fff3cd; 
                    border: 1px solid #ffeaa7; 
                    color: #856404; 
                    padding: 15px; 
                    border-radius: 5px; 
                    margin-bottom: 20px;
                }}
                .agent-chat-header {{ 
                    background-color: #e3f2fd; 
                    padding: 15px; 
                    border-radius: 5px; 
                    margin-bottom: 20px;
                    border-left: 4px solid #2196F3;
                }}
                .message {{ margin-bottom: 15px; padding: 10px; border-left: 4px solid #ddd; }}
                .customer {{ border-color: #4CAF50; background-color: #f9f9f9; }}
                .bot {{ border-color: #2196F3; }}
                .agent {{ border-color: #FF9800; background-color: #fff3e0; }}
                .system {{ border-color: #9e9e9e; background-color: #f5f5f5; }}
                .timestamp {{ color: #666; font-size: 0.9em; }}
                .sender {{ font-weight: bold; margin-bottom: 5px; }}
            </style>
        </head>
        <body>
            <div class="header">
                <h1>Chat Transcript - {'Missed Chat' if is_missed_chat else 'Agent Assisted Chat'}</h1>
                <p><strong>Room ID:</strong> {conversation_data.get('room_id', 'Unknown')}</p>
                <p><strong>Start Time:</strong> {conversation_data.get('started_at', 'Unknown')}</p>
                <p><strong>End Time:</strong> {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}</p>
                <p><strong>Visitor:</strong> {conversation_data.get('visitor_name', 'Unknown')} ({conversation_data.get('visitor_username', 'Unknown')})</p>
                <p><strong>Status:</strong> {'Missed Chat - No Agent Assigned' if is_missed_chat else 'Agent Assisted Chat'}</p>
            </div>
        """
        
        # Add conversation summary
        html_content += f"""
            <div class="summary">
                <h3>Conversation Summary</h3>
                <p>{escape(conversation_summary)}</p>
            </div>
        """
        
        # Add appropriate header based on chat type
        if is_missed_chat:
            html_content += f"""
            <div class="missed-chat-warning">
                <h3> Missed Chat Alert</h3>
                <p>This chat was handled entirely by the bot. No human agent was assigned.</p>
                <p><strong>Customer's First Message:</strong> "{escape(first_customer_message)}"</p>
            </div>
            """
        elif has_agent_messages:
            html_content += f"""
            <div class="agent-chat-header">
                <h3>Agent Assisted Chat</h3>
                <p>This chat was handled by both the bot and a human agent.</p>
            </div>
            """
        
        html_content += """
            <div class="messages">
        """
        
        for msg in messages:
            sender_class = msg.get('sender_type', 'customer')
            if sender_class == 'bot' and msg.get('sender_username') == 'smackbot':
                sender_class = 'bot'
            elif sender_class == 'system':
                sender_class = 'system'
                
            html_content += f"""
                <div class="message {sender_class}">
                    <div class="sender">{msg.get('sender_name', 'Unknown')} ({msg.get('sender_type', 'customer')})</div>
                    <div class="text">{escape(msg.get('message_text', ''))}</div>
                    <div class="timestamp">{msg.get('timestamp', 'Unknown')}</div>
                </div>
            """
        
        html_content += """
            </div>
        </body>
        </html>
        """
        
        return html_content

    async def send_email_with_transcript(self, conversation_data: dict, is_missed_chat: bool = False):
        """Send an email with the chat transcript and summary"""
        try:
            if not conversation_data or not conversation_data.get('messages'):
                print(" No conversation data or messages to send")
                return False
            
            # Get the first customer message for subject line
            first_customer_message = ""
            messages = conversation_data['messages']
            if isinstance(messages, str):
                messages = json.loads(messages)
            
            if messages:
                for msg in messages:
                    if msg.get('sender_type') == 'customer':
                        first_customer_message = msg.get('message_text', '')
                        break
            
            # Generate summary for email subject
            conversation_summary = await self.generate_conversation_summary(messages)
            summary_for_subject = conversation_summary
            if len(summary_for_subject) > 40:
                summary_for_subject = summary_for_subject[:37] + "..."
            
            # Truncate long messages for subject
            if len(first_customer_message) > 30:
                first_customer_message = first_customer_message[:27] + "..."
            
            # Create subject based on chat type
            if is_missed_chat:
                subject = f"Missed Chat: '{first_customer_message}' - {summary_for_subject}"
            else:
                subject = f"Chat Complete: '{first_customer_message}' - {summary_for_subject}"
            
            # Create transcript
            transcript_html = self.create_conversation_transcript(conversation_data, is_missed_chat)
            
            # Create email message
            msg = MIMEMultipart()
            msg['From'] = self.email_from
            msg['To'] = self.email_to
            msg['Subject'] = subject
            
            # Add HTML body
            msg.attach(MIMEText(transcript_html, 'html'))
            
            # Connect to SMTP server and send email
            server = smtplib.SMTP(self.smtp_server, self.smtp_port)
            server.starttls()
            server.login(self.smtp_username, self.smtp_password)
            server.sendmail(self.email_from, self.email_to, msg.as_string())
            server.quit()
            
            chat_type = "Missed Chat" if is_missed_chat else "Normal Chat"
            print(f" {chat_type} transcript email sent for room {conversation_data.get('room_id', 'Unknown')}")
            print(f" Summary: {conversation_summary}")
            return True
            
        except Exception as e:
            print(f" Error sending email: {e}")
            import traceback
            traceback.print_exc()
            return False

# Global email service instance
email_service = EmailService()