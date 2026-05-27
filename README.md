# 旅行社旅游管理系统

## 项目简介
基于 Oracle 数据库的旅行社旅游管理系统，采用 B/S 架构，前端使用现代化网页技术，后端使用 Python Flask 框架。

## 技术栈
- **前端**：HTML5 + CSS3 + JavaScript（响应式设计）
- **后端**：Python Flask
- **数据库**：Oracle Database

## 功能模块
1. **用户管理**：用户注册、登录、个人信息管理
2. **旅游线路管理**：线路的增删改查、线路分类
3. **景点管理**：景点信息管理、景点与线路关联
4. **酒店管理**：酒店信息管理、房型管理
5. **订单管理**：旅游订单的创建、查询、取消
6. **数据统计**：订单统计、收入分析

## 安装与运行

### 1. 安装依赖
```bash
pip install -r requirements.txt
```

### 2. 配置数据库
修改 `config.py` 中的数据库连接信息：
```python
ORACLE_CONFIG = {
    'user': 'your_username',
    'password': 'your_password',
    'dsn': 'localhost:1521/orcl'
}
```

### 3. 初始化数据库
```bash
python init_db.py
```

### 4. 运行项目
```bash
python app.py
```

访问 http://localhost:5000 即可使用系统。

## 项目结构
```
travel_system/
├── app.py              # 主应用入口
├── config.py           # 配置文件
├── init_db.py          # 数据库初始化脚本
├── requirements.txt    # 依赖列表
├── README.md           # 项目说明
├── static/             # 静态资源
│   ├── css/            # 样式文件
│   ├── js/             # JavaScript文件
│   └── images/         # 图片资源
├── templates/          # HTML模板
└── sql/                # SQL脚本
    └── init.sql        # 数据库建表脚本
```
