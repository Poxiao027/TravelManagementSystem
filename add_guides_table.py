import sys
sys.path.insert(0, '.')
import db

print("=== 创建导游表 T_GUIDES ===")
try:
    db.execute_update("""
        CREATE TABLE T_GUIDES (
            GUIDE_ID       NUMBER PRIMARY KEY,
            GUIDE_NAME     VARCHAR2(50) NOT NULL,
            GENDER         VARCHAR2(4),
            PHONE          VARCHAR2(20),
            AVATAR_URL     VARCHAR2(500),
            CERT_NO        VARCHAR2(50),
            SPECIALTY      VARCHAR2(200),
            INTRODUCTION   VARCHAR2(2000),
            EXPERIENCE     NUMBER DEFAULT 0,
            LANGUAGE       VARCHAR2(200),
            RATING         NUMBER(3,1) DEFAULT 5.0,
            TOTAL_GROUPS   NUMBER DEFAULT 0,
            STATUS         NUMBER(1) DEFAULT 1,
            CREATE_TIME    DATE DEFAULT SYSDATE
        )
    """)
    print("  T_GUIDES created OK")
except Exception as e:
    print(f"  T_GUIDES: {e}")

try:
    db.execute_update("CREATE SEQUENCE SEQ_GUIDES START WITH 1 INCREMENT BY 1 NOCACHE NOCYCLE")
    print("  SEQ_GUIDES created OK")
except Exception as e:
    print(f"  SEQ_GUIDES: {e}")

try:
    db.execute_update("""
        CREATE OR REPLACE TRIGGER TRG_GUIDES_ID
        BEFORE INSERT ON T_GUIDES
        FOR EACH ROW
        BEGIN
            IF :NEW.GUIDE_ID IS NULL THEN
                SELECT SEQ_GUIDES.NEXTVAL INTO :NEW.GUIDE_ID FROM DUAL;
            END IF;
        END;
    """)
    print("  TRG_GUIDES_ID created OK")
except Exception as e:
    print(f"  TRG_GUIDES_ID: {e}")

print("\n=== 给旅游团表添加导游ID外键 ===")
try:
    db.execute_update("ALTER TABLE T_TOUR_GROUPS ADD GUIDE_ID NUMBER")
    print("  T_TOUR_GROUPS.GUIDE_ID added OK")
except Exception as e:
    print(f"  T_TOUR_GROUPS.GUIDE_ID: {e}")

try:
    db.execute_update("CREATE INDEX IDX_GROUPS_GUIDE ON T_TOUR_GROUPS(GUIDE_ID)")
    print("  IDX_GROUPS_GUIDE created OK")
except Exception as e:
    print(f"  IDX_GROUPS_GUIDE: {e}")

print("\n=== 给评价表添加五维评分字段 ===")
try:
    db.execute_update("ALTER TABLE T_REVIEWS ADD SCORE_SCENERY NUMBER(2,1) DEFAULT 5.0")
    print("  T_REVIEWS.SCORE_SCENERY added OK (景观评分)")
except Exception as e:
    print(f"  T_REVIEWS.SCORE_SCENERY: {e}")

try:
    db.execute_update("ALTER TABLE T_REVIEWS ADD SCORE_SERVICE NUMBER(2,1) DEFAULT 5.0")
    print("  T_REVIEWS.SCORE_SERVICE added OK (服务评分)")
except Exception as e:
    print(f"  T_REVIEWS.SCORE_SERVICE: {e}")

try:
    db.execute_update("ALTER TABLE T_REVIEWS ADD SCORE_TRANSPORT NUMBER(2,1) DEFAULT 5.0")
    print("  T_REVIEWS.SCORE_TRANSPORT added OK (交通评分)")
except Exception as e:
    print(f"  T_REVIEWS.SCORE_TRANSPORT: {e}")

try:
    db.execute_update("ALTER TABLE T_REVIEWS ADD SCORE_ACCOMMODATION NUMBER(2,1) DEFAULT 5.0")
    print("  T_REVIEWS.SCORE_ACCOMMODATION added OK (住宿评分)")
except Exception as e:
    print(f"  T_REVIEWS.SCORE_ACCOMMODATION: {e}")

try:
    db.execute_update("ALTER TABLE T_REVIEWS ADD SCORE_FOOD NUMBER(2,1) DEFAULT 5.0")
    print("  T_REVIEWS.SCORE_FOOD added OK (餐饮评分)")
except Exception as e:
    print(f"  T_REVIEWS.SCORE_FOOD: {e}")

print("\n=== 插入示例导游数据 ===")
guides = [
    ("李明辉", "男", "13800001001", "导游证D110001", "历史文化|古迹探访", "从业15年，资深历史文化导游，擅长故宫、长城等北京古迹讲解，曾获全国优秀导游称号。对明清历史有深入研究，讲解生动有趣。", 15, "中文|英语", 4.8, 120),
    ("王晓燕", "女", "13800001002", "导游证D510002", "自然风光|摄影之旅", "从业10年，热爱自然风光摄影，熟悉九寨沟、稻城亚丁等西部线路。多次带队深入藏区，对高原旅行有丰富经验。", 10, "中文|藏语基础", 4.9, 85),
    ("张伟强", "男", "13800001003", "导游证D330003", "海岛度假|水上运动", "从业8年，三亚当地金牌导游，熟悉海南各景点及水上项目。持有PADI潜水证，可带领浮潜体验。", 8, "中文|英语|日语基础", 4.7, 95),
    ("陈雅琪", "女", "13800001004", "导游证D510004", "美食文化|城市漫步", "从业6年，成都本地美食达人，熟悉川渝地区各类美食及文化景点。多次被游客评为最佳美食向导。", 6, "中文|英语", 4.9, 72),
    ("刘建国", "男", "13800001005", "导游证D320005", "园林建筑|江南文化", "从业12年，苏州园林专业讲解员，对江南园林建筑有独到见解。讲解细致入微，深受文化爱好者喜爱。", 12, "中文|英语|韩语基础", 4.8, 108),
    ("赵雪梅", "女", "13800001006", "导游证D530006", "民族风情|边境旅行", "从业9年，云南当地导游，熟悉大理、丽江、西双版纳等线路。对少数民族文化有深入了解，擅长组织互动体验活动。", 9, "中文|傣语基础|英语", 4.7, 88),
]

for g in guides:
    try:
        db.execute_insert(
            """INSERT INTO T_GUIDES (GUIDE_NAME, GENDER, PHONE, CERT_NO, SPECIALTY, INTRODUCTION, EXPERIENCE, LANGUAGE, RATING, TOTAL_GROUPS)
               VALUES (:1, :2, :3, :4, :5, :6, :7, :8, :9, :10)""",
            list(g)
        )
        print(f"  导游 {g[0]} inserted OK")
    except Exception as e:
        print(f"  导游 {g[0]}: {e}")

print("\n=== 更新旅游团关联导游 ===")
try:
    groups = db.execute_query("SELECT GROUP_ID, GUIDE_NAME FROM T_TOUR_GROUPS WHERE GUIDE_NAME IS NOT NULL")
    guide_map = {}
    all_guides = db.execute_query("SELECT GUIDE_ID, GUIDE_NAME FROM T_GUIDES")
    for g in all_guides:
        guide_map[g['guide_name']] = g['guide_id']
    for grp in groups:
        gid = guide_map.get(grp['guide_name'])
        if gid:
            db.execute_update("UPDATE T_TOUR_GROUPS SET GUIDE_ID = :1 WHERE GROUP_ID = :2", [gid, grp['group_id']])
    print(f"  Updated {len(groups)} tour groups with guide IDs")
except Exception as e:
    print(f"  Update guide IDs: {e}")

print("\n=== 更新已有评价的五维评分（随机） ===")
try:
    import random
    reviews = db.execute_query("SELECT REVIEW_ID FROM T_REVIEWS")
    for r in reviews:
        scores = [round(random.uniform(3.5, 5.0), 1) for _ in range(5)]
        db.execute_update(
            "UPDATE T_REVIEWS SET SCORE_SCENERY=:1, SCORE_SERVICE=:2, SCORE_TRANSPORT=:3, SCORE_ACCOMMODATION=:4, SCORE_FOOD=:5 WHERE REVIEW_ID=:6",
            scores + [r['review_id']]
        )
    print(f"  Updated {len(reviews)} reviews with 5-dimension scores")
except Exception as e:
    print(f"  Update review scores: {e}")

print("\nDone!")
