import sys
sys.path.insert(0, '.')
import db
import random
from werkzeug.security import generate_password_hash

print("=== 添加更多用户 ===")
existing_users = db.execute_query("SELECT USER_ID, USERNAME FROM T_USERS WHERE ROLE = 'CUSTOMER'")
existing_usernames = set(u['username'] for u in existing_users)
print(f"Existing customers: {len(existing_users)}")

new_users_data = [
    ('wangfang', '王芳', '13900001001', 'wangfang@email.com'),
    ('liming', '李明', '13900001002', 'liming@email.com'),
    ('zhaowei', '赵伟', '13900001003', 'zhaowei@email.com'),
    ('sunli', '孙丽', '13900001004', 'sunli@email.com'),
    ('zhoujun', '周军', '13900001005', 'zhoujun@email.com'),
    ('wuqiang', '吴强', '13900001006', 'wuqiang@email.com'),
    ('chenxia', '陈霞', '13900001007', 'chenxia@email.com'),
    ('yanghua', '杨华', '13900001008', 'yanghua@email.com'),
    ('huangping', '黄平', '13900001009', 'huangping@email.com'),
    ('xujie', '徐杰', '13900001010', 'xujie@email.com'),
    ('malin', '马林', '13900001011', 'malin@email.com'),
    ('gaoyan', '高燕', '13900001012', 'gaoyan@email.com'),
    ('linyu', '林宇', '13900001013', 'linyu@email.com'),
    ('hexin', '何欣', '13900001014', 'hexin@email.com'),
    ('dengke', '邓科', '13900001015', 'dengke@email.com'),
]

pwd_hash = generate_password_hash('123456')
created = 0
for uname, realname, phone, email in new_users_data:
    if uname in existing_usernames:
        continue
    try:
        uid = db.execute_one("SELECT SEQ_USERS.NEXTVAL AS ID FROM DUAL")['id']
        db.execute_update(
            "INSERT INTO T_USERS (USER_ID, USERNAME, PASSWORD, REAL_NAME, PHONE, EMAIL, ROLE) VALUES (:1, :2, :3, :4, :5, :6, 'CUSTOMER')",
            [uid, uname, pwd_hash, realname, phone, email]
        )
        created += 1
    except Exception as e:
        print(f"  Create {uname}: {e}")

print(f"Created {created} new users")

print("\n=== 为新用户创建订单 ===")
users = db.execute_query("SELECT USER_ID FROM T_USERS WHERE ROLE = 'CUSTOMER'")
groups = db.execute_query("SELECT GROUP_ID, ROUTE_ID FROM T_TOUR_GROUPS WHERE STATUS IN ('RECRUITING','FULL')")
statuses = ['PAID', 'CONFIRMED', 'COMPLETED', 'CANCELLED', 'REFUNDED']
status_weights = [15, 25, 45, 10, 5]

new_orders = 0
for uid_row in users:
    uid = uid_row['user_id']
    num_orders = random.randint(1, 4)
    for _ in range(num_orders):
        grp = random.choice(groups)
        people = random.randint(1, 5)
        amount = people * random.randint(800, 6000)
        status = random.choices(statuses, weights=status_weights, k=1)[0]
        days_ago = random.randint(1, 90)
        try:
            oid = db.execute_one("SELECT SEQ_ORDERS.NEXTVAL AS ID FROM DUAL")['id']
            order_no = f"ORD{oid:06d}"
            pay_method = random.choice(['ALIPAY', 'WECHAT', 'BANK_CARD'])
            db.execute_update(
                """INSERT INTO T_ORDERS (ORDER_ID, ORDER_NO, USER_ID, GROUP_ID, PEOPLE_COUNT, TOTAL_AMOUNT,
                   CONTACT_NAME, CONTACT_PHONE, ORDER_STATUS, PAY_METHOD, CREATE_TIME, PAY_TIME)
                   VALUES (:1, :2, :3, :4, :5, :6, :7, :8, :9, :10, SYSDATE - :11, SYSDATE - :11 + INTERVAL '5' MINUTE)""",
                [oid, order_no, uid, grp['group_id'], people, amount,
                 f"联系人{oid}", f"139{oid:08d}", status, pay_method, days_ago]
            )
            new_orders += 1
        except Exception as e:
            pass

print(f"Created {new_orders} new orders")

print("\n=== 为未评价的已支付订单添加评价 ===")
paid_orders = db.execute_query(
    """SELECT o.ORDER_ID, o.USER_ID, tg.ROUTE_ID
       FROM T_ORDERS o
       JOIN T_TOUR_GROUPS tg ON o.GROUP_ID = tg.GROUP_ID
       WHERE o.ORDER_STATUS IN ('PAID','CONFIRMED','COMPLETED')"""
)
reviewed = db.execute_query("SELECT DISTINCT ORDER_ID FROM T_REVIEWS")
reviewed_ids = set(r['order_id'] for r in reviewed)
print(f"Paid orders: {len(paid_orders)}, Already reviewed: {len(reviewed_ids)}")

review_contents = [
    "行程安排非常合理，导游服务热情周到，住宿条件超出预期！",
    "整体体验不错，景点很美，就是交通时间有点长。",
    "非常满意这次旅行，导游讲解很专业，学到了很多历史文化知识。",
    "酒店环境很好，餐饮也很地道，下次还会选择这个线路。",
    "性价比很高的一次旅行，推荐给大家！",
    "导游很负责，行程中照顾到了每个人的需求，非常贴心。",
    "风景如画，服务到位，唯一不足是天气不太好影响了观景。",
    "第一次跟团游体验这么好，导游和司机都很专业。",
    "住宿和餐饮都很满意，景点选择也很好，值得再来。",
    "整体行程紧凑但不累，导游幽默风趣，一路欢声笑语。",
    "服务态度一流，特别是导游的讲解让景点更加生动有趣。",
    "交通安排合理，没有赶路的感觉，很休闲的旅行方式。",
    "酒店位置优越，房间干净整洁，早餐品种丰富。",
    "这次旅行让我对跟团游改观了，专业的事交给专业的人。",
    "导游推荐的当地美食太棒了，光是为了吃也值得来一趟！",
    "行程设计很用心，每个景点都有充足的游览时间。",
    "住宿条件比预期好很多，特别是第二晚的温泉酒店太赞了。",
    "导游对当地文化了解很深，讲解引人入胜。",
    "交通很方便，大巴舒适，司机驾驶平稳。",
    "唯一遗憾是时间太短，很多地方还想多待一会儿。",
    "五天行程满满当当，每天都充满惊喜，强烈推荐！",
    "导游小王特别专业，对每个景点都能讲出有趣的故事。",
    "酒店早餐种类丰富，中西方都有，很贴心。",
    "行程节奏把握得很好，老人小孩都能跟上。",
    "价格虽然不便宜，但体验确实值这个价。",
    "第二次走这条线路了，每次都有不同的感受。",
    "导游帮我们拍了很多好看的照片，服务超预期！",
    "交通很舒适，大巴宽敞干净，长途也不累。",
    "景点选择很有代表性，不走回头路，安排合理。",
    "餐饮安排很用心，每顿都有当地特色菜。",
]

new_reviews = 0
for order in paid_orders:
    if order['order_id'] in reviewed_ids:
        continue
    rating = random.choices([3, 4, 5], weights=[10, 30, 60])[0]
    content = random.choice(review_contents)
    scores = [round(random.uniform(3.5, 5.0), 1) for _ in range(5)]
    days_ago = random.randint(1, 60)
    try:
        rid = db.execute_one("SELECT SEQ_REVIEWS.NEXTVAL AS ID FROM DUAL")['id']
        db.execute_update(
            """INSERT INTO T_REVIEWS (REVIEW_ID, ORDER_ID, USER_ID, ROUTE_ID, RATING, CONTENT,
               SCORE_SCENERY, SCORE_SERVICE, SCORE_TRANSPORT, SCORE_ACCOMMODATION, SCORE_FOOD,
               STATUS, CREATE_TIME)
               VALUES (:1, :2, :3, :4, :5, :6, :7, :8, :9, :10, :11, 1, SYSDATE - :12)""",
            [rid, order['order_id'], order['user_id'], order['route_id'],
             rating, content] + scores + [days_ago]
        )
        new_reviews += 1
    except Exception as e:
        pass

print(f"Created {new_reviews} new reviews")

print("\n=== 更新导游带团数 ===")
guides = db.execute_query("SELECT GUIDE_ID FROM T_GUIDES")
for guide in guides:
    try:
        cnt = db.execute_one("SELECT COUNT(*) AS CNT FROM T_TOUR_GROUPS WHERE GUIDE_ID = :1", [guide['guide_id']])
        if cnt:
            db.execute_update("UPDATE T_GUIDES SET TOTAL_GROUPS = :1 WHERE GUIDE_ID = :2", [cnt['cnt'], guide['guide_id']])
    except:
        pass

print("\n=== 最终统计 ===")
user_cnt = db.execute_one("SELECT COUNT(*) AS CNT FROM T_USERS WHERE ROLE='CUSTOMER'")['cnt']
order_cnt = db.execute_one("SELECT COUNT(*) AS CNT FROM T_ORDERS")['cnt']
paid_cnt = db.execute_one("SELECT COUNT(*) AS CNT FROM T_ORDERS WHERE ORDER_STATUS IN ('PAID','CONFIRMED','COMPLETED')")['cnt']
review_cnt = db.execute_one("SELECT COUNT(*) AS CNT FROM T_REVIEWS")['cnt']
total_sales = db.execute_one("SELECT NVL(SUM(TOTAL_AMOUNT),0) AS V FROM T_ORDERS WHERE ORDER_STATUS IN ('PAID','CONFIRMED','COMPLETED')")['v']
print(f"Customers: {user_cnt}")
print(f"Total orders: {order_cnt}")
print(f"Paid orders: {paid_cnt}")
print(f"Reviews: {review_cnt}")
print(f"Total revenue: ¥{float(total_sales):,.0f}")
print("\nDone!")
