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

class BusRoute(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    route_name = db.Column(db.String(50), nullable=False)
    start_station = db.Column(db.String(100), nullable=False)
    end_station = db.Column(db.String(100), nullable=False)
    first_bus = db.Column(db.String(10))
    last_bus = db.Column(db.String(10))
    fare = db.Column(db.Float)
    interval = db.Column(db.Integer)
    
    route_stops = db.relationship('RouteStop', backref='route', lazy=True, cascade='all, delete-orphan')

class BusStop(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    stop_name = db.Column(db.String(100), nullable=False, unique=True)
    location = db.Column(db.String(200))
    description = db.Column(db.Text)
    
    route_stops = db.relationship('RouteStop', backref='stop', lazy=True, cascade='all, delete-orphan')

class RouteStop(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    route_id = db.Column(db.Integer, db.ForeignKey('bus_route.id'), nullable=False)
    stop_id = db.Column(db.Integer, db.ForeignKey('bus_stop.id'), nullable=False)
    order = db.Column(db.Integer, nullable=False, default=0)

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
