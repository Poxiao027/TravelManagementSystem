"""
数据库初始化脚本 - 读取SQL文件并执行
"""
import oracledb
from config import ORACLE_CONFIG  # config.py 中已初始化 Oracle Client
import os
import re

def parse_sql(sql_content):
    """
    解析SQL文件，正确处理：
    1. PL/SQL块（以独立一行的 / 结尾）
    2. 普通SQL语句（以 ; 结尾）
    3. 注释行（以 -- 开头）
    """
    statements = []
    lines = sql_content.split('\n')

    current_stmt = []
    in_plsql = False  # 是否在PL/SQL块中

    for line in lines:
        stripped = line.strip()

        # 空行：如果是PL/SQL块中则保留，否则跳过
        if not stripped:
            if in_plsql:
                current_stmt.append(line)
            continue

        # 纯注释行（不在PL/SQL块中时跳过）
        if stripped.startswith('--') and not in_plsql:
            continue

        # 检测PL/SQL块开始
        if re.match(r'\s*CREATE\s+(OR\s+REPLACE\s+)?(PROCEDURE|FUNCTION|TRIGGER|PACKAGE)', stripped, re.IGNORECASE):
            in_plsql = True
            current_stmt.append(line)
            continue

        # PL/SQL块结束标志：单独一行的 /
        if in_plsql and stripped == '/':
            stmt = '\n'.join(current_stmt).strip()
            if stmt:
                statements.append(stmt)
            current_stmt = []
            in_plsql = False
            continue

        # PL/SQL块中的行
        if in_plsql:
            current_stmt.append(line)
            continue

        # 普通SQL语句
        current_stmt.append(line)
        if stripped.endswith(';'):
            stmt = '\n'.join(current_stmt).strip()
            # 去掉末尾分号
            stmt = stmt[:-1].strip()
            if stmt and not stmt.startswith('--'):
                statements.append(stmt)
            current_stmt = []

    # 处理最后可能残留的语句
    if current_stmt:
        stmt = '\n'.join(current_stmt).strip()
        if stmt and not stmt.startswith('--'):
            if stmt.endswith(';'):
                stmt = stmt[:-1].strip()
            statements.append(stmt)

    return statements


def init_database():
    """初始化数据库"""
    sql_file = os.path.join(os.path.dirname(__file__), 'sql', 'init.sql')

    if not os.path.exists(sql_file):
        print(f"SQL文件不存在: {sql_file}")
        return

    with open(sql_file, 'r', encoding='utf-8') as f:
        sql_content = f.read()

    statements = parse_sql(sql_content)
    print(f"共解析出 {len(statements)} 条SQL语句")

    try:
        print("正在连接Oracle数据库...")
        conn = oracledb.connect(
            user=ORACLE_CONFIG['user'],
            password=ORACLE_CONFIG['password'],
            dsn=ORACLE_CONFIG['dsn']
        )
        cursor = conn.cursor()
        print("数据库连接成功！")

        # 先清理已有的数据库对象
        print("正在清理已有的数据库对象...")
        cleanup_sqls = [
            "DROP SEQUENCE SEQ_ORDER_NO",
            "DROP SEQUENCE SEQ_USERS",
            "DROP SEQUENCE SEQ_ATTRACTIONS",
            "DROP SEQUENCE SEQ_HOTELS",
            "DROP SEQUENCE SEQ_ROOM_TYPES",
            "DROP SEQUENCE SEQ_ROUTES",
            "DROP SEQUENCE SEQ_ROUTE_ATTRACTIONS",
            "DROP SEQUENCE SEQ_ROUTE_HOTELS",
            "DROP SEQUENCE SEQ_TOUR_GROUPS",
            "DROP SEQUENCE SEQ_ORDERS",
            "DROP SEQUENCE SEQ_ORDER_TOURISTS",
            "DROP SEQUENCE SEQ_REVIEWS",
            "DROP VIEW V_ROUTE_DETAIL",
            "DROP VIEW V_ORDER_DETAIL",
            "DROP VIEW V_HOTEL_DETAIL",
            "DROP TABLE T_ORDER_TOURISTS",
            "DROP TABLE T_REVIEWS",
            "DROP TABLE T_ORDERS",
            "DROP TABLE T_TOUR_GROUPS",
            "DROP TABLE T_ROUTE_HOTELS",
            "DROP TABLE T_ROUTE_ATTRACTIONS",
            "DROP TABLE T_ROUTES",
            "DROP TABLE T_ROOM_TYPES",
            "DROP TABLE T_HOTELS",
            "DROP TABLE T_ATTRACTIONS",
            "DROP TABLE T_USERS",
            "DROP PROCEDURE SP_CREATE_ORDER",
            "DROP PROCEDURE SP_PAY_ORDER",
            "DROP PROCEDURE SP_CANCEL_ORDER",
            "DROP FUNCTION FN_ROUTE_SALES",
        ]
        for sql in cleanup_sqls:
            try:
                cursor.execute(sql)
            except:
                pass
        conn.commit()
        print("清理完成！")

        success_count = 0
        error_count = 0

        for i, stmt in enumerate(statements):
            stmt = stmt.strip()
            if not stmt:
                continue
            try:
                cursor.execute(stmt)
                conn.commit()
                success_count += 1
                preview = stmt[:80].replace('\n', ' ').strip()
                print(f"  [{success_count}] 执行成功: {preview}...")
            except Exception as e:
                error_count += 1
                preview = stmt[:80].replace('\n', ' ').strip()
                print(f"  [错误] {preview}...")
                print(f"        错误信息: {str(e)}")
                conn.rollback()

        cursor.close()
        conn.close()

        print(f"\n初始化完成！成功: {success_count}, 失败: {error_count}")

    except Exception as e:
        print(f"数据库连接失败: {str(e)}")
        print("请检查config.py中的数据库配置是否正确。")

if __name__ == '__main__':
    init_database()
