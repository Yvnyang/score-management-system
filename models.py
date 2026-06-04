from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash, check_password_hash

db = SQLAlchemy()

# 用户表：0管理员 1教师 2学生
class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    password_hash = db.Column(db.String(120), nullable=False)
    role = db.Column(db.Integer, nullable=False)
    class_name = db.Column(db.String(50), default="未分配班级")

    def set_pwd(self, password):
        self.password_hash = generate_password_hash(password)

    def check_pwd(self, password):
        return check_password_hash(self.password_hash, password)

# 课程表
class Course(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    course_name = db.Column(db.String(50), unique=True, nullable=False)
    teacher_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    teacher = db.relationship('User', backref='courses')

# 成绩表
class Score(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    course_id = db.Column(db.Integer, db.ForeignKey('course.id'))
    score = db.Column(db.Float, nullable=False)
    student = db.relationship('User', backref='scores')
    course = db.relationship('Course', backref='scores')