import oracledb
import datetime
import logging
from decimal import Decimal
from config import ORACLE_CONFIG

logger = logging.getLogger(__name__)

_pool = None

def _get_pool():
    global _pool
    if _pool is None:
        _pool = oracledb.create_pool(
            user=ORACLE_CONFIG['user'],
            password=ORACLE_CONFIG['password'],
            dsn=ORACLE_CONFIG['dsn'],
            min=ORACLE_CONFIG.get('pool_min', 2),
            max=ORACLE_CONFIG.get('pool_max', 10),
            increment=ORACLE_CONFIG.get('pool_increment', 1),
            getmode=oracledb.POOL_GETMODE_TIMEDWAIT
        )
        logger.info("数据库连接池已创建")
    return _pool

def _convert_value(val):
    if val is None:
        return None
    if isinstance(val, oracledb.LOB):
        return val.read()
    if isinstance(val, Decimal):
        if val % 1 == 0:
            return int(val)
        return float(val)
    if isinstance(val, datetime.datetime):
        return val.strftime('%Y-%m-%d %H:%M:%S')
    if isinstance(val, datetime.date):
        return val.strftime('%Y-%m-%d')
    return val

def _convert_row(columns, row):
    return {col: _convert_value(val) for col, val in zip(columns, row)}

def _strip_rn(row):
    if isinstance(row, dict):
        row.pop('rn', None)
    return row

def get_connection():
    return _get_pool().acquire()

def execute_query(sql, params=None):
    conn = get_connection()
    try:
        cursor = conn.cursor()
        if params:
            cursor.execute(sql, params)
        else:
            cursor.execute(sql)
        columns = [col[0].lower() for col in cursor.description]
        results = [_strip_rn(_convert_row(columns, row)) for row in cursor.fetchall()]
        cursor.close()
        return results
    finally:
        conn.close()

def execute_one(sql, params=None):
    conn = get_connection()
    try:
        cursor = conn.cursor()
        if params:
            cursor.execute(sql, params)
        else:
            cursor.execute(sql)
        columns = [col[0].lower() for col in cursor.description]
        row = cursor.fetchone()
        cursor.close()
        if row:
            return _strip_rn(_convert_row(columns, row))
        return None
    finally:
        conn.close()

def execute_insert(sql, params=None):
    conn = get_connection()
    try:
        cursor = conn.cursor()
        if params:
            cursor.execute(sql, params)
        else:
            cursor.execute(sql)
        conn.commit()
        rowcount = cursor.rowcount
        cursor.close()
        return rowcount
    except Exception as e:
        conn.rollback()
        raise e
    finally:
        conn.close()

def execute_insert_return_id(sql, params=None, seq_name=None):
    conn = get_connection()
    try:
        cursor = conn.cursor()
        if params:
            cursor.execute(sql, params)
        else:
            cursor.execute(sql)
        if seq_name:
            cursor.execute(f"SELECT {seq_name}.CURRVAL FROM DUAL")
            result = cursor.fetchone()
            conn.commit()
            cursor.close()
            return result[0] if result else None
        conn.commit()
        rowcount = cursor.rowcount
        cursor.close()
        return rowcount
    except Exception as e:
        conn.rollback()
        raise e
    finally:
        conn.close()

def execute_update(sql, params=None):
    conn = get_connection()
    try:
        cursor = conn.cursor()
        if params:
            cursor.execute(sql, params)
        else:
            cursor.execute(sql)
        conn.commit()
        rowcount = cursor.rowcount
        cursor.close()
        return rowcount
    except Exception as e:
        conn.rollback()
        raise e
    finally:
        conn.close()

def execute_procedure(proc_name, params=None):
    conn = get_connection()
    try:
        cursor = conn.cursor()
        if params:
            cursor.callproc(proc_name, params)
        else:
            cursor.callproc(proc_name)
        conn.commit()
        cursor.close()
    except Exception as e:
        conn.rollback()
        raise e
    finally:
        conn.close()

def execute_transaction(operations):
    conn = get_connection()
    try:
        cursor = conn.cursor()
        results = []
        for sql, params in operations:
            if params:
                cursor.execute(sql, params)
            else:
                cursor.execute(sql)
            results.append(cursor.rowcount)
        conn.commit()
        cursor.close()
        return results
    except Exception as e:
        conn.rollback()
        raise e
    finally:
        conn.close()
