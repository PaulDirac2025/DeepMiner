"""
数据库配置文件
"""

DB_CONFIG = {
    'host': 'localhost',
    'port': 3306,
    'user': 'root',
    'password': 'your_password',  # 请修改为实际密码
    'database': 'financial_report',
    'charset': 'utf8mb4'
}

# 只读账号配置（供任务二、三使用）
DB_CONFIG_READONLY = {
    'host': 'localhost',
    'port': 3306,
    'user': 'reader',
    'password': 'reader123',
    'database': 'financial_report',
    'charset': 'utf8mb4'
}
