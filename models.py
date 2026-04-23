from extensions import db
from flask_login import UserMixin
from datetime import datetime

class User(db.Model, UserMixin):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password = db.Column(db.String(200), nullable=False)
    phone = db.Column(db.String(20))
    address = db.Column(db.String(200))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    search_logs = db.relationship('SearchLog', backref='user', lazy=True)
    favorite_routes = db.relationship('UserRouteFavorite', backref='user', lazy=True, cascade='all, delete-orphan')
    favorite_stops = db.relationship('UserStopFavorite', backref='user', lazy=True, cascade='all, delete-orphan')

class BusRoute(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    route_name = db.Column(db.String(50), nullable=False)
    start_station = db.Column(db.String(100), nullable=False)
    end_station = db.Column(db.String(100), nullable=False)
    first_bus = db.Column(db.String(10))
    last_bus = db.Column(db.String(10))
    fare = db.Column(db.Float)
    interval = db.Column(db.Integer)
    avg_speed = db.Column(db.Float, default=25.0)
    total_distance = db.Column(db.Float)
    route_type = db.Column(db.String(20), default='bus')
    status = db.Column(db.String(20), default='normal')
    status_message = db.Column(db.String(200))
    status_updated_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    route_stops = db.relationship('RouteStop', backref='route', lazy=True, cascade='all, delete-orphan')
    favorites = db.relationship('UserRouteFavorite', backref='route', lazy=True, cascade='all, delete-orphan')

class BusStop(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    stop_name = db.Column(db.String(100), nullable=False, unique=True)
    location = db.Column(db.String(200))
    description = db.Column(db.Text)
    latitude = db.Column(db.Float)
    longitude = db.Column(db.Float)
    
    route_stops = db.relationship('RouteStop', backref='stop', lazy=True, cascade='all, delete-orphan')
    favorites = db.relationship('UserStopFavorite', backref='stop', lazy=True, cascade='all, delete-orphan')

class RouteStop(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    route_id = db.Column(db.Integer, db.ForeignKey('bus_route.id'), nullable=False)
    stop_id = db.Column(db.Integer, db.ForeignKey('bus_stop.id'), nullable=False)
    order = db.Column(db.Integer, nullable=False, default=0)
    distance_from_start = db.Column(db.Float, default=0.0)
    estimated_time = db.Column(db.Integer, default=0)

class SearchLog(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    search_type = db.Column(db.String(20))
    query = db.Column(db.String(200))
    search_time = db.Column(db.DateTime, default=datetime.utcnow)

class Admin(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False, default='admin')
    password = db.Column(db.String(200), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    last_login = db.Column(db.DateTime)

class UserRouteFavorite(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    route_id = db.Column(db.Integer, db.ForeignKey('bus_route.id'), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    __table_args__ = (
        db.UniqueConstraint('user_id', 'route_id', name='unique_user_route_favorite'),
    )

class UserStopFavorite(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    stop_id = db.Column(db.Integer, db.ForeignKey('bus_stop.id'), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    __table_args__ = (
        db.UniqueConstraint('user_id', 'stop_id', name='unique_user_stop_favorite'),
    )

class RealTimeBus(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    route_id = db.Column(db.Integer, db.ForeignKey('bus_route.id'), nullable=False)
    bus_number = db.Column(db.String(50))
    current_stop_index = db.Column(db.Integer, default=0)
    next_stop_index = db.Column(db.Integer, default=1)
    status = db.Column(db.String(20), default='running')
    last_update = db.Column(db.DateTime, default=datetime.utcnow)
    latitude = db.Column(db.Float)
    longitude = db.Column(db.Float)
    
    route = db.relationship('BusRoute', backref='real_time_buses', lazy=True)
