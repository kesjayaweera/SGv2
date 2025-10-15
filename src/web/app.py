"""
FastAPI web application for SmartGate v2.
Provides web interface for monitoring and controlling gates.
"""

import asyncio
import json
import time
from typing import Dict, List, Optional
from pathlib import Path

from fastapi import FastAPI, WebSocket, WebSocketDisconnect, HTTPException, Request
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.middleware.cors import CORSMiddleware
import uvicorn

from src.core.logger import get_logger
from src.main.smartgate_controller import SmartGateController

logger = get_logger(__name__)


class WebSocketManager:
    """Manages WebSocket connections for real-time updates."""
    
    def __init__(self):
        self.active_connections: List[WebSocket] = []
        self.logger = get_logger(f"{__name__}.WebSocketManager")
    
    async def connect(self, websocket: WebSocket):
        """Accept a WebSocket connection."""
        await websocket.accept()
        self.active_connections.append(websocket)
        self.logger.info(f"WebSocket connected. Total connections: {len(self.active_connections)}")
    
    def disconnect(self, websocket: WebSocket):
        """Remove a WebSocket connection."""
        if websocket in self.active_connections:
            self.active_connections.remove(websocket)
        self.logger.info(f"WebSocket disconnected. Total connections: {len(self.active_connections)}")
    
    async def send_personal_message(self, message: str, websocket: WebSocket):
        """Send a message to a specific WebSocket."""
        try:
            await websocket.send_text(message)
        except Exception as e:
            self.logger.error(f"Error sending personal message: {e}")
            self.disconnect(websocket)
    
    async def broadcast(self, message: str):
        """Broadcast a message to all connected WebSockets."""
        if not self.active_connections:
            return
        
        disconnected = []
        for connection in self.active_connections:
            try:
                await connection.send_text(message)
            except Exception as e:
                self.logger.error(f"Error broadcasting message: {e}")
                disconnected.append(connection)
        
        # Remove disconnected connections
        for connection in disconnected:
            self.disconnect(connection)


class SmartGateWebApp:
    """SmartGate web application."""
    
    def __init__(self, controller: SmartGateController):
        self.controller = controller
        self.app = FastAPI(
            title="SmartGate v2",
            description="Intelligent Gate Control System for Jetson Orin Nano",
            version="2.0.0"
        )
        self.websocket_manager = WebSocketManager()
        self.logger = get_logger(__name__)
        
        # Setup static files and templates
        self._setup_static_files()
        self._setup_middleware()
        self._setup_routes()
        self._setup_websocket_routes()
        
        # Start background tasks
        self._start_background_tasks()
    
    def _setup_static_files(self):
        """Setup static file serving."""
        static_dir = Path("web/static")
        templates_dir = Path("web/templates")
        
        # Create directories if they don't exist
        static_dir.mkdir(parents=True, exist_ok=True)
        templates_dir.mkdir(parents=True, exist_ok=True)
        
        # Mount static files
        self.app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")
        
        # Setup templates
        self.templates = Jinja2Templates(directory=str(templates_dir))
    
    def _setup_middleware(self):
        """Setup middleware."""
        # CORS middleware
        self.app.add_middleware(
            CORSMiddleware,
            allow_origins=["*"],
            allow_credentials=True,
            allow_methods=["*"],
            allow_headers=["*"],
        )
    
    def _setup_routes(self):
        """Setup HTTP routes."""
        
        @self.app.get("/", response_class=HTMLResponse)
        async def root(request: Request):
            """Main dashboard page."""
            return self.templates.TemplateResponse("dashboard.html", {"request": request})
        
        @self.app.get("/api/status")
        async def get_system_status():
            """Get system status."""
            try:
                status = self.controller.get_system_status()
                return JSONResponse(content=status)
            except Exception as e:
                self.logger.error(f"Error getting system status: {e}")
                raise HTTPException(status_code=500, detail=str(e))
        
        @self.app.get("/api/gates")
        async def get_gates():
            """Get all gates information."""
            try:
                status = self.controller.get_system_status()
                gates = status.get("gates", {})
                return JSONResponse(content=gates)
            except Exception as e:
                self.logger.error(f"Error getting gates: {e}")
                raise HTTPException(status_code=500, detail=str(e))
        
        @self.app.get("/api/gates/{gate_id}")
        async def get_gate(gate_id: str):
            """Get specific gate information."""
            try:
                status = self.controller.get_system_status()
                gates = status.get("gates", {})
                
                if gate_id not in gates:
                    raise HTTPException(status_code=404, detail="Gate not found")
                
                return JSONResponse(content=gates[gate_id])
            except HTTPException:
                raise
            except Exception as e:
                self.logger.error(f"Error getting gate {gate_id}: {e}")
                raise HTTPException(status_code=500, detail=str(e))
        
        @self.app.post("/api/gates/{gate_id}/control")
        async def control_gate(gate_id: str, action: str):
            """Control a gate manually."""
            try:
                if action not in ["open", "close", "stop"]:
                    raise HTTPException(status_code=400, detail="Invalid action")
                
                success = self.controller.manual_gate_control(gate_id, action)
                
                if success:
                    return JSONResponse(content={"status": "success", "action": action})
                else:
                    raise HTTPException(status_code=500, detail="Failed to control gate")
                    
            except HTTPException:
                raise
            except Exception as e:
                self.logger.error(f"Error controlling gate {gate_id}: {e}")
                raise HTTPException(status_code=500, detail=str(e))
        
        @self.app.get("/api/cameras/{camera_id}/frame")
        async def get_camera_frame(camera_id: str):
            """Get latest frame from a camera."""
            try:
                # This would typically return the latest frame as an image
                # For now, return a placeholder response
                return JSONResponse(content={"camera_id": camera_id, "frame_available": True})
            except Exception as e:
                self.logger.error(f"Error getting camera frame {camera_id}: {e}")
                raise HTTPException(status_code=500, detail=str(e))
        
        @self.app.get("/api/statistics")
        async def get_statistics():
            """Get system statistics."""
            try:
                status = self.controller.get_system_status()
                stats = status.get("statistics", {})
                auth_stats = status.get("authorization", {})
                
                return JSONResponse(content={
                    "system": stats,
                    "authorization": auth_stats
                })
            except Exception as e:
                self.logger.error(f"Error getting statistics: {e}")
                raise HTTPException(status_code=500, detail=str(e))
        
        @self.app.get("/api/health")
        async def health_check():
            """Health check endpoint."""
            try:
                status = self.controller.get_system_status()
                return JSONResponse(content={
                    "status": "healthy",
                    "state": status.get("state", "unknown"),
                    "uptime": status.get("uptime", 0)
                })
            except Exception as e:
                self.logger.error(f"Health check failed: {e}")
                return JSONResponse(
                    content={"status": "unhealthy", "error": str(e)},
                    status_code=500
                )
    
    def _setup_websocket_routes(self):
        """Setup WebSocket routes."""
        
        @self.app.websocket("/ws")
        async def websocket_endpoint(websocket: WebSocket):
            """WebSocket endpoint for real-time updates."""
            await self.websocket_manager.connect(websocket)
            
            try:
                while True:
                    # Keep connection alive and handle incoming messages
                    data = await websocket.receive_text()
                    
                    # Handle client messages if needed
                    try:
                        message = json.loads(data)
                        await self._handle_websocket_message(websocket, message)
                    except json.JSONDecodeError:
                        self.logger.warning(f"Invalid JSON received: {data}")
                    
            except WebSocketDisconnect:
                self.websocket_manager.disconnect(websocket)
            except Exception as e:
                self.logger.error(f"WebSocket error: {e}")
                self.websocket_manager.disconnect(websocket)
    
    async def _handle_websocket_message(self, websocket: WebSocket, message: Dict):
        """Handle incoming WebSocket messages."""
        message_type = message.get("type")
        
        if message_type == "ping":
            await self.websocket_manager.send_personal_message(
                json.dumps({"type": "pong", "timestamp": time.time()}),
                websocket
            )
        elif message_type == "subscribe":
            # Handle subscription to specific events
            events = message.get("events", [])
            await self.websocket_manager.send_personal_message(
                json.dumps({"type": "subscribed", "events": events}),
                websocket
            )
        else:
            self.logger.warning(f"Unknown WebSocket message type: {message_type}")
    
    def _start_background_tasks(self):
        """Start background tasks for real-time updates."""
        
        @self.app.on_event("startup")
        async def startup_event():
            """Startup event handler."""
            self.logger.info("SmartGate web application starting up")
            
            # Start background task for status updates
            asyncio.create_task(self._status_broadcast_task())
        
        @self.app.on_event("shutdown")
        async def shutdown_event():
            """Shutdown event handler."""
            self.logger.info("SmartGate web application shutting down")
    
    async def _status_broadcast_task(self):
        """Background task to broadcast system status updates."""
        while True:
            try:
                if self.websocket_manager.active_connections:
                    status = self.controller.get_system_status()
                    
                    message = {
                        "type": "status_update",
                        "timestamp": time.time(),
                        "data": status
                    }
                    
                    await self.websocket_manager.broadcast(json.dumps(message))
                
                # Broadcast every 2 seconds
                await asyncio.sleep(2)
                
            except Exception as e:
                self.logger.error(f"Error in status broadcast task: {e}")
                await asyncio.sleep(5)
    
    def run(self, host: str = "0.0.0.0", port: int = 8000, reload: bool = False):
        """Run the web application."""
        self.logger.info(f"Starting SmartGate web application on {host}:{port}")
        
        uvicorn.run(
            self.app,
            host=host,
            port=port,
            reload=reload,
            log_level="info"
        )


def create_web_app(controller: SmartGateController) -> SmartGateWebApp:
    """Create and configure the web application."""
    return SmartGateWebApp(controller)


if __name__ == "__main__":
    # This would typically be run from the main application
    # For standalone testing, create a mock controller
    from unittest.mock import Mock
    
    mock_controller = Mock()
    mock_controller.get_system_status.return_value = {
        "state": "running",
        "running": True,
        "uptime": 100,
        "gates": {},
        "statistics": {},
        "authorization": {}
    }
    mock_controller.manual_gate_control.return_value = True
    
    app = create_web_app(mock_controller)
    app.run()
