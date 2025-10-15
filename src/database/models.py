"""
Database models for SmartGate v2.
SQLAlchemy models for gate states, detections, and system logs.
"""

from datetime import datetime
from typing import Optional
from sqlalchemy import create_engine, Column, Integer, String, Float, DateTime, Boolean, Text, ForeignKey
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker, relationship
from sqlalchemy.sql import func

Base = declarative_base()


class Gate(Base):
    """Gate information table."""
    __tablename__ = 'gates'
    
    id = Column(String(50), primary_key=True)
    name = Column(String(100), nullable=False)
    location = Column(String(100))
    enabled = Column(Boolean, default=True)
    created_at = Column(DateTime, default=func.now())
    updated_at = Column(DateTime, default=func.now(), onupdate=func.now())
    
    # Relationships
    states = relationship("GateState", back_populates="gate")
    detections = relationship("Detection", back_populates="gate")


class GateState(Base):
    """Gate state history table."""
    __tablename__ = 'gate_states'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    gate_id = Column(String(50), ForeignKey('gates.id'), nullable=False)
    state = Column(String(20), nullable=False)  # open, closed, opening, closing, stopped, error
    action = Column(String(20))  # open, close, stop, auto, manual
    timestamp = Column(DateTime, default=func.now())
    duration = Column(Float)  # Duration in seconds
    
    # Relationships
    gate = relationship("Gate", back_populates="states")


class Detection(Base):
    """Object detection results table."""
    __tablename__ = 'detections'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    gate_id = Column(String(50), ForeignKey('gates.id'), nullable=False)
    camera_id = Column(String(50), nullable=False)
    class_name = Column(String(50), nullable=False)
    confidence = Column(Float, nullable=False)
    bbox_x1 = Column(Integer)
    bbox_y1 = Column(Integer)
    bbox_x2 = Column(Integer)
    bbox_y2 = Column(Integer)
    center_x = Column(Integer)
    center_y = Column(Integer)
    area = Column(Integer)
    timestamp = Column(DateTime, default=func.now())
    
    # Relationships
    gate = relationship("Gate", back_populates="detections")


class AuthorizationDecision(Base):
    """Authorization decision history table."""
    __tablename__ = 'authorization_decisions'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    gate_id = Column(String(50), ForeignKey('gates.id'), nullable=False)
    result = Column(String(20), nullable=False)  # authorized, unauthorized, no_detection, conflict
    action = Column(String(20), nullable=False)  # open, close, ignore
    confidence = Column(Float, nullable=False)
    matched_objects = Column(Text)  # JSON string of matched objects
    matched_rule = Column(Text)  # JSON string of matched rule
    reasoning = Column(Text)
    timestamp = Column(DateTime, default=func.now())
    
    # Relationships
    gate = relationship("Gate")


class SystemLog(Base):
    """System logs table."""
    __tablename__ = 'system_logs'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    level = Column(String(10), nullable=False)  # DEBUG, INFO, WARNING, ERROR, CRITICAL
    component = Column(String(50))  # Component that generated the log
    message = Column(Text, nullable=False)
    details = Column(Text)  # Additional details as JSON
    timestamp = Column(DateTime, default=func.now())


class CameraStatus(Base):
    """Camera status history table."""
    __tablename__ = 'camera_status'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    camera_id = Column(String(50), nullable=False)
    gate_id = Column(String(50), ForeignKey('gates.id'), nullable=False)
    status = Column(String(20), nullable=False)  # running, stopped, error
    fps = Column(Float)
    frame_count = Column(Integer)
    timestamp = Column(DateTime, default=func.now())
    
    # Relationships
    gate = relationship("Gate")


class MotionEvent(Base):
    """Motion detection events table."""
    __tablename__ = 'motion_events'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    gate_id = Column(String(50), ForeignKey('gates.id'), nullable=False)
    sensor_id = Column(String(50), nullable=False)
    event_type = Column(String(20), nullable=False)  # motion_detected, motion_ended
    timestamp = Column(DateTime, default=func.now())
    
    # Relationships
    gate = relationship("Gate")


class SystemStatistics(Base):
    """System statistics table."""
    __tablename__ = 'system_statistics'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    metric_name = Column(String(50), nullable=False)
    metric_value = Column(Float, nullable=False)
    timestamp = Column(DateTime, default=func.now())


class DatabaseManager:
    """Database manager for SmartGate v2."""
    
    def __init__(self, database_url: str = "sqlite:///data/smartgate.db"):
        self.database_url = database_url
        self.engine = create_engine(database_url, echo=False)
        self.SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=self.engine)
        
        # Create tables
        Base.metadata.create_all(bind=self.engine)
    
    def get_session(self):
        """Get database session."""
        return self.SessionLocal()
    
    def create_gate(self, gate_id: str, name: str, location: str = None) -> Gate:
        """Create a new gate record."""
        with self.get_session() as session:
            gate = Gate(id=gate_id, name=name, location=location)
            session.add(gate)
            session.commit()
            session.refresh(gate)
            return gate
    
    def log_gate_state(self, gate_id: str, state: str, action: str = None, duration: float = None):
        """Log gate state change."""
        with self.get_session() as session:
            gate_state = GateState(
                gate_id=gate_id,
                state=state,
                action=action,
                duration=duration
            )
            session.add(gate_state)
            session.commit()
    
    def log_detection(self, gate_id: str, camera_id: str, class_name: str, 
                     confidence: float, bbox: tuple = None, center: tuple = None, area: int = None):
        """Log object detection result."""
        with self.get_session() as session:
            detection = Detection(
                gate_id=gate_id,
                camera_id=camera_id,
                class_name=class_name,
                confidence=confidence,
                bbox_x1=bbox[0] if bbox else None,
                bbox_y1=bbox[1] if bbox else None,
                bbox_x2=bbox[2] if bbox else None,
                bbox_y2=bbox[3] if bbox else None,
                center_x=center[0] if center else None,
                center_y=center[1] if center else None,
                area=area
            )
            session.add(detection)
            session.commit()
    
    def log_authorization_decision(self, gate_id: str, result: str, action: str, 
                                 confidence: float, matched_objects: list, 
                                 matched_rule: dict = None, reasoning: str = None):
        """Log authorization decision."""
        import json
        
        with self.get_session() as session:
            decision = AuthorizationDecision(
                gate_id=gate_id,
                result=result,
                action=action,
                confidence=confidence,
                matched_objects=json.dumps(matched_objects),
                matched_rule=json.dumps(matched_rule) if matched_rule else None,
                reasoning=reasoning
            )
            session.add(decision)
            session.commit()
    
    def log_system_event(self, level: str, component: str, message: str, details: dict = None):
        """Log system event."""
        import json
        
        with self.get_session() as session:
            log_entry = SystemLog(
                level=level,
                component=component,
                message=message,
                details=json.dumps(details) if details else None
            )
            session.add(log_entry)
            session.commit()
    
    def log_camera_status(self, camera_id: str, gate_id: str, status: str, 
                         fps: float = None, frame_count: int = None):
        """Log camera status."""
        with self.get_session() as session:
            camera_status = CameraStatus(
                camera_id=camera_id,
                gate_id=gate_id,
                status=status,
                fps=fps,
                frame_count=frame_count
            )
            session.add(camera_status)
            session.commit()
    
    def log_motion_event(self, gate_id: str, sensor_id: str, event_type: str):
        """Log motion detection event."""
        with self.get_session() as session:
            motion_event = MotionEvent(
                gate_id=gate_id,
                sensor_id=sensor_id,
                event_type=event_type
            )
            session.add(motion_event)
            session.commit()
    
    def log_statistics(self, metric_name: str, metric_value: float):
        """Log system statistics."""
        with self.get_session() as session:
            stat = SystemStatistics(
                metric_name=metric_name,
                metric_value=metric_value
            )
            session.add(stat)
            session.commit()
    
    def get_recent_detections(self, gate_id: str = None, limit: int = 100):
        """Get recent detections."""
        with self.get_session() as session:
            query = session.query(Detection)
            if gate_id:
                query = query.filter(Detection.gate_id == gate_id)
            return query.order_by(Detection.timestamp.desc()).limit(limit).all()
    
    def get_gate_statistics(self, gate_id: str, hours: int = 24):
        """Get gate statistics for the last N hours."""
        from datetime import timedelta
        
        with self.get_session() as session:
            since = datetime.now() - timedelta(hours=hours)
            
            # Get detection count
            detection_count = session.query(Detection).filter(
                Detection.gate_id == gate_id,
                Detection.timestamp >= since
            ).count()
            
            # Get authorization decisions
            auth_decisions = session.query(AuthorizationDecision).filter(
                AuthorizationDecision.gate_id == gate_id,
                AuthorizationDecision.timestamp >= since
            ).all()
            
            authorized_count = sum(1 for d in auth_decisions if d.result == 'authorized')
            unauthorized_count = sum(1 for d in auth_decisions if d.result == 'unauthorized')
            
            return {
                'detection_count': detection_count,
                'authorized_count': authorized_count,
                'unauthorized_count': unauthorized_count,
                'total_decisions': len(auth_decisions)
            }
    
    def cleanup_old_data(self, days: int = 30):
        """Clean up old data older than specified days."""
        from datetime import timedelta
        
        cutoff_date = datetime.now() - timedelta(days=days)
        
        with self.get_session() as session:
            # Clean up old detections
            session.query(Detection).filter(Detection.timestamp < cutoff_date).delete()
            
            # Clean up old gate states
            session.query(GateState).filter(GateState.timestamp < cutoff_date).delete()
            
            # Clean up old authorization decisions
            session.query(AuthorizationDecision).filter(AuthorizationDecision.timestamp < cutoff_date).delete()
            
            # Clean up old system logs
            session.query(SystemLog).filter(SystemLog.timestamp < cutoff_date).delete()
            
            # Clean up old camera status
            session.query(CameraStatus).filter(CameraStatus.timestamp < cutoff_date).delete()
            
            # Clean up old motion events
            session.query(MotionEvent).filter(MotionEvent.timestamp < cutoff_date).delete()
            
            # Clean up old statistics
            session.query(SystemStatistics).filter(SystemStatistics.timestamp < cutoff_date).delete()
            
            session.commit()
    
    def get_database_stats(self):
        """Get database statistics."""
        with self.get_session() as session:
            stats = {}
            
            # Count records in each table
            stats['gates'] = session.query(Gate).count()
            stats['gate_states'] = session.query(GateState).count()
            stats['detections'] = session.query(Detection).count()
            stats['authorization_decisions'] = session.query(AuthorizationDecision).count()
            stats['system_logs'] = session.query(SystemLog).count()
            stats['camera_status'] = session.query(CameraStatus).count()
            stats['motion_events'] = session.query(MotionEvent).count()
            stats['system_statistics'] = session.query(SystemStatistics).count()
            
            return stats
