import re
import logging
import datetime
import uuid
import os
import io
from functools import wraps
from flask import Flask, render_template, request, jsonify, session, redirect, url_for, send_file
from flask_cors import CORS
from werkzeug.security import generate_password_hash, check_password_hash
import db
from config import SECRET_KEY, HOST, PORT, DEBUG

app = Flask(__name__)
app.secret_key = SECRET_KEY
CORS(app)

UPLOAD_FOLDER = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'static', 'uploads')
ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif', 'webp'}
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

logging.basicConfig(level=logging.INFO, format='%(asctime)s [%(levelname)s] %(message)s')
logger = logging.getLogger(__name__)

PHONE_RE = re.compile(r'^1[3-9]\d{9}$')
EMAIL_RE = re.compile(r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$')
ID_CARD_RE = re.compile(r'^\d{17}[\dXx]$')

def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            if request.is_json or request.headers.get('X-Requested-With') == 'XMLHttpRequest':
                return jsonify({'code': 401, 'msg': '请先登录'}), 401
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated_function

def admin_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            if request.is_json or request.headers.get('X-Requested-With') == 'XMLHttpRequest':
                return jsonify({'code': 401, 'msg': '请先登录'}), 401
            return redirect(url_for('login'))
        if session.get('role') != 'ADMIN':
            return jsonify({'code': 403, 'msg': '权限不足'}), 403
        return f(*args, **kwargs)
    return decorated_function

def safe_error(e):
    logger.error(f"Internal error: {str(e)}", exc_info=True)
    return jsonify({'code': 500, 'msg': '服务器内部错误，请稍后重试'})

# ============================================================
# 页面路由
# ============================================================
@app.route('/')
def index():
    return render_template('index.html')

@app.route('/login')
def login():
    return render_template('login.html')

@app.route('/register')
def register():
    return render_template('register.html')

@app.route('/routes')
def route_list():
    return render_template('routes.html')

@app.route('/routes/<int:route_id>')
def route_detail(route_id):
    return render_template('route_detail.html', route_id=route_id)

@app.route('/attractions')
def attraction_list():
    return render_template('attractions.html')

@app.route('/attractions/<int:attraction_id>')
def attraction_detail(attraction_id):
    return render_template('attraction_detail.html', attraction_id=attraction_id)

@app.route('/hotels')
def hotel_list():
    return render_template('hotels.html')

@app.route('/hotels/<int:hotel_id>')
def hotel_detail(hotel_id):
    return render_template('hotel_detail.html', hotel_id=hotel_id)

@app.route('/guides')
def guides_page():
    return render_template('guides.html')

@app.route('/guides/<int:guide_id>')
def guide_detail(guide_id):
    return render_template('guide_detail.html', guide_id=guide_id)

@app.route('/orders')
@login_required
def my_orders():
    return render_template('orders.html')

@app.route('/profile')
@login_required
def profile():
    return render_template('profile.html')

@app.route('/admin')
@admin_required
def admin_page():
    return render_template('admin.html')

# ============================================================
# API: 用户认证
# ============================================================
@app.route('/api/login', methods=['POST'])
def api_login():
    data = request.get_json()
    username = data.get('username', '').strip()
    password = data.get('password', '').strip()

    if not username or not password:
        return jsonify({'code': 400, 'msg': '用户名和密码不能为空'})

    user = db.execute_one(
        "SELECT USER_ID, USERNAME, REAL_NAME, ROLE, STATUS, PASSWORD FROM T_USERS WHERE USERNAME = :1",
        [username]
    )

    if not user:
        return jsonify({'code': 400, 'msg': '用户名或密码错误'})

    stored_pwd = user['password']
    pwd_valid = False
    if stored_pwd.startswith('pbkdf2:') or stored_pwd.startswith('sha256$') or stored_pwd.startswith('scrypt:'):
        pwd_valid = check_password_hash(stored_pwd, password)
    else:
        pwd_valid = (stored_pwd == password)
        if pwd_valid:
            try:
                hashed = generate_password_hash(password)
                db.execute_update("UPDATE T_USERS SET PASSWORD = :1 WHERE USER_ID = :2", [hashed, user['user_id']])
            except Exception:
                pass

    if not pwd_valid:
        return jsonify({'code': 400, 'msg': '用户名或密码错误'})

    if user['status'] == 0:
        return jsonify({'code': 400, 'msg': '账号已被禁用'})

    session['user_id'] = user['user_id']
    session['username'] = user['username']
    session['real_name'] = user['real_name']
    session['role'] = user['role']
    logger.info(f"User login: {username}")

    return jsonify({
        'code': 200,
        'msg': '登录成功',
        'data': {
            'user_id': user['user_id'],
            'username': user['username'],
            'real_name': user['real_name'],
            'role': user['role']
        }
    })

@app.route('/api/register', methods=['POST'])
def api_register():
    data = request.get_json()
    username = data.get('username', '').strip()
    password = data.get('password', '').strip()
    real_name = data.get('real_name', '').strip()
    phone = data.get('phone', '').strip()
    email = data.get('email', '').strip()

    if not username or not password:
        return jsonify({'code': 400, 'msg': '用户名和密码不能为空'})
    if len(username) < 2 or len(username) > 20:
        return jsonify({'code': 400, 'msg': '用户名长度应为2-20个字符'})
    if len(password) < 6:
        return jsonify({'code': 400, 'msg': '密码长度不能少于6位'})
    if phone and not PHONE_RE.match(phone):
        return jsonify({'code': 400, 'msg': '手机号格式不正确'})
    if email and not EMAIL_RE.match(email):
        return jsonify({'code': 400, 'msg': '邮箱格式不正确'})

    existing = db.execute_one("SELECT USER_ID FROM T_USERS WHERE USERNAME = :1", [username])
    if existing:
        return jsonify({'code': 400, 'msg': '用户名已存在'})

    try:
        hashed = generate_password_hash(password)
        db.execute_insert(
            "INSERT INTO T_USERS (USERNAME, PASSWORD, REAL_NAME, PHONE, EMAIL, ROLE, STATUS) VALUES (:1, :2, :3, :4, :5, 'CUSTOMER', 1)",
            [username, hashed, real_name, phone, email]
        )
        logger.info(f"User registered: {username}")
        return jsonify({'code': 200, 'msg': '注册成功'})
    except Exception as e:
        return safe_error(e)

@app.route('/api/logout', methods=['POST'])
def api_logout():
    session.clear()
    return jsonify({'code': 200, 'msg': '已退出登录'})

@app.route('/api/user/info', methods=['GET'])
@login_required
def api_user_info():
    user = db.execute_one(
        "SELECT USER_ID, USERNAME, REAL_NAME, GENDER, PHONE, EMAIL, ID_CARD, ADDRESS, ROLE FROM T_USERS WHERE USER_ID = :1",
        [session['user_id']]
    )
    if user:
        return jsonify({'code': 200, 'data': user})
    return jsonify({'code': 404, 'msg': '用户不存在'})

@app.route('/api/user/update', methods=['PUT'])
@login_required
def api_user_update():
    data = request.get_json()
    real_name = data.get('real_name', '').strip()
    phone = data.get('phone', '').strip()
    email = data.get('email', '').strip()
    id_card = data.get('id_card', '').strip()
    address = data.get('address', '').strip()
    gender = data.get('gender', '').strip()

    if phone and not PHONE_RE.match(phone):
        return jsonify({'code': 400, 'msg': '手机号格式不正确'})
    if email and not EMAIL_RE.match(email):
        return jsonify({'code': 400, 'msg': '邮箱格式不正确'})
    if id_card and not ID_CARD_RE.match(id_card):
        return jsonify({'code': 400, 'msg': '身份证号格式不正确'})

    try:
        db.execute_update(
            "UPDATE T_USERS SET REAL_NAME = :1, GENDER = :2, PHONE = :3, EMAIL = :4, ID_CARD = :5, ADDRESS = :6 WHERE USER_ID = :7",
            [real_name, gender, phone, email, id_card, address, session['user_id']]
        )
        session['real_name'] = real_name
        return jsonify({'code': 200, 'msg': '更新成功'})
    except Exception as e:
        return safe_error(e)

@app.route('/api/user/change-password', methods=['POST'])
@login_required
def api_change_password():
    data = request.get_json()
    old_password = data.get('old_password', '').strip()
    new_password = data.get('new_password', '').strip()

    if not old_password or not new_password:
        return jsonify({'code': 400, 'msg': '请填写旧密码和新密码'})
    if len(new_password) < 6:
        return jsonify({'code': 400, 'msg': '新密码长度不能少于6位'})

    user = db.execute_one("SELECT PASSWORD FROM T_USERS WHERE USER_ID = :1", [session['user_id']])
    if not user or not check_password_hash(user['password'], old_password):
        return jsonify({'code': 400, 'msg': '旧密码不正确'})

    try:
        hashed = generate_password_hash(new_password)
        db.execute_update("UPDATE T_USERS SET PASSWORD = :1 WHERE USER_ID = :2", [hashed, session['user_id']])
        logger.info(f"Password changed for user: {session['username']}")
        return jsonify({'code': 200, 'msg': '密码修改成功'})
    except Exception as e:
        return safe_error(e)

# ============================================================
# API: 旅游线路
# ============================================================
@app.route('/api/routes', methods=['GET'])
def api_routes():
    category = request.args.get('category', '')
    departure = request.args.get('departure', '')
    keyword = request.args.get('keyword', '')
    page = max(1, int(request.args.get('page', 1)))
    page_size = min(50, max(1, int(request.args.get('page_size', 9))))

    where_clauses = ["r.STATUS = 1"]
    params = []
    param_idx = 1

    if category:
        where_clauses.append(f"r.CATEGORY = :{param_idx}")
        params.append(category)
        param_idx += 1

    if departure:
        where_clauses.append(f"r.DEPARTURE_CITY = :{param_idx}")
        params.append(departure)
        param_idx += 1

    if keyword:
        where_clauses.append(f"(r.ROUTE_NAME LIKE :{param_idx} OR r.DESTINATION LIKE :{param_idx})")
        params.append(f'%{keyword}%')
        param_idx += 1

    where_sql = ' AND '.join(where_clauses)

    count_sql = f"SELECT COUNT(*) AS TOTAL FROM T_ROUTES r WHERE {where_sql}"
    total_result = db.execute_one(count_sql, params)
    total = total_result['total'] if total_result else 0

    offset = (page - 1) * page_size
    data_sql = f"""
        SELECT * FROM (
            SELECT a.*, ROWNUM RN FROM (
                SELECT r.ROUTE_ID, r.ROUTE_NAME, r.CATEGORY, r.DEPARTURE_CITY, r.DESTINATION,
                       r.DAYS, r.PRICE, r.DISCOUNT_PRICE, r.DESCRIPTION, r.IMAGE_URL, r.STATUS,
                       (SELECT ROUND(AVG(rv.RATING), 1) FROM T_REVIEWS rv WHERE rv.ROUTE_ID = r.ROUTE_ID AND rv.STATUS = 1) AS AVG_RATING,
                       (SELECT COUNT(*) FROM T_REVIEWS rv WHERE rv.ROUTE_ID = r.ROUTE_ID AND rv.STATUS = 1) AS REVIEW_COUNT
                FROM T_ROUTES r
                WHERE {where_sql}
                ORDER BY r.CREATE_TIME DESC
            ) a WHERE ROWNUM <= :{param_idx}
        ) WHERE RN > :{param_idx + 1}
    """
    params.extend([offset + page_size, offset])

    routes = db.execute_query(data_sql, params)

    return jsonify({
        'code': 200,
        'data': {
            'list': routes,
            'total': total,
            'page': page,
            'page_size': page_size,
            'total_pages': (total + page_size - 1) // page_size
        }
    })

@app.route('/api/routes/<int:route_id>', methods=['GET'])
def api_route_detail(route_id):
    route = db.execute_one(
        """SELECT r.*,
                  (SELECT ROUND(AVG(rv.RATING), 1) FROM T_REVIEWS rv WHERE rv.ROUTE_ID = r.ROUTE_ID AND rv.STATUS = 1) AS AVG_RATING,
                  (SELECT COUNT(*) FROM T_REVIEWS rv WHERE rv.ROUTE_ID = r.ROUTE_ID AND rv.STATUS = 1) AS REVIEW_COUNT
           FROM T_ROUTES r WHERE r.ROUTE_ID = :1""",
        [route_id]
    )
    if not route:
        return jsonify({'code': 404, 'msg': '线路不存在'})

    attractions = db.execute_query(
        """SELECT a.ATTRACTION_ID, a.ATTRACTION_NAME, a.CITY, a.CATEGORY, a.TICKET_PRICE, a.RATING, a.IMAGE_URL,
                  ra.DAY_NUMBER, ra.VISIT_ORDER, ra.VISIT_DURATION
           FROM T_ROUTE_ATTRACTIONS ra
           JOIN T_ATTRACTIONS a ON ra.ATTRACTION_ID = a.ATTRACTION_ID
           WHERE ra.ROUTE_ID = :1
           ORDER BY ra.DAY_NUMBER, ra.VISIT_ORDER""",
        [route_id]
    )

    hotels = db.execute_query(
        """SELECT h.HOTEL_ID, h.HOTEL_NAME, h.CITY, h.STAR_LEVEL, h.RATING, h.IMAGE_URL,
                  rt.ROOM_NAME, rt.PRICE AS ROOM_PRICE,
                  rh.DAY_NUMBER, rh.NIGHTS
           FROM T_ROUTE_HOTELS rh
           JOIN T_HOTELS h ON rh.HOTEL_ID = h.HOTEL_ID
           LEFT JOIN T_ROOM_TYPES rt ON rh.ROOM_TYPE_ID = rt.ROOM_TYPE_ID
           WHERE rh.ROUTE_ID = :1
           ORDER BY rh.DAY_NUMBER""",
        [route_id]
    )

    groups = db.execute_query(
        """SELECT tg.GROUP_ID, tg.DEPARTURE_DATE, tg.RETURN_DATE, tg.CURRENT_PEOPLE, tg.MAX_PEOPLE,
                  tg.GUIDE_NAME, tg.GUIDE_PHONE, tg.STATUS, tg.GUIDE_ID,
                  g.GUIDE_NAME AS GUIDE_FULL_NAME, g.AVATAR_URL AS GUIDE_AVATAR, g.EXPERIENCE AS GUIDE_EXPERIENCE,
                  g.SPECIALTY AS GUIDE_SPECIALTY, g.RATING AS GUIDE_RATING
           FROM T_TOUR_GROUPS tg
           LEFT JOIN T_GUIDES g ON tg.GUIDE_ID = g.GUIDE_ID
           WHERE tg.ROUTE_ID = :1 AND tg.STATUS = 'RECRUITING'
           ORDER BY tg.DEPARTURE_DATE""",
        [route_id]
    )

    reviews = db.execute_query(
        """SELECT rv.REVIEW_ID, rv.RATING, rv.CONTENT, rv.CREATE_TIME, rv.IMAGES,
                  rv.SCORE_SCENERY, rv.SCORE_SERVICE, rv.SCORE_TRANSPORT, rv.SCORE_ACCOMMODATION, rv.SCORE_FOOD,
                  u.USERNAME, u.REAL_NAME
           FROM T_REVIEWS rv
           JOIN T_USERS u ON rv.USER_ID = u.USER_ID
           WHERE rv.ROUTE_ID = :1 AND rv.STATUS = 1
           ORDER BY rv.CREATE_TIME DESC""",
        [route_id]
    )

    route['attractions'] = attractions
    route['hotels'] = hotels
    route['groups'] = groups
    route['reviews'] = reviews

    return jsonify({'code': 200, 'data': route})

@app.route('/api/routes/categories', methods=['GET'])
def api_route_categories():
    categories = db.execute_query(
        "SELECT DISTINCT CATEGORY FROM T_ROUTES WHERE STATUS = 1 AND CATEGORY IS NOT NULL ORDER BY CATEGORY"
    )
    return jsonify({'code': 200, 'data': [c['category'] for c in categories]})

@app.route('/api/routes/departures', methods=['GET'])
def api_route_departures():
    cities = db.execute_query(
        "SELECT DISTINCT DEPARTURE_CITY FROM T_ROUTES WHERE STATUS = 1 ORDER BY DEPARTURE_CITY"
    )
    return jsonify({'code': 200, 'data': [c['departure_city'] for c in cities]})

# ============================================================
# API: 景点
# ============================================================
@app.route('/api/attractions', methods=['GET'])
def api_attractions():
    city = request.args.get('city', '')
    category = request.args.get('category', '')
    keyword = request.args.get('keyword', '')
    page = max(1, int(request.args.get('page', 1)))
    page_size = min(50, max(1, int(request.args.get('page_size', 12))))

    where_clauses = ["STATUS = 1"]
    params = []
    param_idx = 1

    if city:
        where_clauses.append(f"CITY = :{param_idx}")
        params.append(city)
        param_idx += 1

    if category:
        where_clauses.append(f"CATEGORY = :{param_idx}")
        params.append(category)
        param_idx += 1

    if keyword:
        where_clauses.append(f"(ATTRACTION_NAME LIKE :{param_idx} OR CITY LIKE :{param_idx})")
        params.append(f'%{keyword}%')
        param_idx += 1

    where_sql = ' AND '.join(where_clauses)

    count_sql = f"SELECT COUNT(*) AS TOTAL FROM T_ATTRACTIONS WHERE {where_sql}"
    total_result = db.execute_one(count_sql, params)
    total = total_result['total'] if total_result else 0

    offset = (page - 1) * page_size
    data_sql = f"""
        SELECT * FROM (
            SELECT a.*, ROWNUM RN FROM (
                SELECT * FROM T_ATTRACTIONS WHERE {where_sql} ORDER BY RATING DESC
            ) a WHERE ROWNUM <= :{param_idx}
        ) WHERE RN > :{param_idx + 1}
    """
    params.extend([offset + page_size, offset])

    attractions = db.execute_query(data_sql, params)

    return jsonify({
        'code': 200,
        'data': {
            'list': attractions,
            'total': total,
            'page': page,
            'page_size': page_size,
            'total_pages': (total + page_size - 1) // page_size
        }
    })

@app.route('/api/attractions/cities', methods=['GET'])
def api_attraction_cities():
    cities = db.execute_query(
        "SELECT DISTINCT CITY FROM T_ATTRACTIONS WHERE STATUS = 1 ORDER BY CITY"
    )
    return jsonify({'code': 200, 'data': [c['city'] for c in cities]})

@app.route('/api/attractions/<int:attraction_id>', methods=['GET'])
def api_attraction_detail(attraction_id):
    attraction = db.execute_one(
        """SELECT a.*,
                  (SELECT COUNT(*) FROM T_ROUTE_ATTRACTIONS ra WHERE ra.ATTRACTION_ID = a.ATTRACTION_ID) AS ROUTE_COUNT
           FROM T_ATTRACTIONS a WHERE a.ATTRACTION_ID = :1""",
        [attraction_id]
    )
    if not attraction:
        return jsonify({'code': 404, 'msg': '景点不存在'})

    related_routes = db.execute_query(
        """SELECT r.ROUTE_ID, r.ROUTE_NAME, r.DESTINATION, r.DAYS, r.PRICE, r.DISCOUNT_PRICE, r.IMAGE_URL
           FROM T_ROUTE_ATTRACTIONS ra
           JOIN T_ROUTES r ON ra.ROUTE_ID = r.ROUTE_ID
           WHERE ra.ATTRACTION_ID = :1 AND r.STATUS = 1
           ORDER BY r.CREATE_TIME DESC""",
        [attraction_id]
    )
    attraction['related_routes'] = related_routes

    return jsonify({'code': 200, 'data': attraction})

@app.route('/api/attractions/categories', methods=['GET'])
def api_attraction_categories():
    categories = db.execute_query(
        "SELECT DISTINCT CATEGORY FROM T_ATTRACTIONS WHERE STATUS = 1 AND CATEGORY IS NOT NULL ORDER BY CATEGORY"
    )
    return jsonify({'code': 200, 'data': [c['category'] for c in categories]})

# ============================================================
# API: 酒店
# ============================================================
@app.route('/api/hotels', methods=['GET'])
def api_hotels():
    city = request.args.get('city', '')
    star = request.args.get('star', '')
    keyword = request.args.get('keyword', '')
    page = max(1, int(request.args.get('page', 1)))
    page_size = min(50, max(1, int(request.args.get('page_size', 9))))

    where_clauses = ["h.STATUS = 1"]
    params = []
    param_idx = 1

    if city:
        where_clauses.append(f"h.CITY = :{param_idx}")
        params.append(city)
        param_idx += 1

    if star:
        where_clauses.append(f"h.STAR_LEVEL = :{param_idx}")
        params.append(int(star))
        param_idx += 1

    if keyword:
        where_clauses.append(f"(h.HOTEL_NAME LIKE :{param_idx} OR h.CITY LIKE :{param_idx})")
        params.append(f'%{keyword}%')
        param_idx += 1

    where_sql = ' AND '.join(where_clauses)

    count_sql = f"SELECT COUNT(*) AS TOTAL FROM T_HOTELS h WHERE {where_sql}"
    total_result = db.execute_one(count_sql, params)
    total = total_result['total'] if total_result else 0

    offset = (page - 1) * page_size
    data_sql = f"""
        SELECT * FROM (
            SELECT a.*, ROWNUM RN FROM (
                SELECT h.HOTEL_ID, h.HOTEL_NAME, h.CITY, h.ADDRESS, h.STAR_LEVEL,
                       h.PHONE, h.DESCRIPTION, h.RATING, h.IMAGE_URL,
                       (SELECT MIN(rt.PRICE) FROM T_ROOM_TYPES rt WHERE rt.HOTEL_ID = h.HOTEL_ID AND rt.STATUS = 1) AS MIN_PRICE,
                       (SELECT COUNT(*) FROM T_ROOM_TYPES rt WHERE rt.HOTEL_ID = h.HOTEL_ID AND rt.STATUS = 1) AS ROOM_TYPE_COUNT
                FROM T_HOTELS h
                WHERE {where_sql}
                ORDER BY h.RATING DESC
            ) a WHERE ROWNUM <= :{param_idx}
        ) WHERE RN > :{param_idx + 1}
    """
    params.extend([offset + page_size, offset])

    hotels = db.execute_query(data_sql, params)

    return jsonify({
        'code': 200,
        'data': {
            'list': hotels,
            'total': total,
            'page': page,
            'page_size': page_size,
            'total_pages': (total + page_size - 1) // page_size
        }
    })

@app.route('/api/hotels/<int:hotel_id>', methods=['GET'])
def api_hotel_detail(hotel_id):
    hotel = db.execute_one(
        """SELECT h.*,
                  (SELECT MIN(rt.PRICE) FROM T_ROOM_TYPES rt WHERE rt.HOTEL_ID = h.HOTEL_ID AND rt.STATUS = 1) AS MIN_PRICE
           FROM T_HOTELS h WHERE h.HOTEL_ID = :1""",
        [hotel_id]
    )
    if not hotel:
        return jsonify({'code': 404, 'msg': '酒店不存在'})

    rooms = db.execute_query(
        "SELECT * FROM T_ROOM_TYPES WHERE HOTEL_ID = :1 AND STATUS = 1 ORDER BY PRICE",
        [hotel_id]
    )
    hotel['rooms'] = rooms

    return jsonify({'code': 200, 'data': hotel})

@app.route('/api/hotels/cities', methods=['GET'])
def api_hotel_cities():
    cities = db.execute_query(
        "SELECT DISTINCT CITY FROM T_HOTELS WHERE STATUS = 1 ORDER BY CITY"
    )
    return jsonify({'code': 200, 'data': [c['city'] for c in cities]})

# ============================================================
# API: 导游
# ============================================================
@app.route('/api/guides', methods=['GET'])
def api_guides():
    page = request.args.get('page', 1, type=int)
    page_size = request.args.get('page_size', 12, type=int)
    keyword = request.args.get('keyword', '').strip()

    where = "WHERE STATUS = 1"
    params = []
    if keyword:
        where += " AND (GUIDE_NAME LIKE :1 OR SPECIALTY LIKE :1 OR LANGUAGE LIKE :1)"
        params.append(f'%{keyword}%')

    total = db.execute_one(f"SELECT COUNT(*) AS CNT FROM T_GUIDES {where}", params)['cnt']

    guides = db.execute_query(
        f"""SELECT * FROM (
            SELECT a.*, ROWNUM RN FROM (
                SELECT GUIDE_ID, GUIDE_NAME, GENDER, PHONE, AVATAR_URL, SPECIALTY,
                       INTRODUCTION, EXPERIENCE, LANGUAGE, RATING, TOTAL_GROUPS
                FROM T_GUIDES {where}
                ORDER BY RATING DESC, TOTAL_GROUPS DESC
            ) a WHERE ROWNUM <= :1
        ) WHERE RN > :2""",
        params + [page * page_size, (page - 1) * page_size]
    )

    return jsonify({
        'code': 200,
        'data': {
            'list': guides,
            'total': total,
            'page': page,
            'page_size': page_size,
            'total_pages': (total + page_size - 1) // page_size
        }
    })

@app.route('/api/guides/<int:guide_id>', methods=['GET'])
def api_guide_detail(guide_id):
    guide = db.execute_one(
        """SELECT GUIDE_ID, GUIDE_NAME, GENDER, PHONE, AVATAR_URL, CERT_NO,
                  SPECIALTY, INTRODUCTION, EXPERIENCE, LANGUAGE, RATING, TOTAL_GROUPS, STATUS
           FROM T_GUIDES WHERE GUIDE_ID = :1""",
        [guide_id]
    )
    if not guide:
        return jsonify({'code': 404, 'msg': '导游不存在'})

    recent_groups = db.execute_query(
        """SELECT tg.GROUP_ID, tg.DEPARTURE_DATE, tg.RETURN_DATE, tg.CURRENT_PEOPLE, tg.MAX_PEOPLE,
                  r.ROUTE_NAME, r.DESTINATION, r.DAYS, r.IMAGE_URL
           FROM T_TOUR_GROUPS tg
           JOIN T_ROUTES r ON tg.ROUTE_ID = r.ROUTE_ID
           WHERE tg.GUIDE_ID = :1 AND tg.STATUS IN ('RECRUITING', 'FULL')
           ORDER BY tg.DEPARTURE_DATE""",
        [guide_id]
    )
    guide['recent_groups'] = recent_groups

    return jsonify({'code': 200, 'data': guide})

@app.route('/api/guides/<int:guide_id>/scores', methods=['GET'])
def api_guide_scores(guide_id):
    scores = db.execute_one(
        """SELECT ROUND(AVG(rv.SCORE_SCENERY), 1) AS AVG_SCENERY,
                  ROUND(AVG(rv.SCORE_SERVICE), 1) AS AVG_SERVICE,
                  ROUND(AVG(rv.SCORE_TRANSPORT), 1) AS AVG_TRANSPORT,
                  ROUND(AVG(rv.SCORE_ACCOMMODATION), 1) AS AVG_ACCOMMODATION,
                  ROUND(AVG(rv.SCORE_FOOD), 1) AS AVG_FOOD,
                  COUNT(*) AS REVIEW_COUNT
           FROM T_REVIEWS rv
           JOIN T_TOUR_GROUPS tg ON rv.ROUTE_ID = tg.ROUTE_ID
           WHERE tg.GUIDE_ID = :1 AND rv.STATUS = 1""",
        [guide_id]
    )
    return jsonify({'code': 200, 'data': scores})

@app.route('/api/routes/<int:route_id>/scores', methods=['GET'])
def api_route_scores(route_id):
    scores = db.execute_one(
        """SELECT ROUND(AVG(SCORE_SCENERY), 1) AS AVG_SCENERY,
                  ROUND(AVG(SCORE_SERVICE), 1) AS AVG_SERVICE,
                  ROUND(AVG(SCORE_TRANSPORT), 1) AS AVG_TRANSPORT,
                  ROUND(AVG(SCORE_ACCOMMODATION), 1) AS AVG_ACCOMMODATION,
                  ROUND(AVG(SCORE_FOOD), 1) AS AVG_FOOD,
                  COUNT(*) AS REVIEW_COUNT
           FROM T_REVIEWS
           WHERE ROUTE_ID = :1 AND STATUS = 1""",
        [route_id]
    )
    return jsonify({'code': 200, 'data': scores})

# ============================================================
# API: 订单
# ============================================================
@app.route('/api/orders', methods=['GET'])
@login_required
def api_orders():
    status = request.args.get('status', '')
    page = max(1, int(request.args.get('page', 1)))
    page_size = min(50, max(1, int(request.args.get('page_size', 10))))

    where_clauses = ["o.USER_ID = :1"]
    params = [session['user_id']]
    param_idx = 2

    if status:
        where_clauses.append(f"o.ORDER_STATUS = :{param_idx}")
        params.append(status)
        param_idx += 1

    where_sql = ' AND '.join(where_clauses)

    count_sql = f"SELECT COUNT(*) AS TOTAL FROM T_ORDERS o WHERE {where_sql}"
    total_result = db.execute_one(count_sql, params)
    total = total_result['total'] if total_result else 0

    offset = (page - 1) * page_size
    data_sql = f"""
        SELECT * FROM (
            SELECT a.*, ROWNUM RN FROM (
                SELECT o.ORDER_ID, o.ORDER_NO, o.PEOPLE_COUNT, o.TOTAL_AMOUNT,
                       o.CONTACT_NAME, o.CONTACT_PHONE, o.ORDER_STATUS, o.PAY_METHOD,
                       o.CREATE_TIME, o.PAY_TIME, o.REMARK,
                       r.ROUTE_ID, r.ROUTE_NAME, r.DESTINATION, r.DAYS, r.IMAGE_URL,
                       tg.DEPARTURE_DATE, tg.RETURN_DATE
                FROM T_ORDERS o
                JOIN T_TOUR_GROUPS tg ON o.GROUP_ID = tg.GROUP_ID
                JOIN T_ROUTES r ON tg.ROUTE_ID = r.ROUTE_ID
                WHERE {where_sql}
                ORDER BY o.CREATE_TIME DESC
            ) a WHERE ROWNUM <= :{param_idx}
        ) WHERE RN > :{param_idx + 1}
    """
    params.extend([offset + page_size, offset])

    orders = db.execute_query(data_sql, params)

    return jsonify({
        'code': 200,
        'data': {
            'list': orders,
            'total': total,
            'page': page,
            'page_size': page_size,
            'total_pages': (total + page_size - 1) // page_size
        }
    })

@app.route('/api/orders/<int:order_id>', methods=['GET'])
@login_required
def api_order_detail(order_id):
    order = db.execute_one(
        """SELECT o.*, r.ROUTE_NAME, r.DESTINATION, r.DAYS, r.IMAGE_URL, r.ROUTE_ID,
                  tg.DEPARTURE_DATE, tg.RETURN_DATE, tg.GUIDE_NAME, tg.GUIDE_PHONE
           FROM T_ORDERS o
           JOIN T_TOUR_GROUPS tg ON o.GROUP_ID = tg.GROUP_ID
           JOIN T_ROUTES r ON tg.ROUTE_ID = r.ROUTE_ID
           WHERE o.ORDER_ID = :1 AND o.USER_ID = :2""",
        [order_id, session['user_id']]
    )
    if not order:
        return jsonify({'code': 404, 'msg': '订单不存在'})

    tourists = db.execute_query(
        "SELECT * FROM T_ORDER_TOURISTS WHERE ORDER_ID = :1",
        [order_id]
    )
    order['tourists'] = tourists

    return jsonify({'code': 200, 'data': order})

@app.route('/api/orders', methods=['POST'])
@login_required
def api_create_order():
    data = request.get_json()
    group_id = data.get('group_id')
    people_count = data.get('people_count', 1)
    contact_name = data.get('contact_name', '').strip()
    contact_phone = data.get('contact_phone', '').strip()
    contact_id_card = data.get('contact_id_card', '').strip()
    remark = data.get('remark', '').strip()

    if not group_id or not contact_name or not contact_phone:
        return jsonify({'code': 400, 'msg': '请填写完整信息'})

    try:
        people_count = int(people_count)
    except (ValueError, TypeError):
        return jsonify({'code': 400, 'msg': '人数格式不正确'})

    if people_count < 1 or people_count > 20:
        return jsonify({'code': 400, 'msg': '出行人数应在1-20人之间'})

    if not PHONE_RE.match(contact_phone):
        return jsonify({'code': 400, 'msg': '联系电话格式不正确'})

    try:
        group = db.execute_one(
            "SELECT * FROM T_TOUR_GROUPS WHERE GROUP_ID = :1 AND STATUS = 'RECRUITING'",
            [group_id]
        )
        if not group:
            return jsonify({'code': 400, 'msg': '该团次不可预订'})

        if group['current_people'] + people_count > group['max_people']:
            return jsonify({'code': 400, 'msg': '名额不足'})

        route = db.execute_one(
            "SELECT PRICE, DISCOUNT_PRICE FROM T_ROUTES WHERE ROUTE_ID = :1",
            [group['route_id']]
        )

        price = route['discount_price'] if route['discount_price'] else route['price']
        total_amount = price * people_count

        order_no = 'ORD' + datetime.datetime.now().strftime('%Y%m%d%H%M%S') + uuid.uuid4().hex[:6].upper()

        db.execute_transaction([
            ("INSERT INTO T_ORDERS (ORDER_NO, USER_ID, GROUP_ID, PEOPLE_COUNT, TOTAL_AMOUNT, CONTACT_NAME, CONTACT_PHONE, CONTACT_ID_CARD, REMARK, ORDER_STATUS) VALUES (:1, :2, :3, :4, :5, :6, :7, :8, :9, 'PENDING')",
             [order_no, session['user_id'], group_id, people_count, total_amount, contact_name, contact_phone, contact_id_card, remark]),
            ("UPDATE T_TOUR_GROUPS SET CURRENT_PEOPLE = CURRENT_PEOPLE + :1 WHERE GROUP_ID = :2",
             [people_count, group_id]),
        ])

        if group['current_people'] + people_count >= group['max_people']:
            try:
                db.execute_update("UPDATE T_TOUR_GROUPS SET STATUS = 'FULL' WHERE GROUP_ID = :1", [group_id])
            except Exception:
                pass

        logger.info(f"Order created: {order_no} by user {session['username']}")
        return jsonify({'code': 200, 'msg': '下单成功', 'data': {'order_no': order_no}})
    except Exception as e:
        return safe_error(e)

@app.route('/api/orders/<int:order_id>/pay', methods=['POST'])
@login_required
def api_pay_order(order_id):
    data = request.get_json()
    pay_method = data.get('pay_method', 'ALIPAY')

    if pay_method not in ('ALIPAY', 'WECHAT', 'BANK'):
        return jsonify({'code': 400, 'msg': '支付方式不正确'})

    try:
        order = db.execute_one(
            "SELECT ORDER_STATUS FROM T_ORDERS WHERE ORDER_ID = :1 AND USER_ID = :2",
            [order_id, session['user_id']]
        )
        if not order:
            return jsonify({'code': 404, 'msg': '订单不存在'})
        if order['order_status'] != 'PENDING':
            return jsonify({'code': 400, 'msg': '订单状态不允许支付'})

        db.execute_update(
            "UPDATE T_ORDERS SET ORDER_STATUS = 'PAID', PAY_TIME = SYSTIMESTAMP, PAY_METHOD = :1 WHERE ORDER_ID = :2",
            [pay_method, order_id]
        )
        logger.info(f"Order paid: {order_id}")
        return jsonify({'code': 200, 'msg': '支付成功'})
    except Exception as e:
        return safe_error(e)

@app.route('/api/orders/<int:order_id>/cancel', methods=['POST'])
@login_required
def api_cancel_order(order_id):
    try:
        order = db.execute_one(
            "SELECT ORDER_ID, ORDER_STATUS, GROUP_ID, PEOPLE_COUNT FROM T_ORDERS WHERE ORDER_ID = :1 AND USER_ID = :2",
            [order_id, session['user_id']]
        )
        if not order:
            return jsonify({'code': 404, 'msg': '订单不存在'})
        if order['order_status'] in ('CANCELLED', 'COMPLETED', 'REFUNDED'):
            return jsonify({'code': 400, 'msg': '订单状态不允许取消'})

        db.execute_transaction([
            ("UPDATE T_ORDERS SET ORDER_STATUS = 'CANCELLED' WHERE ORDER_ID = :1", [order_id]),
            ("UPDATE T_TOUR_GROUPS SET CURRENT_PEOPLE = GREATEST(CURRENT_PEOPLE - :1, 0) WHERE GROUP_ID = :2",
             [order['people_count'], order['group_id']]),
        ])
        logger.info(f"Order cancelled: {order_id}")
        return jsonify({'code': 200, 'msg': '取消成功'})
    except Exception as e:
        return safe_error(e)

@app.route('/api/orders/<int:order_id>/refund', methods=['POST'])
@login_required
def api_refund_order(order_id):
    try:
        order = db.execute_one(
            "SELECT ORDER_ID, ORDER_STATUS, GROUP_ID, PEOPLE_COUNT FROM T_ORDERS WHERE ORDER_ID = :1 AND USER_ID = :2",
            [order_id, session['user_id']]
        )
        if not order:
            return jsonify({'code': 404, 'msg': '订单不存在'})
        if order['order_status'] not in ('PAID', 'CONFIRMED'):
            return jsonify({'code': 400, 'msg': '该订单状态不支持退款'})

        db.execute_transaction([
            ("UPDATE T_ORDERS SET ORDER_STATUS = 'REFUNDED' WHERE ORDER_ID = :1", [order_id]),
            ("UPDATE T_TOUR_GROUPS SET CURRENT_PEOPLE = GREATEST(CURRENT_PEOPLE - :1, 0) WHERE GROUP_ID = :2",
             [order['people_count'], order['group_id']]),
        ])
        logger.info(f"Order refunded: {order_id}")
        return jsonify({'code': 200, 'msg': '退款申请已提交'})
    except Exception as e:
        return safe_error(e)

# ============================================================
# API: 评价
# ============================================================
@app.route('/api/reviews', methods=['POST'])
@login_required
def api_create_review():
    data = request.get_json()
    order_id = data.get('order_id')
    route_id = data.get('route_id')
    rating = data.get('rating', 5)
    content = data.get('content', '').strip()
    images = data.get('images', '').strip()
    score_scenery = data.get('score_scenery', 5.0)
    score_service = data.get('score_service', 5.0)
    score_transport = data.get('score_transport', 5.0)
    score_accommodation = data.get('score_accommodation', 5.0)
    score_food = data.get('score_food', 5.0)

    if not order_id or not route_id:
        return jsonify({'code': 400, 'msg': '参数错误'})

    try:
        rating = int(rating)
        if rating < 1 or rating > 5:
            return jsonify({'code': 400, 'msg': '评分应在1-5之间'})
    except (ValueError, TypeError):
        return jsonify({'code': 400, 'msg': '评分格式不正确'})

    if not content:
        return jsonify({'code': 400, 'msg': '请填写评价内容'})
    if len(content) > 500:
        return jsonify({'code': 400, 'msg': '评价内容不能超过500字'})

    try:
        order = db.execute_one(
            "SELECT ORDER_STATUS FROM T_ORDERS WHERE ORDER_ID = :1 AND USER_ID = :2",
            [order_id, session['user_id']]
        )
        if not order or order['order_status'] not in ('PAID', 'CONFIRMED', 'COMPLETED'):
            return jsonify({'code': 400, 'msg': '只能评价已完成的订单'})

        existing = db.execute_one(
            "SELECT REVIEW_ID FROM T_REVIEWS WHERE ORDER_ID = :1",
            [order_id]
        )
        if existing:
            return jsonify({'code': 400, 'msg': '该订单已评价'})

        db.execute_insert(
            "INSERT INTO T_REVIEWS (ORDER_ID, USER_ID, ROUTE_ID, RATING, CONTENT, IMAGES, SCORE_SCENERY, SCORE_SERVICE, SCORE_TRANSPORT, SCORE_ACCOMMODATION, SCORE_FOOD, STATUS) VALUES (:1, :2, :3, :4, :5, :6, :7, :8, :9, :10, :11, 1)",
            [order_id, session['user_id'], route_id, rating, content, images, score_scenery, score_service, score_transport, score_accommodation, score_food]
        )
        return jsonify({'code': 200, 'msg': '评价成功'})
    except Exception as e:
        return safe_error(e)

# ============================================================
# API: 管理后台
# ============================================================
@app.route('/api/admin/stats', methods=['GET'])
@admin_required
def api_admin_stats():
    try:
        user_count = db.execute_one("SELECT COUNT(*) AS CNT FROM T_USERS WHERE ROLE = 'CUSTOMER'")['cnt']
        route_count = db.execute_one("SELECT COUNT(*) AS CNT FROM T_ROUTES WHERE STATUS = 1")['cnt']
        order_count = db.execute_one("SELECT COUNT(*) AS CNT FROM T_ORDERS")['cnt']
        total_sales = db.execute_one(
            "SELECT NVL(SUM(TOTAL_AMOUNT), 0) AS TOTAL FROM T_ORDERS WHERE ORDER_STATUS IN ('PAID', 'CONFIRMED', 'COMPLETED')"
        )['total']
        pending_orders = db.execute_one("SELECT COUNT(*) AS CNT FROM T_ORDERS WHERE ORDER_STATUS = 'PENDING'")['cnt']
        attraction_count = db.execute_one("SELECT COUNT(*) AS CNT FROM T_ATTRACTIONS WHERE STATUS = 1")['cnt']
        hotel_count = db.execute_one("SELECT COUNT(*) AS CNT FROM T_HOTELS WHERE STATUS = 1")['cnt']

        return jsonify({
            'code': 200,
            'data': {
                'user_count': user_count,
                'route_count': route_count,
                'order_count': order_count,
                'total_sales': float(total_sales),
                'pending_orders': pending_orders,
                'attraction_count': attraction_count,
                'hotel_count': hotel_count
            }
        })
    except Exception as e:
        return safe_error(e)

# --- 图片上传API ---
@app.route('/api/upload', methods=['POST'])
@login_required
def api_upload_image():
    if 'file' not in request.files:
        return jsonify({'code': 400, 'msg': '没有选择文件'})
    file = request.files['file']
    if file.filename == '':
        return jsonify({'code': 400, 'msg': '没有选择文件'})
    if not allowed_file(file.filename):
        return jsonify({'code': 400, 'msg': '不支持的文件格式，仅支持 png/jpg/jpeg/gif/webp'})

    ref_type = request.form.get('ref_type', 'other')
    sub_dir = ref_type if ref_type in ('routes', 'attractions', 'hotels', 'reviews') else 'other'
    upload_dir = os.path.join(app.config['UPLOAD_FOLDER'], sub_dir)
    os.makedirs(upload_dir, exist_ok=True)

    ext = file.filename.rsplit('.', 1)[1].lower()
    filename = f"{datetime.datetime.now().strftime('%Y%m%d%H%M%S')}_{uuid.uuid4().hex[:8]}.{ext}"
    filepath = os.path.join(upload_dir, filename)
    file.save(filepath)

    image_url = f"/static/uploads/{sub_dir}/{filename}"

    ref_id = request.form.get('ref_id', '0')
    image_type = request.form.get('image_type', 'GALLERY')
    if ref_type and ref_id and int(ref_id) > 0:
        try:
            db.execute_insert(
                "INSERT INTO T_IMAGES (REF_TYPE, REF_ID, IMAGE_URL, IMAGE_TYPE) VALUES (:1, :2, :3, :4)",
                [ref_type.upper(), int(ref_id), image_url, image_type]
            )
        except Exception as e:
            logger.error(f"Insert image record failed: {e}")

    return jsonify({'code': 200, 'data': {'url': image_url}, 'msg': '上传成功'})

@app.route('/api/upload/cover', methods=['POST'])
@admin_required
def api_upload_cover():
    if 'file' not in request.files:
        return jsonify({'code': 400, 'msg': '没有选择文件'})
    file = request.files['file']
    if file.filename == '' or not allowed_file(file.filename):
        return jsonify({'code': 400, 'msg': '文件无效'})

    ref_type = request.form.get('ref_type', '')
    ref_id = request.form.get('ref_id', '')

    sub_dir = ref_type if ref_type in ('routes', 'attractions', 'hotels') else 'other'
    upload_dir = os.path.join(app.config['UPLOAD_FOLDER'], sub_dir)
    os.makedirs(upload_dir, exist_ok=True)

    ext = file.filename.rsplit('.', 1)[1].lower()
    filename = f"cover_{ref_type}_{ref_id}_{uuid.uuid4().hex[:6]}.{ext}"
    filepath = os.path.join(upload_dir, filename)
    file.save(filepath)

    image_url = f"/static/uploads/{sub_dir}/{filename}"

    table_map = {'routes': 'T_ROUTES', 'attractions': 'T_ATTRACTIONS', 'hotels': 'T_HOTELS'}
    id_map = {'routes': 'ROUTE_ID', 'attractions': 'ATTRACTION_ID', 'hotels': 'HOTEL_ID'}

    if ref_type in table_map and ref_id:
        try:
            table = table_map[ref_type]
            id_col = id_map[ref_type]
            db.execute_update(
                f"UPDATE {table} SET IMAGE_URL = :1 WHERE {id_col} = :2",
                [image_url, int(ref_id)]
            )
        except Exception as e:
            logger.error(f"Update cover failed: {e}")
            return jsonify({'code': 500, 'msg': '更新封面失败'})

    return jsonify({'code': 200, 'data': {'url': image_url}, 'msg': '封面更新成功'})

# --- 图片画廊API ---
@app.route('/api/images/<ref_type>/<int:ref_id>', methods=['GET'])
def api_get_images(ref_type, ref_id):
    images = db.execute_query(
        "SELECT IMAGE_ID, IMAGE_URL, IMAGE_TYPE, SORT_ORDER FROM T_IMAGES WHERE REF_TYPE = :1 AND REF_ID = :2 ORDER BY SORT_ORDER, IMAGE_ID",
        [ref_type.upper(), ref_id]
    )
    return jsonify({'code': 200, 'data': images})

@app.route('/api/images/<int:image_id>', methods=['DELETE'])
@admin_required
def api_delete_image(image_id):
    try:
        img = db.execute_one("SELECT IMAGE_URL FROM T_IMAGES WHERE IMAGE_ID = :1", [image_id])
        if img:
            filepath = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'static', img['image_url'].lstrip('/'))
            if os.path.exists(filepath):
                os.remove(filepath)
            db.execute_update("DELETE FROM T_IMAGES WHERE IMAGE_ID = :1", [image_id])
            return jsonify({'code': 200, 'msg': '删除成功'})
        return jsonify({'code': 404, 'msg': '图片不存在'})
    except Exception as e:
        return safe_error(e)

# --- 管理线路 ---
@app.route('/api/admin/routes', methods=['GET'])
@admin_required
def api_admin_routes():
    page = max(1, int(request.args.get('page', 1)))
    page_size = min(50, max(1, int(request.args.get('page_size', 20))))
    keyword = request.args.get('keyword', '').strip()

    where_clause = ""
    params_count = []
    params_query = []

    if keyword:
        where_clause = "WHERE ROUTE_NAME LIKE :1 OR DESTINATION LIKE :2 OR CATEGORY LIKE :3"
        like_kw = f'%{keyword}%'
        params_count = [like_kw, like_kw, like_kw]
        params_query = [like_kw, like_kw, like_kw]

    count_sql = f"SELECT COUNT(*) AS TOTAL FROM T_ROUTES {where_clause}"
    total_result = db.execute_one(count_sql, params_count)
    total = total_result['total'] if total_result else 0

    offset = (page - 1) * page_size
    query_sql = f"""SELECT * FROM (
        SELECT a.*, ROWNUM RN FROM (
            SELECT * FROM T_ROUTES {where_clause} ORDER BY CREATE_TIME DESC
        ) a WHERE ROWNUM <= :{len(params_query) + 1}
    ) WHERE RN > :{len(params_query) + 2}"""
    params_query.extend([offset + page_size, offset])

    routes = db.execute_query(query_sql, params_query)

    return jsonify({
        'code': 200,
        'data': {
            'list': routes,
            'total': total,
            'page': page,
            'page_size': page_size,
            'total_pages': (total + page_size - 1) // page_size
        }
    })

@app.route('/api/admin/routes', methods=['POST'])
@admin_required
def api_admin_add_route():
    data = request.get_json()
    name = data.get('route_name', '').strip()
    if not name:
        return jsonify({'code': 400, 'msg': '线路名称不能为空'})

    try:
        db.execute_insert(
            """INSERT INTO T_ROUTES (ROUTE_NAME, CATEGORY, DEPARTURE_CITY, DESTINATION, DAYS, PRICE, DISCOUNT_PRICE,
               DESCRIPTION, ITINERARY, MAX_PEOPLE, MIN_PEOPLE, IMAGE_URL, STATUS)
               VALUES (:1, :2, :3, :4, :5, :6, :7, :8, :9, :10, :11, :12, 1)""",
            [name, data.get('category'), data.get('departure_city'),
             data.get('destination'), data.get('days'), data.get('price'), data.get('discount_price'),
             data.get('description'), data.get('itinerary'), data.get('max_people', 30),
             data.get('min_people', 10), data.get('image_url')]
        )
        logger.info(f"Route added: {name}")
        return jsonify({'code': 200, 'msg': '添加成功'})
    except Exception as e:
        return safe_error(e)

@app.route('/api/admin/routes/<int:route_id>', methods=['PUT'])
@admin_required
def api_admin_update_route(route_id):
    data = request.get_json()
    try:
        db.execute_update(
            """UPDATE T_ROUTES SET ROUTE_NAME = :1, CATEGORY = :2, DEPARTURE_CITY = :3, DESTINATION = :4,
               DAYS = :5, PRICE = :6, DISCOUNT_PRICE = :7, DESCRIPTION = :8, ITINERARY = :9,
               MAX_PEOPLE = :10, MIN_PEOPLE = :11, IMAGE_URL = :12, STATUS = :13
               WHERE ROUTE_ID = :14""",
            [data.get('route_name'), data.get('category'), data.get('departure_city'),
             data.get('destination'), data.get('days'), data.get('price'), data.get('discount_price'),
             data.get('description'), data.get('itinerary'), data.get('max_people', 30),
             data.get('min_people', 10), data.get('image_url'), data.get('status', 1), route_id]
        )
        return jsonify({'code': 200, 'msg': '更新成功'})
    except Exception as e:
        return safe_error(e)

@app.route('/api/admin/routes/<int:route_id>', methods=['DELETE'])
@admin_required
def api_admin_delete_route(route_id):
    try:
        db.execute_update("UPDATE T_ROUTES SET STATUS = 0 WHERE ROUTE_ID = :1", [route_id])
        return jsonify({'code': 200, 'msg': '删除成功'})
    except Exception as e:
        return safe_error(e)

# --- 管理景点 ---
@app.route('/api/admin/attractions', methods=['GET'])
@admin_required
def api_admin_attractions():
    page = max(1, int(request.args.get('page', 1)))
    page_size = min(50, max(1, int(request.args.get('page_size', 20))))

    total_result = db.execute_one("SELECT COUNT(*) AS TOTAL FROM T_ATTRACTIONS")
    total = total_result['total'] if total_result else 0

    offset = (page - 1) * page_size
    attractions = db.execute_query(
        """SELECT * FROM (
            SELECT a.*, ROWNUM RN FROM (
                SELECT * FROM T_ATTRACTIONS ORDER BY CREATE_TIME DESC
            ) a WHERE ROWNUM <= :1
        ) WHERE RN > :2""",
        [offset + page_size, offset]
    )

    return jsonify({
        'code': 200,
        'data': {
            'list': attractions,
            'total': total,
            'page': page,
            'page_size': page_size,
            'total_pages': (total + page_size - 1) // page_size
        }
    })

@app.route('/api/admin/attractions', methods=['POST'])
@admin_required
def api_admin_add_attraction():
    data = request.get_json()
    name = data.get('attraction_name', '').strip()
    if not name:
        return jsonify({'code': 400, 'msg': '景点名称不能为空'})

    try:
        db.execute_insert(
            """INSERT INTO T_ATTRACTIONS (ATTRACTION_NAME, CITY, PROVINCE, CATEGORY, DESCRIPTION, TICKET_PRICE,
               RATING, OPEN_TIME, ADDRESS, IMAGE_URL, STATUS)
               VALUES (:1, :2, :3, :4, :5, :6, :7, :8, :9, :10, 1)""",
            [name, data.get('city'), data.get('province'),
             data.get('category'), data.get('description'), data.get('ticket_price'),
             data.get('rating', 0), data.get('open_time'), data.get('address'), data.get('image_url')]
        )
        logger.info(f"Attraction added: {name}")
        return jsonify({'code': 200, 'msg': '添加成功'})
    except Exception as e:
        return safe_error(e)

@app.route('/api/admin/attractions/<int:attraction_id>', methods=['PUT'])
@admin_required
def api_admin_update_attraction(attraction_id):
    data = request.get_json()
    try:
        db.execute_update(
            """UPDATE T_ATTRACTIONS SET ATTRACTION_NAME = :1, CITY = :2, PROVINCE = :3, CATEGORY = :4,
               DESCRIPTION = :5, TICKET_PRICE = :6, RATING = :7, OPEN_TIME = :8, ADDRESS = :9,
               IMAGE_URL = :10, STATUS = :11 WHERE ATTRACTION_ID = :12""",
            [data.get('attraction_name'), data.get('city'), data.get('province'),
             data.get('category'), data.get('description'), data.get('ticket_price'),
             data.get('rating', 0), data.get('open_time'), data.get('address'),
             data.get('image_url'), data.get('status', 1), attraction_id]
        )
        return jsonify({'code': 200, 'msg': '更新成功'})
    except Exception as e:
        return safe_error(e)

@app.route('/api/admin/attractions/<int:attraction_id>', methods=['DELETE'])
@admin_required
def api_admin_delete_attraction(attraction_id):
    try:
        db.execute_update("UPDATE T_ATTRACTIONS SET STATUS = 0 WHERE ATTRACTION_ID = :1", [attraction_id])
        return jsonify({'code': 200, 'msg': '删除成功'})
    except Exception as e:
        return safe_error(e)

# --- 管理酒店 ---
@app.route('/api/admin/hotels', methods=['GET'])
@admin_required
def api_admin_hotels():
    page = max(1, int(request.args.get('page', 1)))
    page_size = min(50, max(1, int(request.args.get('page_size', 20))))

    total_result = db.execute_one("SELECT COUNT(*) AS TOTAL FROM T_HOTELS")
    total = total_result['total'] if total_result else 0

    offset = (page - 1) * page_size
    hotels = db.execute_query(
        """SELECT * FROM (
            SELECT a.*, ROWNUM RN FROM (
                SELECT * FROM T_HOTELS ORDER BY CREATE_TIME DESC
            ) a WHERE ROWNUM <= :1
        ) WHERE RN > :2""",
        [offset + page_size, offset]
    )

    return jsonify({
        'code': 200,
        'data': {
            'list': hotels,
            'total': total,
            'page': page,
            'page_size': page_size,
            'total_pages': (total + page_size - 1) // page_size
        }
    })

@app.route('/api/admin/hotels', methods=['POST'])
@admin_required
def api_admin_add_hotel():
    data = request.get_json()
    name = data.get('hotel_name', '').strip()
    if not name:
        return jsonify({'code': 400, 'msg': '酒店名称不能为空'})

    try:
        db.execute_insert(
            """INSERT INTO T_HOTELS (HOTEL_NAME, CITY, ADDRESS, STAR_LEVEL, PHONE, DESCRIPTION, RATING, IMAGE_URL, STATUS)
               VALUES (:1, :2, :3, :4, :5, :6, :7, :8, 1)""",
            [name, data.get('city'), data.get('address'),
             data.get('star_level'), data.get('phone'), data.get('description'),
             data.get('rating', 0), data.get('image_url')]
        )
        logger.info(f"Hotel added: {name}")
        return jsonify({'code': 200, 'msg': '添加成功'})
    except Exception as e:
        return safe_error(e)

@app.route('/api/admin/hotels/<int:hotel_id>', methods=['PUT'])
@admin_required
def api_admin_update_hotel(hotel_id):
    data = request.get_json()
    try:
        db.execute_update(
            """UPDATE T_HOTELS SET HOTEL_NAME = :1, CITY = :2, ADDRESS = :3, STAR_LEVEL = :4,
               PHONE = :5, DESCRIPTION = :6, RATING = :7, IMAGE_URL = :8, STATUS = :9
               WHERE HOTEL_ID = :10""",
            [data.get('hotel_name'), data.get('city'), data.get('address'),
             data.get('star_level'), data.get('phone'), data.get('description'),
             data.get('rating', 0), data.get('image_url'), data.get('status', 1), hotel_id]
        )
        return jsonify({'code': 200, 'msg': '更新成功'})
    except Exception as e:
        return safe_error(e)

@app.route('/api/admin/hotels/<int:hotel_id>', methods=['DELETE'])
@admin_required
def api_admin_delete_hotel(hotel_id):
    try:
        db.execute_update("UPDATE T_HOTELS SET STATUS = 0 WHERE HOTEL_ID = :1", [hotel_id])
        return jsonify({'code': 200, 'msg': '删除成功'})
    except Exception as e:
        return safe_error(e)

# --- 管理导游 ---
@app.route('/api/admin/guides', methods=['GET'])
@admin_required
def api_admin_guides():
    page = request.args.get('page', 1, type=int)
    page_size = request.args.get('page_size', 10, type=int)
    try:
        total = db.execute_one("SELECT COUNT(*) AS CNT FROM T_GUIDES")
        total_count = total['cnt'] if total else 0
        guides = db.execute_query(
            """SELECT * FROM (
                SELECT g.*, ROWNUM RN FROM (
                    SELECT * FROM T_GUIDES ORDER BY GUIDE_ID DESC
                ) g WHERE ROWNUM <= :1
            ) WHERE RN > :2""",
            [page * page_size, (page - 1) * page_size]
        )
        return jsonify({'code': 200, 'data': {'items': guides, 'total': total_count}})
    except Exception as e:
        return safe_error(e)

@app.route('/api/admin/guides', methods=['POST'])
@admin_required
def api_admin_add_guide():
    data = request.get_json()
    try:
        guide_id = db.execute_one("SELECT SEQ_GUIDES.NEXTVAL AS ID FROM DUAL")['ID']
        db.execute_update(
            """INSERT INTO T_GUIDES (GUIDE_ID, GUIDE_NAME, GENDER, PHONE, AVATAR_URL, CERT_NO,
               SPECIALTY, INTRODUCTION, EXPERIENCE, LANGUAGE, STATUS)
               VALUES (:1, :2, :3, :4, :5, :6, :7, :8, :9, :10, 1)""",
            [guide_id, data.get('guide_name'), data.get('gender'), data.get('phone'),
             data.get('avatar_url'), data.get('cert_no'), data.get('specialty'),
             data.get('introduction'), data.get('experience', 0), data.get('language')]
        )
        return jsonify({'code': 200, 'msg': '添加成功'})
    except Exception as e:
        return safe_error(e)

@app.route('/api/admin/guides/<int:guide_id>', methods=['PUT'])
@admin_required
def api_admin_update_guide(guide_id):
    data = request.get_json()
    try:
        if 'status' in data and len(data) == 1:
            db.execute_update("UPDATE T_GUIDES SET STATUS = :1 WHERE GUIDE_ID = :2",
                              [data['status'], guide_id])
        else:
            db.execute_update(
                """UPDATE T_GUIDES SET GUIDE_NAME=:1, GENDER=:2, PHONE=:3, AVATAR_URL=:4,
                   CERT_NO=:5, SPECIALTY=:6, INTRODUCTION=:7, EXPERIENCE=:8, LANGUAGE=:9
                   WHERE GUIDE_ID=:10""",
                [data.get('guide_name'), data.get('gender'), data.get('phone'),
                 data.get('avatar_url'), data.get('cert_no'), data.get('specialty'),
                 data.get('introduction'), data.get('experience', 0), data.get('language'),
                 guide_id]
            )
        return jsonify({'code': 200, 'msg': '更新成功'})
    except Exception as e:
        return safe_error(e)

# --- 管理房型 ---
@app.route('/api/admin/rooms', methods=['GET'])
@admin_required
def api_admin_rooms():
    hotel_id = request.args.get('hotel_id', '')
    if hotel_id:
        rooms = db.execute_query(
            "SELECT * FROM T_ROOM_TYPES WHERE HOTEL_ID = :1 ORDER BY PRICE",
            [int(hotel_id)]
        )
    else:
        rooms = db.execute_query(
            """SELECT rt.*, h.HOTEL_NAME FROM T_ROOM_TYPES rt
               JOIN T_HOTELS h ON rt.HOTEL_ID = h.HOTEL_ID
               ORDER BY h.HOTEL_NAME, rt.PRICE"""
        )
    return jsonify({'code': 200, 'data': rooms})

@app.route('/api/admin/rooms', methods=['POST'])
@admin_required
def api_admin_add_room():
    data = request.get_json()
    hotel_id = data.get('hotel_id')
    room_name = data.get('room_name', '').strip()
    if not hotel_id or not room_name:
        return jsonify({'code': 400, 'msg': '酒店ID和房型名称不能为空'})

    try:
        db.execute_insert(
            """INSERT INTO T_ROOM_TYPES (HOTEL_ID, ROOM_NAME, PRICE, BED_TYPE, AREA, MAX_OCCUPANCY, AMENITIES, STATUS)
               VALUES (:1, :2, :3, :4, :5, :6, :7, 1)""",
            [hotel_id, room_name, data.get('price', 0), data.get('bed_type'),
             data.get('area'), data.get('max_occupancy', 2), data.get('amenities')]
        )
        return jsonify({'code': 200, 'msg': '添加成功'})
    except Exception as e:
        return safe_error(e)

@app.route('/api/admin/rooms/<int:room_id>', methods=['PUT'])
@admin_required
def api_admin_update_room(room_id):
    data = request.get_json()
    try:
        db.execute_update(
            """UPDATE T_ROOM_TYPES SET ROOM_NAME = :1, PRICE = :2, BED_TYPE = :3, AREA = :4,
               MAX_OCCUPANCY = :5, AMENITIES = :6, STATUS = :7 WHERE ROOM_TYPE_ID = :8""",
            [data.get('room_name'), data.get('price', 0), data.get('bed_type'),
             data.get('area'), data.get('max_occupancy', 2), data.get('amenities'),
             data.get('status', 1), room_id]
        )
        return jsonify({'code': 200, 'msg': '更新成功'})
    except Exception as e:
        return safe_error(e)

@app.route('/api/admin/rooms/<int:room_id>', methods=['DELETE'])
@admin_required
def api_admin_delete_room(room_id):
    try:
        db.execute_update("UPDATE T_ROOM_TYPES SET STATUS = 0 WHERE ROOM_TYPE_ID = :1", [room_id])
        return jsonify({'code': 200, 'msg': '删除成功'})
    except Exception as e:
        return safe_error(e)

# --- 管理订单 ---
@app.route('/api/admin/orders', methods=['GET'])
@admin_required
def api_admin_orders():
    page = max(1, int(request.args.get('page', 1)))
    page_size = min(50, max(1, int(request.args.get('page_size', 20))))
    status = request.args.get('status', '')
    keyword = request.args.get('keyword', '').strip()

    where_clauses = ["1=1"]
    params = []
    param_idx = 1

    if status:
        where_clauses.append(f"o.ORDER_STATUS = :{param_idx}")
        params.append(status)
        param_idx += 1

    if keyword:
        where_clauses.append(f"(o.ORDER_NO LIKE :{param_idx} OR u.USERNAME LIKE :{param_idx} OR u.REAL_NAME LIKE :{param_idx} OR r.ROUTE_NAME LIKE :{param_idx})")
        params.append(f'%{keyword}%')
        param_idx += 1

    where_sql = ' AND '.join(where_clauses)

    count_sql = f"SELECT COUNT(*) AS TOTAL FROM T_ORDERS o WHERE {where_sql}"
    total_result = db.execute_one(count_sql, params)
    total = total_result['total'] if total_result else 0

    offset = (page - 1) * page_size
    data_sql = f"""
        SELECT * FROM (
            SELECT a.*, ROWNUM RN FROM (
                SELECT o.*, u.USERNAME, u.REAL_NAME AS USER_REAL_NAME,
                       r.ROUTE_NAME, r.DESTINATION, r.DAYS,
                       tg.DEPARTURE_DATE, tg.RETURN_DATE
                FROM T_ORDERS o
                JOIN T_USERS u ON o.USER_ID = u.USER_ID
                JOIN T_TOUR_GROUPS tg ON o.GROUP_ID = tg.GROUP_ID
                JOIN T_ROUTES r ON tg.ROUTE_ID = r.ROUTE_ID
                WHERE {where_sql}
                ORDER BY o.CREATE_TIME DESC
            ) a WHERE ROWNUM <= :{param_idx}
        ) WHERE RN > :{param_idx + 1}
    """
    params.extend([offset + page_size, offset])

    orders = db.execute_query(data_sql, params)

    return jsonify({
        'code': 200,
        'data': {
            'list': orders,
            'total': total,
            'page': page,
            'page_size': page_size,
            'total_pages': (total + page_size - 1) // page_size
        }
    })

@app.route('/api/admin/orders/<int:order_id>/confirm', methods=['POST'])
@admin_required
def api_admin_confirm_order(order_id):
    try:
        result = db.execute_update(
            "UPDATE T_ORDERS SET ORDER_STATUS = 'CONFIRMED' WHERE ORDER_ID = :1 AND ORDER_STATUS = 'PAID'",
            [order_id]
        )
        if result == 0:
            return jsonify({'code': 400, 'msg': '订单状态不允许确认'})
        return jsonify({'code': 200, 'msg': '确认成功'})
    except Exception as e:
        return safe_error(e)

@app.route('/api/admin/orders/<int:order_id>/complete', methods=['POST'])
@admin_required
def api_admin_complete_order(order_id):
    try:
        result = db.execute_update(
            "UPDATE T_ORDERS SET ORDER_STATUS = 'COMPLETED' WHERE ORDER_ID = :1 AND ORDER_STATUS IN ('PAID', 'CONFIRMED')",
            [order_id]
        )
        if result == 0:
            return jsonify({'code': 400, 'msg': '订单状态不允许完成'})
        return jsonify({'code': 200, 'msg': '操作成功'})
    except Exception as e:
        return safe_error(e)

@app.route('/api/admin/orders/<int:order_id>/refund', methods=['POST'])
@admin_required
def api_admin_refund_order(order_id):
    try:
        order = db.execute_one(
            "SELECT ORDER_STATUS, GROUP_ID, PEOPLE_COUNT FROM T_ORDERS WHERE ORDER_ID = :1",
            [order_id]
        )
        if not order:
            return jsonify({'code': 404, 'msg': '订单不存在'})
        if order['order_status'] not in ('PAID', 'CONFIRMED'):
            return jsonify({'code': 400, 'msg': '该订单不支持退款'})

        db.execute_transaction([
            ("UPDATE T_ORDERS SET ORDER_STATUS = 'REFUNDED' WHERE ORDER_ID = :1", [order_id]),
            ("UPDATE T_TOUR_GROUPS SET CURRENT_PEOPLE = GREATEST(CURRENT_PEOPLE - :1, 0) WHERE GROUP_ID = :2",
             [order['people_count'], order['group_id']]),
        ])
        logger.info(f"Admin refunded order: {order_id}")
        return jsonify({'code': 200, 'msg': '退款成功'})
    except Exception as e:
        return safe_error(e)

# --- 管理用户 ---
@app.route('/api/admin/users', methods=['GET'])
@admin_required
def api_admin_users():
    users = db.execute_query(
        "SELECT USER_ID, USERNAME, REAL_NAME, GENDER, PHONE, EMAIL, ROLE, STATUS, CREATE_TIME FROM T_USERS ORDER BY CREATE_TIME DESC"
    )
    return jsonify({'code': 200, 'data': users})

@app.route('/api/admin/users/<int:user_id>/toggle', methods=['POST'])
@admin_required
def api_admin_toggle_user(user_id):
    try:
        result = db.execute_update(
            "UPDATE T_USERS SET STATUS = CASE WHEN STATUS = 1 THEN 0 ELSE 1 END WHERE USER_ID = :1 AND ROLE != 'ADMIN'",
            [user_id]
        )
        if result == 0:
            return jsonify({'code': 400, 'msg': '无法操作管理员账号'})
        return jsonify({'code': 200, 'msg': '操作成功'})
    except Exception as e:
        return safe_error(e)

# --- 管理团次 ---
@app.route('/api/admin/groups', methods=['GET'])
@admin_required
def api_admin_groups():
    groups = db.execute_query(
        """SELECT tg.*, r.ROUTE_NAME
           FROM T_TOUR_GROUPS tg
           JOIN T_ROUTES r ON tg.ROUTE_ID = r.ROUTE_ID
           ORDER BY tg.DEPARTURE_DATE DESC"""
    )
    return jsonify({'code': 200, 'data': groups})

@app.route('/api/admin/groups', methods=['POST'])
@admin_required
def api_admin_add_group():
    data = request.get_json()
    route_id = data.get('route_id')
    departure_date = data.get('departure_date', '').strip()
    return_date = data.get('return_date', '').strip()

    if not route_id or not departure_date or not return_date:
        return jsonify({'code': 400, 'msg': '请填写完整信息'})

    try:
        db.execute_insert(
            """INSERT INTO T_TOUR_GROUPS (ROUTE_ID, DEPARTURE_DATE, RETURN_DATE, CURRENT_PEOPLE, MAX_PEOPLE,
               GUIDE_NAME, GUIDE_PHONE, STATUS)
               VALUES (:1, TO_DATE(:2, 'YYYY-MM-DD'), TO_DATE(:3, 'YYYY-MM-DD'), 0, :4, :5, :6, 'RECRUITING')""",
            [route_id, departure_date, return_date,
             data.get('max_people', 30), data.get('guide_name'), data.get('guide_phone')]
        )
        logger.info(f"Group added for route: {route_id}")
        return jsonify({'code': 200, 'msg': '添加成功'})
    except Exception as e:
        return safe_error(e)

# --- 管理评价 ---
@app.route('/api/admin/reviews', methods=['GET'])
@admin_required
def api_admin_reviews():
    page = max(1, int(request.args.get('page', 1)))
    page_size = min(50, max(1, int(request.args.get('page_size', 20))))

    total_result = db.execute_one("SELECT COUNT(*) AS TOTAL FROM T_REVIEWS")
    total = total_result['total'] if total_result else 0

    offset = (page - 1) * page_size
    reviews = db.execute_query(
        """SELECT * FROM (
            SELECT a.*, ROWNUM RN FROM (
                SELECT rv.REVIEW_ID, rv.RATING, rv.CONTENT, rv.STATUS, rv.CREATE_TIME, rv.IMAGES,
                       rv.SCORE_SCENERY, rv.SCORE_SERVICE, rv.SCORE_TRANSPORT, rv.SCORE_ACCOMMODATION, rv.SCORE_FOOD,
                       u.USERNAME, u.REAL_NAME, r.ROUTE_NAME
                FROM T_REVIEWS rv
                JOIN T_USERS u ON rv.USER_ID = u.USER_ID
                JOIN T_ROUTES r ON rv.ROUTE_ID = r.ROUTE_ID
                ORDER BY rv.CREATE_TIME DESC
            ) a WHERE ROWNUM <= :1
        ) WHERE RN > :2""",
        [offset + page_size, offset]
    )

    return jsonify({
        'code': 200,
        'data': {
            'list': reviews,
            'total': total,
            'page': page,
            'page_size': page_size,
            'total_pages': (total + page_size - 1) // page_size
        }
    })

@app.route('/api/admin/reviews/<int:review_id>/toggle', methods=['POST'])
@admin_required
def api_admin_toggle_review(review_id):
    try:
        db.execute_update(
            "UPDATE T_REVIEWS SET STATUS = CASE WHEN STATUS = 1 THEN 0 ELSE 1 END WHERE REVIEW_ID = :1",
            [review_id]
        )
        return jsonify({'code': 200, 'msg': '操作成功'})
    except Exception as e:
        return safe_error(e)

# ===== 营收管理 =====
@app.route('/api/admin/revenue/overview', methods=['GET'])
@admin_required
def api_admin_revenue_overview():
    try:
        today = datetime.date.today()
        month_start = today.replace(day=1)
        year_start = today.replace(month=1, day=1)

        total_revenue = db.execute_one(
            "SELECT NVL(SUM(TOTAL_AMOUNT),0) AS V FROM T_ORDERS WHERE ORDER_STATUS IN ('PAID','CONFIRMED','COMPLETED')"
        )['v']
        month_revenue = db.execute_one(
            "SELECT NVL(SUM(TOTAL_AMOUNT),0) AS V FROM T_ORDERS WHERE ORDER_STATUS IN ('PAID','CONFIRMED','COMPLETED') AND CREATE_TIME >= TO_DATE(:1,'YYYY-MM-DD')",
            [month_start.strftime('%Y-%m-%d')]
        )['v']
        year_revenue = db.execute_one(
            "SELECT NVL(SUM(TOTAL_AMOUNT),0) AS V FROM T_ORDERS WHERE ORDER_STATUS IN ('PAID','CONFIRMED','COMPLETED') AND CREATE_TIME >= TO_DATE(:1,'YYYY-MM-DD')",
            [year_start.strftime('%Y-%m-%d')]
        )['v']
        today_revenue = db.execute_one(
            "SELECT NVL(SUM(TOTAL_AMOUNT),0) AS V FROM T_ORDERS WHERE ORDER_STATUS IN ('PAID','CONFIRMED','COMPLETED') AND TRUNC(CREATE_TIME) = TO_DATE(:1,'YYYY-MM-DD')",
            [today.strftime('%Y-%m-%d')]
        )['v']

        total_orders = db.execute_one(
            "SELECT COUNT(*) AS V FROM T_ORDERS WHERE ORDER_STATUS IN ('PAID','CONFIRMED','COMPLETED')"
        )['v']
        month_orders = db.execute_one(
            "SELECT COUNT(*) AS V FROM T_ORDERS WHERE ORDER_STATUS IN ('PAID','CONFIRMED','COMPLETED') AND CREATE_TIME >= TO_DATE(:1,'YYYY-MM-DD')",
            [month_start.strftime('%Y-%m-%d')]
        )['v']
        avg_order = float(total_revenue) / total_orders if total_orders > 0 else 0

        refund_count = db.execute_one(
            "SELECT COUNT(*) AS V FROM T_ORDERS WHERE ORDER_STATUS = 'REFUNDED'"
        )['v']
        refund_amount = db.execute_one(
            "SELECT NVL(SUM(TOTAL_AMOUNT),0) AS V FROM T_ORDERS WHERE ORDER_STATUS = 'REFUNDED'"
        )['v']

        return jsonify({
            'code': 200,
            'data': {
                'total_revenue': float(total_revenue),
                'month_revenue': float(month_revenue),
                'year_revenue': float(year_revenue),
                'today_revenue': float(today_revenue),
                'total_orders': total_orders,
                'month_orders': month_orders,
                'avg_order': round(avg_order, 2),
                'refund_count': refund_count,
                'refund_amount': float(refund_amount)
            }
        })
    except Exception as e:
        return safe_error(e)

@app.route('/api/admin/revenue/monthly', methods=['GET'])
@admin_required
def api_admin_revenue_monthly():
    try:
        year = request.args.get('year', datetime.date.today().year, type=int)
        rows = db.execute_query(
            """SELECT TO_CHAR(CREATE_TIME, 'YYYY-MM') AS MONTH,
                      SUM(TOTAL_AMOUNT) AS REVENUE,
                      COUNT(*) AS ORDER_COUNT,
                      SUM(PEOPLE_COUNT) AS PEOPLE_TOTAL
               FROM T_ORDERS
               WHERE ORDER_STATUS IN ('PAID','CONFIRMED','COMPLETED')
                 AND TO_CHAR(CREATE_TIME, 'YYYY') = :1
               GROUP BY TO_CHAR(CREATE_TIME, 'YYYY-MM')
               ORDER BY MONTH""",
            [str(year)]
        )
        return jsonify({'code': 200, 'data': rows})
    except Exception as e:
        return safe_error(e)

@app.route('/api/admin/revenue/by-route', methods=['GET'])
@admin_required
def api_admin_revenue_by_route():
    try:
        rows = db.execute_query(
            """SELECT r.ROUTE_ID, r.ROUTE_NAME, r.DESTINATION,
                      COUNT(o.ORDER_ID) AS ORDER_COUNT,
                      SUM(o.TOTAL_AMOUNT) AS REVENUE,
                      SUM(o.PEOPLE_COUNT) AS PEOPLE_TOTAL
               FROM T_ORDERS o
               JOIN T_TOUR_GROUPS tg ON o.GROUP_ID = tg.GROUP_ID
               JOIN T_ROUTES r ON tg.ROUTE_ID = r.ROUTE_ID
               WHERE o.ORDER_STATUS IN ('PAID','CONFIRMED','COMPLETED')
               GROUP BY r.ROUTE_ID, r.ROUTE_NAME, r.DESTINATION
               ORDER BY REVENUE DESC"""
        )
        return jsonify({'code': 200, 'data': rows})
    except Exception as e:
        return safe_error(e)

@app.route('/api/admin/revenue/by-status', methods=['GET'])
@admin_required
def api_admin_revenue_by_status():
    try:
        rows = db.execute_query(
            """SELECT ORDER_STATUS,
                      COUNT(*) AS ORDER_COUNT,
                      NVL(SUM(TOTAL_AMOUNT),0) AS REVENUE
               FROM T_ORDERS
               GROUP BY ORDER_STATUS
               ORDER BY REVENUE DESC"""
        )
        return jsonify({'code': 200, 'data': rows})
    except Exception as e:
        return safe_error(e)

@app.route('/api/admin/export/orders', methods=['GET'])
@admin_required
def api_admin_export_orders():
    try:
        from openpyxl import Workbook
        from openpyxl.styles import Font, Alignment, PatternFill, Border, Side

        status_filter = request.args.get('status', '')
        start_date = request.args.get('start_date', '')
        end_date = request.args.get('end_date', '')

        where_clauses = ["1=1"]
        params = []
        param_idx = 1

        if status_filter:
            where_clauses.append(f"o.ORDER_STATUS = :{param_idx}")
            params.append(status_filter)
            param_idx += 1
        if start_date:
            where_clauses.append(f"o.CREATE_TIME >= TO_DATE(:{param_idx},'YYYY-MM-DD')")
            params.append(start_date)
            param_idx += 1
        if end_date:
            where_clauses.append(f"o.CREATE_TIME <= TO_DATE(:{param_idx},'YYYY-MM-DD') + 1")
            params.append(end_date)
            param_idx += 1

        where_sql = ' AND '.join(where_clauses)

        orders = db.execute_query(
            f"""SELECT o.ORDER_ID, o.ORDER_NO, u.USERNAME, u.REAL_NAME,
                       r.ROUTE_NAME, r.DESTINATION, o.PEOPLE_COUNT, o.TOTAL_AMOUNT,
                       o.ORDER_STATUS, o.PAY_METHOD, o.CREATE_TIME, o.PAY_TIME,
                       o.CONTACT_NAME, o.CONTACT_PHONE, o.REMARK
                FROM T_ORDERS o
                JOIN T_USERS u ON o.USER_ID = u.USER_ID
                JOIN T_TOUR_GROUPS tg ON o.GROUP_ID = tg.GROUP_ID
                JOIN T_ROUTES r ON tg.ROUTE_ID = r.ROUTE_ID
                WHERE {where_sql}
                ORDER BY o.CREATE_TIME DESC""",
            params
        )

        wb = Workbook()
        ws = wb.active
        ws.title = "订单数据"

        headers = ['订单ID', '订单编号', '用户名', '真实姓名', '线路名称', '目的地',
                    '人数', '总金额', '订单状态', '支付方式', '创建时间', '支付时间',
                    '联系人', '联系电话', '备注']
        status_map = {'PENDING':'待支付','PAID':'已支付','CONFIRMED':'已确认',
                      'CANCELLED':'已取消','COMPLETED':'已完成','REFUNDED':'已退款'}

        header_fill = PatternFill(start_color='1F4E79', end_color='1F4E79', fill_type='solid')
        header_font = Font(name='微软雅黑', size=11, bold=True, color='FFFFFF')
        cell_font = Font(name='微软雅黑', size=10)
        thin_border = Border(
            left=Side(style='thin'), right=Side(style='thin'),
            top=Side(style='thin'), bottom=Side(style='thin')
        )

        for col_idx, header in enumerate(headers, 1):
            cell = ws.cell(row=1, column=col_idx, value=header)
            cell.fill = header_fill
            cell.font = header_font
            cell.alignment = Alignment(horizontal='center', vertical='center')
            cell.border = thin_border

        for row_idx, order in enumerate(orders, 2):
            values = [
                order.get('order_id'), order.get('order_no', ''),
                order.get('username', ''), order.get('real_name', ''),
                order.get('route_name', ''), order.get('destination', ''),
                order.get('people_count', 0), float(order.get('total_amount', 0)),
                status_map.get(order.get('order_status', ''), order.get('order_status', '')),
                order.get('pay_method', ''),
                str(order.get('create_time', '')) if order.get('create_time') else '',
                str(order.get('pay_time', '')) if order.get('pay_time') else '',
                order.get('contact_name', ''), order.get('contact_phone', ''),
                order.get('remark', '')
            ]
            for col_idx, val in enumerate(values, 1):
                cell = ws.cell(row=row_idx, column=col_idx, value=val)
                cell.font = cell_font
                cell.border = thin_border
                if col_idx == 8:
                    cell.number_format = '#,##0.00'

        col_widths = [8, 16, 12, 12, 25, 15, 6, 12, 10, 10, 20, 20, 12, 14, 20]
        for i, w in enumerate(col_widths, 1):
            ws.column_dimensions[chr(64 + i)].width = w

        ws.auto_filter.ref = ws.dimensions
        ws.freeze_panes = 'A2'

        output = io.BytesIO()
        wb.save(output)
        output.seek(0)

        filename = f"订单导出_{datetime.date.today().strftime('%Y%m%d')}.xlsx"
        return send_file(output, as_attachment=True, download_name=filename,
                         mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
    except Exception as e:
        return safe_error(e)

@app.route('/api/admin/export/revenue', methods=['GET'])
@admin_required
def api_admin_export_revenue():
    try:
        from openpyxl import Workbook
        from openpyxl.styles import Font, Alignment, PatternFill, Border, Side

        year = request.args.get('year', datetime.date.today().year, type=int)

        monthly = db.execute_query(
            """SELECT TO_CHAR(CREATE_TIME, 'YYYY-MM') AS MONTH,
                      SUM(TOTAL_AMOUNT) AS REVENUE,
                      COUNT(*) AS ORDER_COUNT,
                      SUM(PEOPLE_COUNT) AS PEOPLE_TOTAL
               FROM T_ORDERS
               WHERE ORDER_STATUS IN ('PAID','CONFIRMED','COMPLETED')
                 AND TO_CHAR(CREATE_TIME, 'YYYY') = :1
               GROUP BY TO_CHAR(CREATE_TIME, 'YYYY-MM')
               ORDER BY MONTH""",
            [str(year)]
        )

        by_route = db.execute_query(
            """SELECT r.ROUTE_NAME, r.DESTINATION, r.CATEGORY,
                      COUNT(o.ORDER_ID) AS ORDER_COUNT,
                      SUM(o.TOTAL_AMOUNT) AS REVENUE,
                      SUM(o.PEOPLE_COUNT) AS PEOPLE_TOTAL
               FROM T_ORDERS o
               JOIN T_TOUR_GROUPS tg ON o.GROUP_ID = tg.GROUP_ID
               JOIN T_ROUTES r ON tg.ROUTE_ID = r.ROUTE_ID
               WHERE o.ORDER_STATUS IN ('PAID','CONFIRMED','COMPLETED')
               GROUP BY r.ROUTE_NAME, r.DESTINATION, r.CATEGORY
               ORDER BY REVENUE DESC"""
        )

        wb = Workbook()

        header_fill = PatternFill(start_color='1F4E79', end_color='1F4E79', fill_type='solid')
        header_font = Font(name='微软雅黑', size=11, bold=True, color='FFFFFF')
        cell_font = Font(name='微软雅黑', size=10)
        total_font = Font(name='微软雅黑', size=10, bold=True)
        total_fill = PatternFill(start_color='D6E4F0', end_color='D6E4F0', fill_type='solid')
        thin_border = Border(
            left=Side(style='thin'), right=Side(style='thin'),
            top=Side(style='thin'), bottom=Side(style='thin')
        )

        ws1 = wb.active
        ws1.title = "月度营收"
        m_headers = ['月份', '营收金额', '订单数', '出游人数']
        for col_idx, h in enumerate(m_headers, 1):
            cell = ws1.cell(row=1, column=col_idx, value=h)
            cell.fill = header_fill
            cell.font = header_font
            cell.alignment = Alignment(horizontal='center')
            cell.border = thin_border

        total_rev = 0
        total_cnt = 0
        total_ppl = 0
        for row_idx, m in enumerate(monthly, 2):
            rev = float(m.get('revenue', 0))
            cnt = int(m.get('order_count', 0))
            ppl = int(m.get('people_total', 0))
            total_rev += rev
            total_cnt += cnt
            total_ppl += ppl
            vals = [m.get('month', ''), rev, cnt, ppl]
            for col_idx, v in enumerate(vals, 1):
                cell = ws1.cell(row=row_idx, column=col_idx, value=v)
                cell.font = cell_font
                cell.border = thin_border
                if col_idx == 2:
                    cell.number_format = '#,##0.00'

        summary_row = len(monthly) + 2
        for col_idx, v in enumerate(['合计', total_rev, total_cnt, total_ppl], 1):
            cell = ws1.cell(row=summary_row, column=col_idx, value=v)
            cell.font = total_font
            cell.fill = total_fill
            cell.border = thin_border
            if col_idx == 2:
                cell.number_format = '#,##0.00'

        for i, w in enumerate([12, 16, 10, 10], 1):
            ws1.column_dimensions[chr(64 + i)].width = w
        ws1.freeze_panes = 'A2'

        ws2 = wb.create_sheet("线路营收")
        r_headers = ['线路名称', '目的地', '类别', '订单数', '营收金额', '出游人数']
        for col_idx, h in enumerate(r_headers, 1):
            cell = ws2.cell(row=1, column=col_idx, value=h)
            cell.fill = header_fill
            cell.font = header_font
            cell.alignment = Alignment(horizontal='center')
            cell.border = thin_border

        for row_idx, r in enumerate(by_route, 2):
            vals = [r.get('route_name', ''), r.get('destination', ''), r.get('category', ''),
                    int(r.get('order_count', 0)), float(r.get('revenue', 0)), int(r.get('people_total', 0))]
            for col_idx, v in enumerate(vals, 1):
                cell = ws2.cell(row=row_idx, column=col_idx, value=v)
                cell.font = cell_font
                cell.border = thin_border
                if col_idx == 5:
                    cell.number_format = '#,##0.00'

        for i, w in enumerate([25, 15, 10, 10, 16, 10], 1):
            ws2.column_dimensions[chr(64 + i)].width = w
        ws2.freeze_panes = 'A2'

        output = io.BytesIO()
        wb.save(output)
        output.seek(0)

        filename = f"营收报表_{year}_{datetime.date.today().strftime('%Y%m%d')}.xlsx"
        return send_file(output, as_attachment=True, download_name=filename,
                         mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
    except Exception as e:
        return safe_error(e)

@app.route('/api/admin/export/reviews', methods=['GET'])
@admin_required
def api_admin_export_reviews():
    try:
        from openpyxl import Workbook
        from openpyxl.styles import Font, Alignment, PatternFill, Border, Side

        reviews = db.execute_query(
            """SELECT rv.REVIEW_ID, u.USERNAME, u.REAL_NAME, r.ROUTE_NAME,
                      rv.RATING, rv.SCORE_SCENERY, rv.SCORE_SERVICE, rv.SCORE_TRANSPORT,
                      rv.SCORE_ACCOMMODATION, rv.SCORE_FOOD, rv.CONTENT, rv.STATUS, rv.CREATE_TIME
               FROM T_REVIEWS rv
               JOIN T_USERS u ON rv.USER_ID = u.USER_ID
               JOIN T_ROUTES r ON rv.ROUTE_ID = r.ROUTE_ID
               ORDER BY rv.CREATE_TIME DESC"""
        )

        wb = Workbook()
        ws = wb.active
        ws.title = "评价数据"

        headers = ['评价ID', '用户名', '真实姓名', '线路名称', '总评分',
                    '景观评分', '服务评分', '交通评分', '住宿评分', '餐饮评分',
                    '评价内容', '状态', '评价时间']
        header_fill = PatternFill(start_color='1F4E79', end_color='1F4E79', fill_type='solid')
        header_font = Font(name='微软雅黑', size=11, bold=True, color='FFFFFF')
        cell_font = Font(name='微软雅黑', size=10)
        thin_border = Border(
            left=Side(style='thin'), right=Side(style='thin'),
            top=Side(style='thin'), bottom=Side(style='thin')
        )

        for col_idx, h in enumerate(headers, 1):
            cell = ws.cell(row=1, column=col_idx, value=h)
            cell.fill = header_fill
            cell.font = header_font
            cell.alignment = Alignment(horizontal='center')
            cell.border = thin_border

        for row_idx, rv in enumerate(reviews, 2):
            vals = [
                rv.get('review_id'), rv.get('username', ''), rv.get('real_name', ''),
                rv.get('route_name', ''), rv.get('rating', 0),
                float(rv.get('score_scenery', 0) or 0), float(rv.get('score_service', 0) or 0),
                float(rv.get('score_transport', 0) or 0), float(rv.get('score_accommodation', 0) or 0),
                float(rv.get('score_food', 0) or 0),
                rv.get('content', ''), '显示' if rv.get('status') == 1 else '隐藏',
                str(rv.get('create_time', '')) if rv.get('create_time') else ''
            ]
            for col_idx, v in enumerate(vals, 1):
                cell = ws.cell(row=row_idx, column=col_idx, value=v)
                cell.font = cell_font
                cell.border = thin_border

        col_widths = [8, 12, 12, 25, 8, 8, 8, 8, 8, 8, 40, 6, 20]
        for i, w in enumerate(col_widths, 1):
            ws.column_dimensions[chr(64 + i)].width = w
        ws.auto_filter.ref = ws.dimensions
        ws.freeze_panes = 'A2'

        output = io.BytesIO()
        wb.save(output)
        output.seek(0)

        filename = f"评价导出_{datetime.date.today().strftime('%Y%m%d')}.xlsx"
        return send_file(output, as_attachment=True, download_name=filename,
                         mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
    except Exception as e:
        return safe_error(e)

# ============================================================
# 启动应用
# ============================================================
if __name__ == '__main__':
    app.run(host=HOST, port=PORT, debug=DEBUG)
