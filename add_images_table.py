import sys
sys.path.insert(0, '.')
import db

print("=== 创建图片表 T_IMAGES ===")
try:
    db.execute_update("""
        CREATE TABLE T_IMAGES (
            IMAGE_ID     NUMBER PRIMARY KEY,
            REF_TYPE     VARCHAR2(20) NOT NULL,
            REF_ID       NUMBER NOT NULL,
            IMAGE_URL    VARCHAR2(500) NOT NULL,
            IMAGE_TYPE   VARCHAR2(20) DEFAULT 'GALLERY',
            SORT_ORDER   NUMBER DEFAULT 0,
            CREATE_TIME  DATE DEFAULT SYSDATE
        )
    """)
    print("  T_IMAGES created OK")
except Exception as e:
    print(f"  T_IMAGES: {e}")

try:
    db.execute_update("""
        CREATE SEQUENCE SEQ_IMAGES START WITH 1 INCREMENT BY 1 NOCACHE NOCYCLE
    """)
    print("  SEQ_IMAGES created OK")
except Exception as e:
    print(f"  SEQ_IMAGES: {e}")

try:
    db.execute_update("""
        CREATE OR REPLACE TRIGGER TRG_IMAGES_ID
        BEFORE INSERT ON T_IMAGES
        FOR EACH ROW
        BEGIN
            IF :NEW.IMAGE_ID IS NULL THEN
                SELECT SEQ_IMAGES.NEXTVAL INTO :NEW.IMAGE_ID FROM DUAL;
            END IF;
        END;
    """)
    print("  TRG_IMAGES_ID created OK")
except Exception as e:
    print(f"  TRG_IMAGES_ID: {e}")

try:
    db.execute_update("CREATE INDEX IDX_IMAGES_REF ON T_IMAGES(REF_TYPE, REF_ID)")
    print("  IDX_IMAGES_REF created OK")
except Exception as e:
    print(f"  IDX_IMAGES_REF: {e}")

print("\n=== 给评价表添加图片字段 ===")
try:
    db.execute_update("ALTER TABLE T_REVIEWS ADD IMAGES VARCHAR2(2000)")
    print("  T_REVIEWS.IMAGES added OK")
except Exception as e:
    print(f"  T_REVIEWS.IMAGES: {e}")

print("\nDone!")
