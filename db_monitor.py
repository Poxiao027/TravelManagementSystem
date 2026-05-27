import oracledb
import time
import os

oracledb.init_oracle_client(lib_dir=r"D:\app\instantclient_19_25")
conn = oracledb.connect(user='system', password='204630', dsn='localhost:1521/orcl')

def q(sql):
    cur = conn.cursor()
    cur.execute(sql)
    return cur.fetchall(), [d[0] for d in cur.description]

def compact(title, sql, cols):
    rows, _ = q(sql)
    print(f"\n  {title}")
    if not rows:
        print("    (无数据)")
        return
    w = 16
    header = "".join(f"{c:<{w}}" for c in cols)
    print(f"    {header}")
    print(f"    {'-'*len(header)}")
    for row in rows:
        line = "".join(f"{str(v) if v is not None else '':<{w}}" for v in row)
        print(f"    {line}")

def snapshot():
    os.system('cls' if os.name == 'nt' else 'clear')
    print("=" * 72)
    print("   旅行社旅游管理系统 - Oracle数据库监控 (11张表)  按Enter刷新/q退出")
    print("=" * 72)

    print("\n  ─── 基础数据 ────────────────────────────────────────────")

    compact("T_USERS 用户 (最新3条)",
            "SELECT * FROM (SELECT user_id, username, real_name, role, status FROM t_users ORDER BY user_id DESC) WHERE ROWNUM<=3",
            ['ID', '用户名', '姓名', '角色', '状态'])

    compact("T_ATTRACTIONS 景点 (最新3条)",
            "SELECT * FROM (SELECT attraction_id, attraction_name, city, category, ticket_price FROM t_attractions ORDER BY attraction_id DESC) WHERE ROWNUM<=3",
            ['ID', '景点名', '城市', '类别', '票价'])

    compact("T_HOTELS 酒店 (最新3条)",
            "SELECT * FROM (SELECT hotel_id, hotel_name, city, star_level, rating FROM t_hotels ORDER BY hotel_id DESC) WHERE ROWNUM<=3",
            ['ID', '酒店名', '城市', '星级', '评分'])

    compact("T_ROOM_TYPES 房型 (最新3条)",
            "SELECT * FROM (SELECT room_type_id, hotel_id, room_name, price, available_rooms FROM t_room_types ORDER BY room_type_id DESC) WHERE ROWNUM<=3",
            ['ID', '酒店ID', '房型名', '价格/晚', '可用数'])

    compact("T_ROUTES 线路 (最新3条)",
            "SELECT * FROM (SELECT route_id, route_name, destination, days, price, discount_price FROM t_routes ORDER BY route_id DESC) WHERE ROWNUM<=3",
            ['ID', '线路名', '目的地', '天数', '原价', '优惠价'])

    print("\n  ─── 关联与业务 ──────────────────────────────────────────")

    compact("T_ROUTE_ATTRACTIONS 线路-景点 (最新3条)",
            "SELECT * FROM (SELECT id, route_id, attraction_id, day_number, visit_order FROM t_route_attractions ORDER BY id DESC) WHERE ROWNUM<=3",
            ['ID', '线路ID', '景点ID', '第几天', '游览顺序'])

    compact("T_ROUTE_HOTELS 线路-酒店 (最新3条)",
            "SELECT * FROM (SELECT id, route_id, hotel_id, day_number, nights FROM t_route_hotels ORDER BY id DESC) WHERE ROWNUM<=3",
            ['ID', '线路ID', '酒店ID', '第几天', '晚数'])

    compact("T_TOUR_GROUPS 旅游团 (最新5条)",
            "SELECT * FROM (SELECT tg.group_id, rt.route_name, to_char(tg.departure_date,'MM-DD') dep, tg.current_people, tg.max_people, tg.status FROM t_tour_groups tg JOIN t_routes rt ON tg.route_id=rt.route_id ORDER BY tg.group_id DESC) WHERE ROWNUM<=5",
            ['团次ID', '线路', '出发', '已报名', '最大', '状态'])

    compact("T_ORDERS 订单 (最新5条)",
            "SELECT * FROM (SELECT order_id, order_no, user_real_name, total_amount, order_status, to_char(create_time,'MM-DD HH24:MI') FROM v_order_detail ORDER BY order_id DESC) WHERE ROWNUM<=5",
            ['ID', '订单号', '用户', '金额', '状态', '创建时间'])

    compact("T_ORDER_TOURISTS 订单游客 (最新3条)",
            "SELECT * FROM (SELECT tourist_id, order_id, tourist_name, gender, is_child FROM t_order_tourists ORDER BY tourist_id DESC) WHERE ROWNUM<=3",
            ['游客ID', '订单ID', '姓名', '性别', '儿童'])

    compact("T_REVIEWS 评价 (最新5条)",
            "SELECT * FROM (SELECT r.review_id, u.real_name, rt.route_name, r.rating, substr(r.content,1,10) FROM t_reviews r JOIN t_users u ON r.user_id=u.user_id JOIN t_routes rt ON r.route_id=rt.route_id ORDER BY r.review_id DESC) WHERE ROWNUM<=5",
            ['ID', '用户', '线路', '评分', '评价'])

    print("\n  ─── 各表记录数统计 ──────────────────────────────────────")
    rows, _ = q(
        "SELECT (SELECT count(*) FROM t_users), (SELECT count(*) FROM t_attractions), "
        "(SELECT count(*) FROM t_hotels), (SELECT count(*) FROM t_room_types), "
        "(SELECT count(*) FROM t_routes), (SELECT count(*) FROM t_route_attractions), "
        "(SELECT count(*) FROM t_route_hotels), (SELECT count(*) FROM t_tour_groups), "
        "(SELECT count(*) FROM t_orders), (SELECT count(*) FROM t_order_tourists), "
        "(SELECT count(*) FROM t_reviews) FROM dual"
    )
    labels = ['用户', '景点', '酒店', '房型', '线路', '线路景点', '线路酒店', '旅游团', '订单', '游客', '评价']
    if rows:
        vals = rows[0]
        line1 = "".join(f"{l:<8}" for l in labels)
        line2 = "".join(f"{v:<8}" for v in vals)
        print(f"    {line1}")
        print(f"    {line2}")

    print(f"\n  刷新时间: {time.strftime('%H:%M:%S')}")

try:
    while True:
        snapshot()
        cmd = input()
        if cmd.strip().lower() == 'q':
            break
except KeyboardInterrupt:
    pass
print("\n监控已停止")
conn.close()
