from datetime import datetime, timedelta
from collections import defaultdict, deque
import math
import heapq

def calculate_distance(lat1, lon1, lat2, lon2):
    if None in [lat1, lon1, lat2, lon2]:
        return 1.0
    R = 6371.0
    lat1_rad = math.radians(lat1)
    lon1_rad = math.radians(lon1)
    lat2_rad = math.radians(lat2)
    lon2_rad = math.radians(lon2)
    
    dlon = lon2_rad - lon1_rad
    dlat = lat2_rad - lat1_rad
    
    a = math.sin(dlat / 2)**2 + math.cos(lat1_rad) * math.cos(lat2_rad) * math.sin(dlon / 2)**2
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    
    distance = R * c
    return distance

class TransferPlanner:
    def __init__(self, db):
        self.db = db
    
    def build_transport_graph(self):
        from models import BusRoute, BusStop, RouteStop
        
        graph = defaultdict(list)
        stop_to_routes = defaultdict(list)
        route_stops_info = {}
        
        routes = BusRoute.query.all()
        
        for route in routes:
            route_stops = RouteStop.query.filter_by(route_id=route.id).order_by(RouteStop.order).all()
            stops = [rs.stop for rs in route_stops]
            route_stops_info[route.id] = []
            
            for i, rs in enumerate(route_stops):
                stop_name = rs.stop.stop_name
                stop_to_routes[stop_name].append({
                    'route_id': route.id,
                    'route_name': route.route_name,
                    'stop_index': i,
                    'total_stops': len(stops)
                })
                
                route_stops_info[route.id].append({
                    'stop_id': rs.stop_id,
                    'stop_name': stop_name,
                    'stop': rs.stop,
                    'order': rs.order,
                    'index': i
                })
                
                if i < len(stops) - 1:
                    next_rs = route_stops[i + 1]
                    distance = calculate_distance(
                        rs.stop.latitude, rs.stop.longitude,
                        next_rs.stop.latitude, next_rs.stop.longitude
                    )
                    estimated_time = int((distance / (route.avg_speed or 25)) * 60)
                    if estimated_time < 3:
                        estimated_time = 3
                    
                    graph[stop_name].append({
                        'to': next_rs.stop.stop_name,
                        'route_id': route.id,
                        'route_name': route.route_name,
                        'distance': distance,
                        'time': estimated_time,
                        'fare': route.fare / len(stops) if route.fare else 0,
                        'type': 'direct'
                    })
        
        return graph, stop_to_routes, route_stops_info
    
    def find_transfer_routes(self, start_stop_name, end_stop_name, max_transfers=2):
        from models import BusRoute, BusStop, RouteStop
        
        if not start_stop_name or not end_stop_name:
            return []
        
        if start_stop_name == end_stop_name:
            return []
        
        start_stop = BusStop.query.filter(BusStop.stop_name.contains(start_stop_name)).first()
        end_stop = BusStop.query.filter(BusStop.stop_name.contains(end_stop_name)).first()
        
        if not start_stop or not end_stop:
            return []
        
        start_name = start_stop.stop_name
        end_name = end_stop.stop_name
        
        graph, stop_to_routes, route_stops_info = self.build_transport_graph()
        
        if start_name not in stop_to_routes or end_name not in stop_to_routes:
            return []
        
        direct_routes = []
        for start_info in stop_to_routes[start_name]:
            for end_info in stop_to_routes[end_name]:
                if start_info['route_id'] == end_info['route_id']:
                    if start_info['stop_index'] < end_info['stop_index']:
                        route = BusRoute.query.get(start_info['route_id'])
                        route_stops = route_stops_info[route.id]
                        path_stops = []
                        total_distance = 0
                        total_time = 0
                        
                        for i in range(start_info['stop_index'], end_info['stop_index'] + 1):
                            path_stops.append(route_stops[i])
                        
                        for i in range(start_info['stop_index'], end_info['stop_index']):
                            rs = route_stops[i]
                            next_rs = route_stops[i + 1]
                            distance = calculate_distance(
                                rs['stop'].latitude, rs['stop'].longitude,
                                next_rs['stop'].latitude, next_rs['stop'].longitude
                            )
                            total_distance += distance
                            total_time += int((distance / (route.avg_speed or 25)) * 60) or 3
                        
                        direct_routes.append({
                            'type': 'direct',
                            'transfers': 0,
                            'routes': [{
                                'route_id': route.id,
                                'route_name': route.route_name,
                                'from_stop': start_name,
                                'to_stop': end_name,
                                'stops': path_stops,
                                'stop_count': end_info['stop_index'] - start_info['stop_index'] + 1
                            }],
                            'total_time': total_time,
                            'total_distance': round(total_distance, 2),
                            'total_fare': route.fare or 0,
                            'from_stop': start_name,
                            'to_stop': end_name
                        })
        
        transfer_routes = []
        
        if max_transfers >= 1:
            for start_info in stop_to_routes[start_name]:
                first_route = BusRoute.query.get(start_info['route_id'])
                first_route_stops = route_stops_info[first_route.id]
                
                for i in range(start_info['stop_index'] + 1, len(first_route_stops)):
                    transfer_stop_name = first_route_stops[i]['stop_name']
                    
                    if transfer_stop_name in stop_to_routes:
                        for transfer_info in stop_to_routes[transfer_stop_name]:
                            if transfer_info['route_id'] != start_info['route_id']:
                                second_route = BusRoute.query.get(transfer_info['route_id'])
                                second_route_stops = route_stops_info[second_route.id]
                                
                                for end_info in stop_to_routes[end_name]:
                                    if end_info['route_id'] == transfer_info['route_id']:
                                        if transfer_info['stop_index'] < end_info['stop_index']:
                                            first_path = first_route_stops[start_info['stop_index']:i + 1]
                                            second_path = second_route_stops[transfer_info['stop_index']:end_info['stop_index'] + 1]
                                            
                                            total_time = 0
                                            total_distance = 0
                                            
                                            for j in range(start_info['stop_index'], i):
                                                rs = first_route_stops[j]
                                                next_rs = first_route_stops[j + 1]
                                                distance = calculate_distance(
                                                    rs['stop'].latitude, rs['stop'].longitude,
                                                    next_rs['stop'].latitude, next_rs['stop'].longitude
                                                )
                                                total_distance += distance
                                                total_time += int((distance / (first_route.avg_speed or 25)) * 60) or 3
                                            
                                            for j in range(transfer_info['stop_index'], end_info['stop_index']):
                                                rs = second_route_stops[j]
                                                next_rs = second_route_stops[j + 1]
                                                distance = calculate_distance(
                                                    rs['stop'].latitude, rs['stop'].longitude,
                                                    next_rs['stop'].latitude, next_rs['stop'].longitude
                                                )
                                                total_distance += distance
                                                total_time += int((distance / (second_route.avg_speed or 25)) * 60) or 3
                                            
                                            total_time += 10
                                            
                                            total_fare = (first_route.fare or 0) + (second_route.fare or 0)
                                            
                                            transfer_routes.append({
                                                'type': 'transfer',
                                                'transfers': 1,
                                                'routes': [
                                                    {
                                                        'route_id': first_route.id,
                                                        'route_name': first_route.route_name,
                                                        'from_stop': start_name,
                                                        'to_stop': transfer_stop_name,
                                                        'stops': first_path,
                                                        'stop_count': len(first_path)
                                                    },
                                                    {
                                                        'route_id': second_route.id,
                                                        'route_name': second_route.route_name,
                                                        'from_stop': transfer_stop_name,
                                                        'to_stop': end_name,
                                                        'stops': second_path,
                                                        'stop_count': len(second_path)
                                                    }
                                                ],
                                                'total_time': total_time,
                                                'total_distance': round(total_distance, 2),
                                                'total_fare': round(total_fare, 1),
                                                'transfer_stop': transfer_stop_name,
                                                'from_stop': start_name,
                                                'to_stop': end_name
                                            })
        
        all_routes = direct_routes + transfer_routes
        all_routes.sort(key=lambda x: (x['transfers'], x['total_time']))
        
        return all_routes[:10]
    
    def find_nearest_stops(self, latitude, longitude, count=5):
        from models import BusStop
        
        stops = BusStop.query.all()
        stops_with_distance = []
        
        for stop in stops:
            if stop.latitude and stop.longitude:
                distance = calculate_distance(latitude, longitude, stop.latitude, stop.longitude)
                stops_with_distance.append({
                    'stop': stop,
                    'distance': round(distance, 2)
                })
        
        stops_with_distance.sort(key=lambda x: x['distance'])
        return stops_with_distance[:count]

class RealTimeSimulator:
    def __init__(self, db):
        self.db = db
    
    def simulate_bus_movement(self, route_id):
        from models import BusRoute, RouteStop, RealTimeBus
        
        route = BusRoute.query.get(route_id)
        if not route:
            return None
        
        route_stops = RouteStop.query.filter_by(route_id=route_id).order_by(RouteStop.order).all()
        if not route_stops:
            return None
        
        real_time_bus = RealTimeBus.query.filter_by(route_id=route_id).first()
        
        if not real_time_bus:
            real_time_bus = RealTimeBus(
                route_id=route_id,
                bus_number=f"{route.route_name}-001",
                current_stop_index=0,
                next_stop_index=1,
                status='running'
            )
            self.db.session.add(real_time_bus)
            self.db.session.commit()
        
        now = datetime.now()
        time_since_update = (now - real_time_bus.last_update).total_seconds() / 60
        
        if time_since_update >= 1:
            if real_time_bus.next_stop_index < len(route_stops):
                real_time_bus.current_stop_index = real_time_bus.next_stop_index
                real_time_bus.next_stop_index += 1
                
                if real_time_bus.next_stop_index >= len(route_stops):
                    real_time_bus.status = 'terminated'
                    real_time_bus.next_stop_index = len(route_stops) - 1
            else:
                real_time_bus.status = 'terminated'
            
            current_stop = route_stops[real_time_bus.current_stop_index].stop
            real_time_bus.latitude = current_stop.latitude
            real_time_bus.longitude = current_stop.longitude
            real_time_bus.last_update = now
            
            self.db.session.commit()
        
        return self.get_route_real_time_info(route_id)
    
    def get_route_real_time_info(self, route_id):
        from models import BusRoute, RouteStop, RealTimeBus
        
        route = BusRoute.query.get(route_id)
        if not route:
            return None
        
        route_stops = RouteStop.query.filter_by(route_id=route_id).order_by(RouteStop.order).all()
        if not route_stops:
            return None
        
        real_time_bus = RealTimeBus.query.filter_by(route_id=route_id).first()
        
        if not real_time_bus:
            real_time_bus = RealTimeBus(
                route_id=route_id,
                bus_number=f"{route.route_name}-001",
                current_stop_index=0,
                next_stop_index=1,
                status='running',
                last_update=datetime.now()
            )
            self.db.session.add(real_time_bus)
            self.db.session.commit()
        
        stops_info = []
        current_index = real_time_bus.current_stop_index
        avg_speed = route.avg_speed or 25
        
        for i, rs in enumerate(route_stops):
            stop = rs.stop
            
            if i < current_index:
                status = 'passed'
                eta_minutes = 0
            elif i == current_index:
                status = 'current'
                eta_minutes = 0
            else:
                status = 'upcoming'
                total_distance = 0
                for j in range(current_index, i):
                    current_stop = route_stops[j].stop
                    next_stop = route_stops[j + 1].stop
                    distance = calculate_distance(
                        current_stop.latitude, current_stop.longitude,
                        next_stop.latitude, next_stop.longitude
                    )
                    total_distance += distance
                
                eta_minutes = int((total_distance / avg_speed) * 60)
                if eta_minutes < 1 and i == current_index + 1:
                    eta_minutes = 1
                elif eta_minutes < 3:
                    eta_minutes = 3
            
            stops_info.append({
                'stop_id': stop.id,
                'stop_name': stop.stop_name,
                'index': i,
                'status': status,
                'eta_minutes': eta_minutes,
                'latitude': stop.latitude,
                'longitude': stop.longitude,
                'location': stop.location
            })
        
        current_stop_info = stops_info[current_index] if current_index < len(stops_info) else None
        next_stop_info = stops_info[real_time_bus.next_stop_index] if real_time_bus.next_stop_index < len(stops_info) else None
        
        return {
            'route_id': route.id,
            'route_name': route.route_name,
            'bus_number': real_time_bus.bus_number,
            'status': real_time_bus.status,
            'current_stop': current_stop_info,
            'next_stop': next_stop_info,
            'stops': stops_info,
            'last_update': real_time_bus.last_update.strftime('%H:%M:%S')
        }
    
    def get_all_routes_real_time(self):
        from models import BusRoute
        
        routes = BusRoute.query.all()
        real_time_info = []
        
        for route in routes:
            try:
                info = self.get_route_real_time_info(route.id)
                if info:
                    real_time_info.append(info)
            except Exception:
                pass
        
        return real_time_info
