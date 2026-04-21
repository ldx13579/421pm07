from flask import Flask, render_template, request, redirect, url_for, flash, session
from flask_login import login_user, login_required, logout_user, current_user
from flask_wtf.csrf import generate_csrf
from datetime import datetime
from config import Config
from extensions import db, bcrypt, login_manager, csrf
from models import User, BusRoute, BusStop, RouteStop, SearchLog, Admin
from sqlalchemy.exc import SQLAlchemyError, IntegrityError, OperationalError
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

def safe_db_commit():
    try:
        db.session.commit()
        return True
    except IntegrityError as e:
        db.session.rollback()
        logger.error(f"数据库完整性错误: {str(e)}")
        flash('数据冲突，请重试', 'danger')
        return False
    except OperationalError as e:
        db.session.rollback()
        logger.error(f"数据库连接错误: {str(e)}")
        flash('数据库连接失败，请稍后重试', 'danger')
        return False
    except SQLAlchemyError as e:
        db.session.rollback()
        logger.error(f"数据库错误: {str(e)}")
        flash('操作失败，请稍后重试', 'danger')
        return False
    except Exception as e:
        db.session.rollback()
        logger.error(f"未知错误: {str(e)}")
        flash('系统错误，请稍后重试', 'danger')
        return False

def safe_db_add(obj):
    try:
        db.session.add(obj)
        return True
    except Exception as e:
        logger.error(f"添加对象失败: {str(e)}")
        return False

def safe_db_delete(obj):
    try:
        db.session.delete(obj)
        return True
    except Exception as e:
        logger.error(f"删除对象失败: {str(e)}")
        return False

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
        try:
            return User.query.get(int(user_id))
        except Exception as e:
            logger.error(f"加载用户失败: {str(e)}")
            return None
    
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
            username = request.form.get('username', '').strip()
            email = request.form.get('email', '').strip()
            password = request.form.get('password', '')
            confirm_password = request.form.get('confirm_password', '')
            
            if password != confirm_password:
                flash('两次输入的密码不一致', 'danger')
                return redirect(url_for('register'))
            
            try:
                if User.query.filter_by(username=username).first():
                    flash('用户名已存在', 'danger')
                    return redirect(url_for('register'))
                
                if User.query.filter_by(email=email).first():
                    flash('邮箱已被注册', 'danger')
                    return redirect(url_for('register'))
            except SQLAlchemyError as e:
                logger.error(f"查询用户失败: {str(e)}")
                flash('注册失败，请稍后重试', 'danger')
                return redirect(url_for('register'))
            
            try:
                hashed_password = bcrypt.generate_password_hash(password).decode('utf-8')
                user = User(username=username, email=email, password=hashed_password)
                
                if safe_db_add(user) and safe_db_commit():
                    flash('注册成功，请登录', 'success')
                    return redirect(url_for('login'))
                else:
                    return redirect(url_for('register'))
            except Exception as e:
                logger.error(f"创建用户失败: {str(e)}")
                flash('注册失败，请稍后重试', 'danger')
                return redirect(url_for('register'))
        
        return render_template('register.html')
    
    @app.route('/login', methods=['GET', 'POST'])
    def login():
        if current_user.is_authenticated:
            return redirect(url_for('index'))
        
        if request.method == 'POST':
            username = request.form.get('username', '').strip()
            password = request.form.get('password', '')
            
            try:
                user = User.query.filter_by(username=username).first()
                
                if user and bcrypt.check_password_hash(user.password, password):
                    login_user(user)
                    flash('登录成功', 'success')
                    next_page = request.args.get('next')
                    return redirect(next_page or url_for('index'))
                else:
                    flash('用户名或密码错误', 'danger')
            except SQLAlchemyError as e:
                logger.error(f"登录查询失败: {str(e)}")
                flash('登录失败，请稍后重试', 'danger')
        
        return render_template('login.html')
    
    @app.route('/admin/login', methods=['GET', 'POST'])
    def admin_login():
        if session.get('admin_logged_in'):
            return redirect(url_for('admin_dashboard'))
        
        if request.method == 'POST':
            password = request.form.get('password', '')
            
            try:
                admin = Admin.query.filter_by(username='admin').first()
                
                if admin and bcrypt.check_password_hash(admin.password, password):
                    admin.last_login = datetime.now()
                    safe_db_commit()
                    session['admin_logged_in'] = True
                    flash('管理员登录成功', 'success')
                    return redirect(url_for('admin_dashboard'))
                else:
                    flash('管理员密码错误', 'danger')
            except SQLAlchemyError as e:
                logger.error(f"管理员登录失败: {str(e)}")
                flash('登录失败，请稍后重试', 'danger')
        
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
            email = request.form.get('email', '').strip()
            phone = request.form.get('phone', '').strip()
            address = request.form.get('address', '').strip()
            current_password = request.form.get('current_password', '')
            new_password = request.form.get('new_password', '')
            confirm_new_password = request.form.get('confirm_new_password', '')
            
            try:
                if User.query.filter_by(email=email).first() and email != current_user.email:
                    flash('邮箱已被使用', 'danger')
                    return redirect(url_for('profile'))
            except SQLAlchemyError as e:
                logger.error(f"查询邮箱失败: {str(e)}")
                flash('操作失败，请稍后重试', 'danger')
                return redirect(url_for('profile'))
            
            if new_password:
                if not current_password:
                    flash('请输入当前密码以验证身份', 'danger')
                    return redirect(url_for('profile'))
                
                if not bcrypt.check_password_hash(current_user.password, current_password):
                    flash('当前密码错误', 'danger')
                    return redirect(url_for('profile'))
                
                if new_password != confirm_new_password:
                    flash('两次输入的新密码不一致', 'danger')
                    return redirect(url_for('profile'))
                
                if len(new_password) < 6:
                    flash('新密码至少需要6个字符', 'danger')
                    return redirect(url_for('profile'))
                
                current_user.password = bcrypt.generate_password_hash(new_password).decode('utf-8')
            
            current_user.email = email
            current_user.phone = phone
            current_user.address = address
            
            if safe_db_commit():
                flash('个人信息已更新', 'success')
            return redirect(url_for('profile'))
        
        return render_template('profile.html')
    
    @app.route('/bus-routes')
    def bus_routes():
        try:
            routes = BusRoute.query.all()
            return render_template('bus_routes.html', routes=routes)
        except SQLAlchemyError as e:
            logger.error(f"查询线路失败: {str(e)}")
            flash('加载线路列表失败', 'danger')
            return render_template('bus_routes.html', routes=[])
    
    @app.route('/bus-route/<int:route_id>')
    def route_detail(route_id):
        try:
            route = BusRoute.query.get_or_404(route_id)
            route_stops = RouteStop.query.filter_by(route_id=route_id).order_by(RouteStop.order).all()
            stops = [rs.stop for rs in route_stops]
            return render_template('route_detail.html', route=route, stops=stops)
        except SQLAlchemyError as e:
            logger.error(f"查询线路详情失败: {str(e)}")
            flash('加载线路详情失败', 'danger')
            return redirect(url_for('bus_routes'))
    
    @app.route('/search', methods=['GET', 'POST'])
    def search():
        results = []
        search_type = None
        query = None
        
        if request.method == 'POST':
            search_type = request.form.get('search_type')
            query = request.form.get('query', '').strip()
            
            try:
                if current_user.is_authenticated:
                    log = SearchLog(
                        user_id=current_user.id,
                        search_type=search_type,
                        query=query,
                        search_time=datetime.now()
                    )
                    safe_db_add(log)
                    safe_db_commit()
                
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
            except SQLAlchemyError as e:
                logger.error(f"搜索失败: {str(e)}")
                flash('搜索失败，请稍后重试', 'danger')
                results = []
        
        return render_template('search.html', results=results, search_type=search_type, query=query)
    
    @app.route('/admin')
    def admin_dashboard():
        if not session.get('admin_logged_in'):
            return redirect(url_for('admin_login'))
        
        try:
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
        except SQLAlchemyError as e:
            logger.error(f"加载仪表板失败: {str(e)}")
            flash('加载数据失败', 'danger')
            return render_template('admin_dashboard.html', 
                                 total_users=0, total_routes=0, 
                                 total_stops=0, total_searches=0,
                                 recent_searches=[])
    
    @app.route('/admin/routes')
    def admin_routes():
        if not session.get('admin_logged_in'):
            return redirect(url_for('admin_login'))
        
        try:
            routes = BusRoute.query.all()
            return render_template('admin_routes.html', routes=routes)
        except SQLAlchemyError as e:
            logger.error(f"查询线路失败: {str(e)}")
            flash('加载线路列表失败', 'danger')
            return render_template('admin_routes.html', routes=[])
    
    @app.route('/admin/routes/add', methods=['GET', 'POST'])
    def admin_add_route():
        if not session.get('admin_logged_in'):
            return redirect(url_for('admin_login'))
        
        if request.method == 'POST':
            route_name = request.form.get('route_name', '').strip()
            start_station = request.form.get('start_station', '').strip()
            end_station = request.form.get('end_station', '').strip()
            first_bus = request.form.get('first_bus')
            last_bus = request.form.get('last_bus')
            fare = request.form.get('fare')
            interval = request.form.get('interval')
            
            if not route_name or not start_station or not end_station:
                flash('线路名称、起点站、终点站不能为空', 'danger')
                return redirect(url_for('admin_add_route'))
            
            try:
                route = BusRoute(
                    route_name=route_name,
                    start_station=start_station,
                    end_station=end_station,
                    first_bus=first_bus if first_bus else None,
                    last_bus=last_bus if last_bus else None,
                    fare=float(fare) if fare else None,
                    interval=int(interval) if interval else None
                )
                
                if safe_db_add(route) and safe_db_commit():
                    flash('线路添加成功', 'success')
                    return redirect(url_for('admin_routes'))
            except ValueError as e:
                logger.error(f"数值转换错误: {str(e)}")
                flash('请输入有效的数值', 'danger')
            except Exception as e:
                logger.error(f"添加线路失败: {str(e)}")
                flash('添加失败，请稍后重试', 'danger')
            
            return redirect(url_for('admin_add_route'))
        
        return render_template('admin_route_form.html', route=None)
    
    @app.route('/admin/routes/edit/<int:route_id>', methods=['GET', 'POST'])
    def admin_edit_route(route_id):
        if not session.get('admin_logged_in'):
            return redirect(url_for('admin_login'))
        
        try:
            route = BusRoute.query.get_or_404(route_id)
        except SQLAlchemyError as e:
            logger.error(f"查询线路失败: {str(e)}")
            flash('线路不存在', 'danger')
            return redirect(url_for('admin_routes'))
        
        if request.method == 'POST':
            route_name = request.form.get('route_name', '').strip()
            start_station = request.form.get('start_station', '').strip()
            end_station = request.form.get('end_station', '').strip()
            
            if not route_name or not start_station or not end_station:
                flash('线路名称、起点站、终点站不能为空', 'danger')
                return redirect(url_for('admin_edit_route', route_id=route_id))
            
            try:
                route.route_name = route_name
                route.start_station = start_station
                route.end_station = end_station
                route.first_bus = request.form.get('first_bus') or None
                route.last_bus = request.form.get('last_bus') or None
                route.fare = float(request.form.get('fare')) if request.form.get('fare') else None
                route.interval = int(request.form.get('interval')) if request.form.get('interval') else None
                
                if safe_db_commit():
                    flash('线路更新成功', 'success')
                    return redirect(url_for('admin_routes'))
            except ValueError as e:
                logger.error(f"数值转换错误: {str(e)}")
                flash('请输入有效的数值', 'danger')
            except Exception as e:
                logger.error(f"更新线路失败: {str(e)}")
                flash('更新失败，请稍后重试', 'danger')
            
            return redirect(url_for('admin_edit_route', route_id=route_id))
        
        return render_template('admin_route_form.html', route=route)
    
    @app.route('/admin/routes/delete/<int:route_id>', methods=['POST'])
    def admin_delete_route(route_id):
        if not session.get('admin_logged_in'):
            return redirect(url_for('admin_login'))
        
        try:
            route = BusRoute.query.get_or_404(route_id)
            RouteStop.query.filter_by(route_id=route_id).delete()
            
            if safe_db_delete(route) and safe_db_commit():
                flash('线路已删除', 'success')
        except SQLAlchemyError as e:
            logger.error(f"删除线路失败: {str(e)}")
            flash('删除失败，请稍后重试', 'danger')
        
        return redirect(url_for('admin_routes'))
    
    @app.route('/admin/stops')
    def admin_stops():
        if not session.get('admin_logged_in'):
            return redirect(url_for('admin_login'))
        
        try:
            stops = BusStop.query.all()
            return render_template('admin_stops.html', stops=stops)
        except SQLAlchemyError as e:
            logger.error(f"查询站点失败: {str(e)}")
            flash('加载站点列表失败', 'danger')
            return render_template('admin_stops.html', stops=[])
    
    @app.route('/admin/stops/add', methods=['GET', 'POST'])
    def admin_add_stop():
        if not session.get('admin_logged_in'):
            return redirect(url_for('admin_login'))
        
        if request.method == 'POST':
            stop_name = request.form.get('stop_name', '').strip()
            location = request.form.get('location', '').strip()
            description = request.form.get('description', '').strip()
            
            if not stop_name:
                flash('站点名称不能为空', 'danger')
                return redirect(url_for('admin_add_stop'))
            
            try:
                if BusStop.query.filter_by(stop_name=stop_name).first():
                    flash('站点已存在', 'danger')
                    return redirect(url_for('admin_add_stop'))
            except SQLAlchemyError as e:
                logger.error(f"查询站点失败: {str(e)}")
                flash('操作失败，请稍后重试', 'danger')
                return redirect(url_for('admin_add_stop'))
            
            try:
                stop = BusStop(
                    stop_name=stop_name,
                    location=location if location else None,
                    description=description if description else None
                )
                
                if safe_db_add(stop) and safe_db_commit():
                    flash('站点添加成功', 'success')
                    return redirect(url_for('admin_stops'))
            except Exception as e:
                logger.error(f"添加站点失败: {str(e)}")
                flash('添加失败，请稍后重试', 'danger')
            
            return redirect(url_for('admin_add_stop'))
        
        return render_template('admin_stop_form.html', stop=None)
    
    @app.route('/admin/stops/edit/<int:stop_id>', methods=['GET', 'POST'])
    def admin_edit_stop(stop_id):
        if not session.get('admin_logged_in'):
            return redirect(url_for('admin_login'))
        
        try:
            stop = BusStop.query.get_or_404(stop_id)
        except SQLAlchemyError as e:
            logger.error(f"查询站点失败: {str(e)}")
            flash('站点不存在', 'danger')
            return redirect(url_for('admin_stops'))
        
        if request.method == 'POST':
            new_name = request.form.get('stop_name', '').strip()
            
            if not new_name:
                flash('站点名称不能为空', 'danger')
                return redirect(url_for('admin_edit_stop', stop_id=stop_id))
            
            try:
                if new_name != stop.stop_name and BusStop.query.filter_by(stop_name=new_name).first():
                    flash('站点名称已存在', 'danger')
                    return redirect(url_for('admin_edit_stop', stop_id=stop_id))
            except SQLAlchemyError as e:
                logger.error(f"查询站点失败: {str(e)}")
                flash('操作失败，请稍后重试', 'danger')
                return redirect(url_for('admin_edit_stop', stop_id=stop_id))
            
            try:
                stop.stop_name = new_name
                stop.location = request.form.get('location', '').strip() or None
                stop.description = request.form.get('description', '').strip() or None
                
                if safe_db_commit():
                    flash('站点更新成功', 'success')
                    return redirect(url_for('admin_stops'))
            except Exception as e:
                logger.error(f"更新站点失败: {str(e)}")
                flash('更新失败，请稍后重试', 'danger')
            
            return redirect(url_for('admin_edit_stop', stop_id=stop_id))
        
        return render_template('admin_stop_form.html', stop=stop)
    
    @app.route('/admin/stops/delete/<int:stop_id>', methods=['POST'])
    def admin_delete_stop(stop_id):
        if not session.get('admin_logged_in'):
            return redirect(url_for('admin_login'))
        
        try:
            stop = BusStop.query.get_or_404(stop_id)
            RouteStop.query.filter_by(stop_id=stop_id).delete()
            
            if safe_db_delete(stop) and safe_db_commit():
                flash('站点已删除', 'success')
        except SQLAlchemyError as e:
            logger.error(f"删除站点失败: {str(e)}")
            flash('删除失败，请稍后重试', 'danger')
        
        return redirect(url_for('admin_stops'))
    
    @app.route('/admin/route-stops/<int:route_id>')
    def admin_route_stops(route_id):
        if not session.get('admin_logged_in'):
            return redirect(url_for('admin_login'))
        
        try:
            route = BusRoute.query.get_or_404(route_id)
            route_stops = RouteStop.query.filter_by(route_id=route_id).order_by(RouteStop.order).all()
            assigned_stop_ids = [rs.stop_id for rs in route_stops]
            available_stops = BusStop.query.filter(~BusStop.id.in_(assigned_stop_ids)).all()
            
            return render_template('admin_route_stops.html', 
                                 route=route, 
                                 route_stops=route_stops,
                                 available_stops=available_stops)
        except SQLAlchemyError as e:
            logger.error(f"查询线路站点失败: {str(e)}")
            flash('加载数据失败', 'danger')
            return redirect(url_for('admin_routes'))
    
    @app.route('/admin/route-stops/add/<int:route_id>', methods=['POST'])
    def admin_add_route_stop(route_id):
        if not session.get('admin_logged_in'):
            return redirect(url_for('admin_login'))
        
        stop_id = request.form.get('stop_id')
        order = request.form.get('order')
        
        if not stop_id:
            flash('请选择站点', 'danger')
            return redirect(url_for('admin_route_stops', route_id=route_id))
        
        try:
            existing = RouteStop.query.filter_by(route_id=route_id, stop_id=stop_id).first()
            if existing:
                flash('该站点已在该线路中', 'danger')
                return redirect(url_for('admin_route_stops', route_id=route_id))
            
            route_stop = RouteStop(
                route_id=route_id,
                stop_id=int(stop_id),
                order=int(order) if order else 0
            )
            
            if safe_db_add(route_stop) and safe_db_commit():
                flash('站点已添加到线路', 'success')
        except ValueError as e:
            logger.error(f"数值转换错误: {str(e)}")
            flash('请输入有效的顺序值', 'danger')
        except SQLAlchemyError as e:
            logger.error(f"添加线路站点失败: {str(e)}")
            flash('添加失败，请稍后重试', 'danger')
        
        return redirect(url_for('admin_route_stops', route_id=route_id))
    
    @app.route('/admin/route-stops/remove/<int:route_id>/<int:stop_id>', methods=['POST'])
    def admin_remove_route_stop(route_id, stop_id):
        if not session.get('admin_logged_in'):
            return redirect(url_for('admin_login'))
        
        try:
            route_stop = RouteStop.query.filter_by(route_id=route_id, stop_id=stop_id).first()
            if route_stop:
                if safe_db_delete(route_stop) and safe_db_commit():
                    flash('站点已从线路中移除', 'success')
        except SQLAlchemyError as e:
            logger.error(f"移除线路站点失败: {str(e)}")
            flash('移除失败，请稍后重试', 'danger')
        
        return redirect(url_for('admin_route_stops', route_id=route_id))
    
    return app

def init_db(app):
    with app.app_context():
        db.create_all()
        
        admin = Admin.query.filter_by(username='admin').first()
        if not admin:
            default_password = 'admin123'
            hashed_password = bcrypt.generate_password_hash(default_password).decode('utf-8')
            admin = Admin(
                username='admin',
                password=hashed_password
            )
            db.session.add(admin)
            db.session.commit()
            print(f'管理员账户已创建，用户名: admin, 密码: {default_password}')
        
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
            
            print('示例数据已添加: 1路、2路、3路公交线')
        
        print('数据库初始化完成！')
        print('管理员账户: admin / admin123')

app = create_app()

if __name__ == '__main__':
    init_db(app)
    app.run(debug=True, port=5000)
