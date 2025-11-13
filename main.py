from fastapi import FastAPI, Request, HTTPException, Header, BackgroundTasks
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
import asyncio
import uvicorn
import logging
import warnings
from typing import Optional
from config.settings import settings
from core.database import db_manager
from core.rag_system import rag_system
from services.message_processor import message_processor

warnings.filterwarnings("ignore", category=FutureWarning)
logging.getLogger("langchain").setLevel(logging.ERROR)

app = FastAPI()

# Mount static files (CSS/JS)
app.mount("/static", StaticFiles(directory="static"), name="static")

# Setup templates
templates = Jinja2Templates(directory="templates")

@app.get("/", response_class=HTMLResponse)
async def home(request: Request):
    return templates.TemplateResponse("index.html", {"request": request})

@app.post("/rocketchat/webhook")
async def handle_rocketchat_webhook(
    background_tasks: BackgroundTasks,
    request: Request,
    x_rocketchat_livechat_token: Optional[str] = Header(None),
):
    body_bytes = await request.body()
    
    try:
        import json
        body_str = body_bytes.decode()
        event_data = json.loads(body_str)
        
        print("=" * 50)
        print("NEW WEBHOOK EVENT RECEIVED")
        print("=" * 50)
        print(f"Event Type: {event_data.get('type', 'Unknown')}")
        print("Full Event Data:")
        print(json.dumps(event_data, indent=2))
        print("=" * 50)
        
    except Exception as e:
        print(f"Error parsing body: {e}")
        return {"status": "ok"}

    if event_data.get('test') or 'test' in str(event_data).lower():
        print("Test request - ignoring")
        return {"status": "ok"}

    return await message_processor.process_all_events(background_tasks, event_data)

@app.on_event("startup")
async def startup_event():
    """Initialize database and RAG system on startup"""
    await db_manager.init_db()
    asyncio.create_task(initialize_rag_async())
    
async def initialize_rag_async():
    """Initialize RAG system asynchronously"""
    print("Initializing RAG system...")
    rag_success = rag_system.initialize_rag_system()
    if rag_success:
        print("✅ RAG system initialized successfully")
    else:
        print("❌ RAG system initialization failed")

@app.on_event("shutdown")
async def shutdown_event():
    """Close database connection on shutdown"""
    await db_manager.close()

if __name__ == "__main__":
    print("starting server initialization...")
    print("Starting FastAPI server...")
    uvicorn.run(app, host="127.0.0.1", port=8000, log_level="info")