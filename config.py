import os
import oracledb
oracledb.init_oracle_client(lib_dir=r"D:\app\instantclient_19_25")

ORACLE_CONFIG = {
    'user': 'system',
    'password': '204630',
    'dsn': 'localhost:1521/orcl',
    'pool_min': 2,
    'pool_max': 10,
    'pool_increment': 1
}

_secret_file = os.path.join(os.path.dirname(os.path.abspath(__file__)), '.secret_key')
if os.path.exists(_secret_file):
    with open(_secret_file, 'r') as f:
        SECRET_KEY = f.read().strip()
else:
    SECRET_KEY = os.urandom(32).hex()
    with open(_secret_file, 'w') as f:
        f.write(SECRET_KEY)

DEBUG = True
HOST = '0.0.0.0'
PORT = 5000
