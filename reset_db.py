import os
import sqlite3
from app import app, db, init_db

db_path = 'bus_system.db'
instance_path = os.path.join('instance', 'bus_system.db')

if os.path.exists(db_path):
    os.remove(db_path)
    print(f'已删除数据库文件: {db_path}')

if os.path.exists(instance_path):
    os.remove(instance_path)
    print(f'已删除数据库文件: {instance_path}')

with app.app_context():
    db.create_all()
    print('数据库表已创建')

print('数据库重置完成！')
print('请重新运行 python app.py')
