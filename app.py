from flask import Flask, render_template, request, redirect, url_for, flash, session
from flask_login import login_user, login_required, logout_user, current_user
from flask_wtf.csrf import generate_csrf
from datetime import datetime
from config import Config
from extensions import db, bcrypt, login_manager, csrf
from models import User, BusRoute, BusStop, RouteStop, SearchLog

def create_app():
    app = Flask(__name__)
    app.config.from_object(Config)
    app.config['WTF_CSRF_ENABLED'] = True
    
    db.init_app(app)
    bcrypt.init_app(app)
    login_manager.init_app(app)
    csrf.init_app(app)
    login_manager.login_view = 'login'
    login_manager.login_message = '请先登录后再访问此页面'
    
    @login_manager.user_loader
    def load_user(user_id):
        return User.query.get(int(user_id))
    
    @app.context_processor
    def inject_now():
        return {'now': datetime.now()}
    
    @app.route('/')
    def index():
        return redirect(url_for('bus_routes'))
    
    @app.route('/register', methods=['GET', 'POST'])
    def register():
        if current_user.is_authenticated:
            return redirect(url_for('index'))
        
        if request.method == 'POST':
            username = request.form.get('username')
            email = request.form.get('email')
            password = request.form.get('password')
            confirm_password = request.form.get('confirm_password')
            
            if password != confirm_password:
                flash('两次输入的密码不一致', 'danger')
                return redirect(url_for('register'))
            
            if User.query.filter_by(username=username).first():
                flash('用户名已存在', 'danger')
                return redirect(url_for('register'))
            
            if User.query.filter_by(email=email).first():
                flash('邮箱已被注册', 'danger')
                return redirect(url_for('register'))
            
            hashed_password = bcrypt.generate_password_hash(password).decode('utf-8')
            user = User(username=username, email=email, password=hashed_password)
            db.session.add(user)
            db.session.commit()
            
            flash('注册成功，请登录', 'success')
            return redirect(url_for('login'))
        
        return render_template('register.html')
    
    @app.route('/login', methods=['GET', 'POST'])
    def login():
        if current_user.is_authenticated:
            return redirect(url_for('index'))
        
        if request.method == 'POST':
            username = request.form.get('username')
            password = request.form.get('password')
            
            user = User.query.filter_by(username=username).first()
            
            if user and bcrypt.check_password_hash(user.password, password):
                login_user(user)
                flash('登录成功', 'success')
                next_page = request.args.get('next')
                return redirect(next_page or url_for('index'))
            else:
                flash('用户名或密码错误', 'danger')
        
        return render_template('login.html')
    
    @app.route('/admin/login', methods=['GET', 'POST'])
    def admin_login():
        if session.get('admin_logged_in'):
            return redirect(url_for('admin_dashboard'))
        
        if request.method == 'POST':
            password = request.form.get('password')
            
            if password == app.config['ADMIN_PASSWORD']:
                session['admin_logged_in'] = True
                flash('管理员登录成功', 'success')
                return redirect(url_for('admin_dashboard'))
            else:
                flash('密码错误', 'danger')
        
        return render_template('admin_login.html')
    
    @app.route('/admin/logout')
    def admin_logout():
        session.pop('admin_logged_in', None)
        flash('已退出管理员登录', 'info')
        return redirect(url_for('index'))
    
    @app.route('/logout')
    @login_required
    def logout():
        logout_user()
        flash('已退出登录', 'info')
        return redirect(url_for('login'))
    
    @app.route('/profile', methods=['GET', 'POST'])
    @login_required
    def profile():
        if request.method == 'POST':
            email = request.form.get('email')
            phone = request.form.get('phone')
            address = request.form.get('address')
            
            if User.query.filter_by(email=email).first() and email != current_user.email:
                flash('邮箱已被使用', 'danger')
                return redirect(url_for('profile'))
            
            current_user.email = email
            current_user.phone = phone
            current_user.address = address
            
            if request.form.get('new_password'):
                new_password = request.form.get('new_password')
                current_user.password = bcrypt.generate_password_hash(new_password).decode('utf-8')
            
            db.session.commit()
            flash('个人信息已更新', 'success')
            return redirect(url_for('profile'))
        
        return render_template('profile.html')
    
    @app.route('/bus-routes')
    def bus_routes():
        routes = BusRoute.query.all()
        return render_template('bus_routes.html', routes=routes)
    
    @app.route('/bus-route/<int:route_id>')
    def route_detail(route_id):
        route = BusRoute.query.get_or_404(route_id)
        route_stops = RouteStop.query.filter_by(route_id=route_id).order_by(RouteStop.order).all()
        stops = [rs.stop for rs in route_stops]
        return render_template('route_detail.html', route=route, stops=stops)
    
    @app.route('/search', methods=['GET', 'POST'])
    def search():
        results = []
        search_type = None
        query = None
        
        if request.method == 'POST':
            search_type = request.form.get('search_type')
            query = request.form.get('query', '').strip()
            
            if current_user.is_authenticated:
                log = SearchLog(
                    user_id=current_user.id,
                    search_type=search_type,
                    query=query,
                    search_time=datetime.now()
                )
                db.session.add(log)
                db.session.commit()
            
            if search_type == 'route' and query:
                results = BusRoute.query.filter(
                    BusRoute.route_name.contains(query) |
                    BusRoute.start_station.contains(query) |
                    BusRoute.end_station.contains(query)
                ).all()
            elif search_type == 'stop' and query:
                stop = BusStop.query.filter(BusStop.stop_name.contains(query)).first()
                if stop:
                    route_stops = RouteStop.query.filter_by(stop_id=stop.id).all()
                    route_ids = [rs.route_id for rs in route_stops]
                    results = BusRoute.query.filter(BusRoute.id.in_(route_ids)).all()
            elif search_type == 'transfer':
                start = request.form.get('start_stop', '').strip()
                end = request.form.get('end_stop', '').strip()
                query = f'{start} -> {end}'
                
                if start and end:
                    start_routes = set()
                    end_routes = set()
                    
                    start_stop = BusStop.query.filter(BusStop.stop_name.contains(start)).first()
                    if start_stop:
                        route_stops = RouteStop.query.filter_by(stop_id=start_stop.id).all()
                        start_routes = set(rs.route_id for rs in route_stops)
                    
                    end_stop = BusStop.query.filter(BusStop.stop_name.contains(end)).first()
                    if end_stop:
                        route_stops = RouteStop.query.filter_by(stop_id=end_stop.id).all()
                        end_routes = set(rs.route_id for rs in route_stops)
                    
                    direct_routes = start_routes & end_routes
                    if direct_routes:
                        results = BusRoute.query.filter(BusRoute.id.in_(direct_routes)).all()
                    else:
                        results = []
                        if start_routes and end_routes:
                            results = BusRoute.query.filter(
                                BusRoute.id.in_(list(start_routes) + list(end_routes))
                            ).all()
        
        return render_template('search.html', results=results, search_type=search_type, query=query)
    
    @app.route('/admin')
    def admin_dashboard():
        if not session.get('admin_logged_in'):
            return redirect(url_for('admin_login'))
        
        total_users = User.query.count()
        total_routes = BusRoute.query.count()
        total_stops = BusStop.query.count()
        total_searches = SearchLog.query.count()
        
        recent_searches = SearchLog.query.order_by(SearchLog.search_time.desc()).limit(10).all()
        
        return render_template('admin_dashboard.html', 
                             total_users=total_users,
                             total_routes=total_routes,
                             total_stops=total_stops,
                             total_searches=total_searches,
                             recent_searches=recent_searches)
    
    @app.route('/admin/routes')
    def admin_routes():
        if not session.get('admin_logged_in'):
            return redirect(url_for('admin_login'))
        
        routes = BusRoute.query.all()
        return render_template('admin_routes.html', routes=routes)
    
    @app.route('/admin/routes/add', methods=['GET', 'POST'])
    def admin_add_route():
        if not session.get('admin_logged_in'):
            return redirect(url_for('admin_login'))
        
        if request.method == 'POST':
            route_name = request.form.get('route_name')
            start_station = request.form.get('start_station')
            end_station = request.form.get('end_station')
            first_bus = request.form.get('first_bus')
            last_bus = request.form.get('last_bus')
            fare = request.form.get('fare')
            interval = request.form.get('interval')
            
            route = BusRoute(
                route_name=route_name,
                start_station=start_station,
                end_station=end_station,
                first_bus=first_bus,
                last_bus=last_bus,
                fare=float(fare) if fare else None,
                interval=int(interval) if interval else None
            )
            db.session.add(route)
            db.session.commit()
            
            flash('线路添加成功', 'success')
            return redirect(url_for('admin_routes'))
        
        return render_template('admin_route_form.html', route=None)
    
    @app.route('/admin/routes/edit/<int:route_id>', methods=['GET', 'POST'])
    def admin_edit_route(route_id):
        if not session.get('admin_logged_in'):
            return redirect(url_for('admin_login'))
        
        route = BusRoute.query.get_or_404(route_id)
        
        if request.method == 'POST':
            route.route_name = request.form.get('route_name')
            route.start_station = request.form.get('start_station')
            route.end_station = request.form.get('end_station')
            route.first_bus = request.form.get('first_bus')
            route.last_bus = request.form.get('last_bus')
            route.fare = float(request.form.get('fare')) if request.form.get('fare') else None
            route.interval = int(request.form.get('interval')) if request.form.get('interval') else None
            
            db.session.commit()
            flash('线路更新成功', 'success')
            return redirect(url_for('admin_routes'))
        
        return render_template('admin_route_form.html', route=route)
    
    @app.route('/admin/routes/delete/<int:route_id>', methods=['POST'])
    def admin_delete_route(route_id):
        if not session.get('admin_logged_in'):
            return redirect(url_for('admin_login'))
        
        route = BusRoute.query.get_or_404(route_id)
        RouteStop.query.filter_by(route_id=route_id).delete()
        db.session.delete(route)
        db.session.commit()
        
        flash('线路已删除', 'success')
        return redirect(url_for('admin_routes'))
    
    @app.route('/admin/stops')
    def admin_stops():
        if not session.get('admin_logged_in'):
            return redirect(url_for('admin_login'))
        
        stops = BusStop.query.all()
        return render_template('admin_stops.html', stops=stops)
    
    @app.route('/admin/stops/add', methods=['GET', 'POST'])
    def admin_add_stop():
        if not session.get('admin_logged_in'):
            return redirect(url_for('admin_login'))
        
        if request.method == 'POST':
            stop_name = request.form.get('stop_name')
            location = request.form.get('location')
            description = request.form.get('description')
            
            if BusStop.query.filter_by(stop_name=stop_name).first():
                flash('站点已存在', 'danger')
                return redirect(url_for('admin_add_stop'))
            
            stop = BusStop(
                stop_name=stop_name,
                location=location,
                description=description
            )
            db.session.add(stop)
            db.session.commit()
            
            flash('站点添加成功', 'success')
            return redirect(url_for('admin_stops'))
        
        return render_template('admin_stop_form.html', stop=None)
    
    @app.route('/admin/stops/edit/<int:stop_id>', methods=['GET', 'POST'])
    def admin_edit_stop(stop_id):
        if not session.get('admin_logged_in'):
            return redirect(url_for('admin_login'))
        
        stop = BusStop.query.get_or_404(stop_id)
        
        if request.method == 'POST':
            new_name = request.form.get('stop_name')
            if new_name != stop.stop_name and BusStop.query.filter_by(stop_name=new_name).first():
                flash('站点名称已存在', 'danger')
                return redirect(url_for('admin_edit_stop', stop_id=stop_id))
            
            stop.stop_name = new_name
            stop.location = request.form.get('location')
            stop.description = request.form.get('description')
            
            db.session.commit()
            flash('站点更新成功', 'success')
            return redirect(url_for('admin_stops'))
        
        return render_template('admin_stop_form.html', stop=stop)
    
    @app.route('/admin/stops/delete/<int:stop_id>', methods=['POST'])
    def admin_delete_stop(stop_id):
        if not session.get('admin_logged_in'):
            return redirect(url_for('admin_login'))
        
        stop = BusStop.query.get_or_404(stop_id)
        RouteStop.query.filter_by(stop_id=stop_id).delete()
        db.session.delete(stop)
        db.session.commit()
        
        flash('站点已删除', 'success')
        return redirect(url_for('admin_stops'))
    
    @app.route('/admin/route-stops/<int:route_id>')
    def admin_route_stops(route_id):
        if not session.get('admin_logged_in'):
            return redirect(url_for('admin_login'))
        
        route = BusRoute.query.get_or_404(route_id)
        route_stops = RouteStop.query.filter_by(route_id=route_id).order_by(RouteStop.order).all()
        assigned_stop_ids = [rs.stop_id for rs in route_stops]
        available_stops = BusStop.query.filter(~BusStop.id.in_(assigned_stop_ids)).all()
        
        return render_template('admin_route_stops.html', 
                             route=route, 
                             route_stops=route_stops,
                             available_stops=available_stops)
    
    @app.route('/admin/route-stops/add/<int:route_id>', methods=['POST'])
    def admin_add_route_stop(route_id):
        if not session.get('admin_logged_in'):
            return redirect(url_for('admin_login'))
        
        stop_id = request.form.get('stop_id')
        order = request.form.get('order')
        
        existing = RouteStop.query.filter_by(route_id=route_id, stop_id=stop_id).first()
        if existing:
            flash('该站点已在该线路中', 'danger')
            return redirect(url_for('admin_route_stops', route_id=route_id))
        
        route_stop = RouteStop(
            route_id=route_id,
            stop_id=int(stop_id),
            order=int(order) if order else 0
        )
        db.session.add(route_stop)
        db.session.commit()
        
        flash('站点已添加到线路', 'success')
        return redirect(url_for('admin_route_stops', route_id=route_id))
    
    @app.route('/admin/route-stops/remove/<int:route_id>/<int:stop_id>', methods=['POST'])
    def admin_remove_route_stop(route_id, stop_id):
        if not session.get('admin_logged_in'):
            return redirect(url_for('admin_login'))
        
        route_stop = RouteStop.query.filter_by(route_id=route_id, stop_id=stop_id).first()
        if route_stop:
            db.session.delete(route_stop)
            db.session.commit()
            flash('站点已从线路中移除', 'success')
        
        return redirect(url_for('admin_route_stops', route_id=route_id))
    
    return app

def init_db(app):
    with app.app_context():
        db.create_all()
        
        if BusStop.query.count() == 0:
            sample_stops = [
                BusStop(stop_name='火车站', location='市中心', description='主要交通枢纽'),
                BusStop(stop_name='市政府', location='行政中心', description='市政府办公楼'),
                BusStop(stop_name='人民广场', location='商业中心', description='大型商业广场'),
                BusStop(stop_name='大学城', location='教育园区', description='多所高校聚集区'),
                BusStop(stop_name='科技园', location='开发区', description='高新技术产业区'),
                BusStop(stop_name='医院', location='医疗区', description='三甲医院'),
                BusStop(stop_name='公园', location='休闲区', description='城市公园'),
                BusStop(stop_name='汽车站', location='交通区', description='长途汽车站'),
            ]
            db.session.add_all(sample_stops)
            
            sample_routes = [
                BusRoute(
                    route_name='1路',
                    start_station='火车站',
                    end_station='大学城',
                    first_bus='06:00',
                    last_bus='22:00',
                    fare=2.0,
                    interval=10
                ),
                BusRoute(
                    route_name='2路',
                    start_station='汽车站',
                    end_station='科技园',
                    first_bus='06:30',
                    last_bus='21:30',
                    fare=2.0,
                    interval=15
                ),
                BusRoute(
                    route_name='3路',
                    start_station='火车站',
                    end_station='公园',
                    first_bus='05:30',
                    last_bus='23:00',
                    fare=1.5,
                    interval=8
                ),
            ]
            db.session.add_all(sample_routes)
            db.session.commit()
            
            route1 = BusRoute.query.filter_by(route_name='1路').first()
            route2 = BusRoute.query.filter_by(route_name='2路').first()
            route3 = BusRoute.query.filter_by(route_name='3路').first()
            
            stops = {s.stop_name: s for s in BusStop.query.all()}
            
            route1_stops = [
                RouteStop(route_id=route1.id, stop_id=stops['火车站'].id, order=1),
                RouteStop(route_id=route1.id, stop_id=stops['市政府'].id, order=2),
                RouteStop(route_id=route1.id, stop_id=stops['人民广场'].id, order=3),
                RouteStop(route_id=route1.id, stop_id=stops['医院'].id, order=4),
                RouteStop(route_id=route1.id, stop_id=stops['大学城'].id, order=5),
            ]
            
            route2_stops = [
                RouteStop(route_id=route2.id, stop_id=stops['汽车站'].id, order=1),
                RouteStop(route_id=route2.id, stop_id=stops['人民广场'].id, order=2),
                RouteStop(route_id=route2.id, stop_id=stops['科技园'].id, order=3),
            ]
            
            route3_stops = [
                RouteStop(route_id=route3.id, stop_id=stops['火车站'].id, order=1),
                RouteStop(route_id=route3.id, stop_id=stops['公园'].id, order=2),
                RouteStop(route_id=route3.id, stop_id=stops['医院'].id, order=3),
            ]
            
            db.session.add_all(route1_stops)
            db.session.add_all(route2_stops)
            db.session.add_all(route3_stops)
            db.session.commit()
        
        print('数据库初始化完成！')
        print('管理员密码: admin123')
        print('示例数据已添加: 1路、2路、3路公交线')

app = create_app()

if __name__ == '__main__':
    init_db(app)
    app.run(debug=True, port=5000)
