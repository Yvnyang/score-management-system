from flask import Flask, render_template, request, redirect, url_for, session, flash, make_response
from models import db, User, Course, Score
from flask_bootstrap import Bootstrap5
import pandas as pd
from io import BytesIO

app = Flask(__name__)
app.config['SECRET_KEY'] = 'score123456'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///score.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db.init_app(app)
Bootstrap5(app)

# 初始化数据库 & 默认管理员账号 admin / 123456
with app.app_context():
    db.create_all()
    if not User.query.filter_by(username='admin').first():
        admin = User(username='admin', role=0)
        admin.set_pwd("123456")
        db.session.add(admin)
        db.session.commit()

# ==================== 公共路由 ====================
@app.route('/', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form.get('username')
        pwd = request.form.get('password')
        role = int(request.form.get('role'))
        user = User.query.filter_by(username=username, role=role).first()
        if user and user.check_pwd(pwd):
            session['user_id'] = user.id
            session['role'] = user.role
            session['name'] = user.username
            if role == 0:
                return redirect(url_for('admin_home'))
            elif role == 1:
                return redirect(url_for('teacher_home'))
            else:
                return redirect(url_for('student_home'))
        else:
            flash("账号、密码或身份错误！")
    return render_template('login.html')

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('login'))

# 通用：修改密码（管理员/教师/学生共用）
@app.route('/modify_pwd', methods=['GET', 'POST'])
def modify_pwd():
    if 'user_id' not in session:
        flash("请先登录！")
        return redirect(url_for('login'))
    user = User.query.get(session['user_id'])
    if request.method == 'POST':
        old_pwd = request.form.get('old_pwd')
        new_pwd = request.form.get('new_pwd')
        confirm_pwd = request.form.get('confirm_pwd')
        if not user.check_pwd(old_pwd):
            flash("原密码错误！")
            return redirect(url_for('modify_pwd'))
        if new_pwd != confirm_pwd:
            flash("两次新密码不一致！")
            return redirect(url_for('modify_pwd'))
        user.set_pwd(new_pwd)
        db.session.commit()
        flash("密码修改成功，请重新登录！")
        return redirect(url_for('logout'))
    return render_template('modify_pwd.html')

# ==================== 管理员路由 ====================
@app.route('/admin')
def admin_home():
    if 'user_id' not in session or session['role'] != 0:
        flash("请先登录！")
        return redirect(url_for('login'))
    return render_template('admin_index.html', name=session['name'])

@app.route('/add_user', methods=['GET', 'POST'])
def add_user():
    if 'user_id' not in session or session['role'] != 0:
        flash("请先以管理员身份登录！")
        return redirect(url_for('login'))
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        role = int(request.form.get('role'))
        class_name = request.form.get('class_name', "未分配班级")
        if User.query.filter_by(username=username).first():
            flash("用户名已存在！")
            return redirect(url_for('add_user'))
        new_user = User(username=username, role=role, class_name=class_name)
        new_user.set_pwd(password)
        db.session.add(new_user)
        db.session.commit()
        flash("用户添加成功！")
        return redirect(url_for('user_list'))
    return render_template('add_user.html')

@app.route('/user_list')
def user_list():
    if 'user_id' not in session or session['role'] != 0:
        flash("权限不足！")
        return redirect(url_for('login'))
    filter_class = request.args.get('filter_class', '')
    if filter_class:
        users = User.query.filter(User.class_name == filter_class).all()
    else:
        users = User.query.all()
    return render_template('user_list.html', users=users, filter_class=filter_class)

@app.route('/del_user/<int:uid>')
def del_user(uid):
    if 'user_id' not in session or session['role'] != 0:
        flash("权限不足！")
        return redirect(url_for('login'))
    user = User.query.get_or_404(uid)
    if user.username == 'admin':
        flash("禁止删除超级管理员！")
        return redirect(url_for('user_list'))
    Score.query.filter_by(student_id=uid).delete()
    db.session.delete(user)
    db.session.commit()
    flash("删除成功！")
    return redirect(url_for('user_list'))

@app.route('/edit_class/<int:uid>', methods=['GET', 'POST'])
def edit_class(uid):
    if 'user_id' not in session or session['role'] != 0:
        flash("权限不足！")
        return redirect(url_for('login'))
    user = User.query.get_or_404(uid)
    if user.role == 0:
        flash("不能修改管理员班级！")
        return redirect(url_for('user_list'))
    if request.method == 'POST':
        new_class = request.form.get('class_name')
        user.class_name = new_class
        db.session.commit()
        flash("班级修改成功！")
        return redirect(url_for('user_list'))
    return render_template('edit_class.html', user=user)

@app.route('/batch_edit_class', methods=['GET','POST'])
def batch_edit_class():
    if 'user_id' not in session or session['role'] != 0:
        flash("权限不足！")
        return redirect(url_for('login'))
    if request.method == 'POST':
        user_ids = request.form.getlist('user_ids')
        new_class = request.form.get('new_class')
        if not user_ids or not new_class:
            flash("请选择用户并填写新班级！")
            return redirect(url_for('batch_edit_class'))
        for uid in user_ids:
            user = User.query.get(uid)
            if user and user.role != 0:
                user.class_name = new_class
        db.session.commit()
        flash("批量修改班级成功！")
        return redirect(url_for('user_list'))
    users = User.query.filter(User.role != 0).all()
    return render_template('batch_edit_class.html', users=users)

# 班级成绩管理 + 成绩修改/删除 + 分数预警
@app.route('/class_manage', methods=['GET', 'POST'])
def class_manage():
    if 'user_id' not in session or session['role'] != 0:
        flash("请先以管理员身份登录！")
        return redirect(url_for('login'))
    selected_class = request.args.get('selected_class', '')
    sort_type = request.args.get('sort_type', 'id')
    selected_course_id = request.args.get('course_id', '')

    if selected_class:
        students = User.query.filter_by(role=2, class_name=selected_class).all()
    else:
        students = User.query.filter_by(role=2).all()
    courses = Course.query.all()
    score_data = []
    for stu in students:
        if selected_course_id:
            scores = Score.query.filter_by(student_id=stu.id, course_id=selected_course_id).all()
        else:
            scores = Score.query.filter_by(student_id=stu.id).all()
        for s in scores:
            score_data.append({
                "id": s.id,
                "student_id": stu.id,
                "student_name": stu.username,
                "class_name": stu.class_name,
                "course_name": s.course.course_name,
                "score": s.score
            })
    # 排序
    if sort_type == 'score_desc':
        score_data.sort(key=lambda x: x['score'], reverse=True)
    else:
        score_data.sort(key=lambda x: x['student_id'])
    # 统计
    total = len(score_data)
    pass_count = sum(1 for s in score_data if s['score'] >= 60)
    good_count = sum(1 for s in score_data if s['score'] >= 80)
    excellent_count = sum(1 for s in score_data if s['score'] >= 90)
    pass_rate = round(pass_count / total * 100, 2) if total > 0 else 0
    good_rate = round(good_count / total * 100, 2) if total > 0 else 0
    excellent_rate = round(excellent_count / total * 100, 2) if total > 0 else 0
    avg_score = round(sum(s['score'] for s in score_data) / total, 2) if total > 0 else 0
    max_score = max(s['score'] for s in score_data) if total > 0 else 0
    min_score = min(s['score'] for s in score_data) if total > 0 else 0
    all_classes = db.session.query(User.class_name).filter(User.role == 2).distinct().all()
    class_list = [c[0] for c in all_classes if c[0]]
    return render_template('class_manage.html',
                           score_data=score_data,
                           class_list=class_list,
                           courses=courses,
                           selected_class=selected_class,
                           selected_course_id=selected_course_id,
                           sort_type=sort_type,
                           total=total,
                           pass_rate=pass_rate,
                           good_rate=good_rate,
                           excellent_rate=excellent_rate,
                           avg_score=avg_score,
                           max_score=max_score,
                           min_score=min_score)

# 修改单条成绩
@app.route('/edit_score/<int:sid>', methods=['GET','POST'])
def edit_score(sid):
    if 'user_id' not in session or session['role'] != 0:
        flash("权限不足！")
        return redirect(url_for('login'))
    score = Score.query.get_or_404(sid)
    if request.method == 'POST':
        new_score = float(request.form.get('new_score'))
        score.score = new_score
        db.session.commit()
        flash("成绩修改成功！")
        return redirect(url_for('class_manage'))
    return render_template('edit_score.html', score=score)

# 删除单条成绩
@app.route('/del_score/<int:sid>')
def del_score(sid):
    if 'user_id' not in session or session['role'] != 0:
        flash("权限不足！")
        return redirect(url_for('login'))
    score = Score.query.get_or_404(sid)
    db.session.delete(score)
    db.session.commit()
    flash("成绩删除成功！")
    return redirect(url_for('class_manage'))

# 成绩导出Excel（修复中文文件名编码问题）
@app.route('/export_score')
def export_score():
    if 'user_id' not in session or session['role'] != 0:
        flash("权限不足！")
        return redirect(url_for('login'))

    score_list = []
    students = User.query.filter_by(role=2).all()
    for stu in students:
        scores = Score.query.filter_by(student_id=stu.id).all()
        for s in scores:
            score_list.append({
                "学号": stu.id,
                "姓名": stu.username,
                "班级": stu.class_name,
                "课程": s.course.course_name,
                "分数": s.score
            })

    df = pd.DataFrame(score_list)
    output = BytesIO()
    with pd.ExcelWriter(output, engine='openpyxl') as writer:
        df.to_excel(writer, index=False, sheet_name="成绩表")
    output.seek(0)

    # 修复：用英文文件名，避免编码问题
    response = make_response(output.read())
    response.headers["Content-Disposition"] = "attachment; filename=scores.xlsx"
    response.headers["Content-type"] = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    return response

@app.route('/batch_score_input', methods=['GET', 'POST'])
def batch_score_input():
    if 'user_id' not in session or session['role'] != 0:
        flash("权限不足！")
        return redirect(url_for('login'))
    if request.method == 'POST':
        student_ids = request.form.getlist('student_id')
        course_ids = request.form.getlist('course_id')
        scores = request.form.getlist('score')
        for i in range(len(student_ids)):
            sid = student_ids[i]
            cid = course_ids[i]
            score = float(scores[i])
            exist = Score.query.filter_by(student_id=sid, course_id=cid).first()
            if exist:
                exist.score = score
            else:
                new_score = Score(student_id=sid, course_id=cid, score=score)
                db.session.add(new_score)
        db.session.commit()
        flash("批量录入成绩成功！")
        return redirect(url_for('class_manage'))
    students = User.query.filter_by(role=2).all()
    courses = Course.query.all()
    return render_template('batch_score_input.html', students=students, courses=courses)

# ==================== 课程管理路由 ====================
@app.route('/course_manage')
def course_manage():
    if 'user_id' not in session or session['role'] != 0:
        flash("请先以管理员身份登录！")
        return redirect(url_for('login'))
    return render_template('course_manage.html')

@app.route('/add_course', methods=['GET', 'POST'])
def add_course():
    if 'user_id' not in session or session['role'] != 0:
        flash("权限不足！")
        return redirect(url_for('login'))
    if request.method == 'POST':
        course_name = request.form.get('course_name')
        if Course.query.filter_by(course_name=course_name).first():
            flash("课程名已存在！")
            return redirect(url_for('add_course'))
        new_course = Course(course_name=course_name)
        db.session.add(new_course)
        db.session.commit()
        flash("课程添加成功！")
        return redirect(url_for('course_list'))
    return render_template('add_course.html')

@app.route('/course_list', methods=['GET', 'POST'])
def course_list():
    if 'user_id' not in session or session['role'] != 0:
        flash("权限不足！")
        return redirect(url_for('login'))
    if request.method == 'POST':
        course_id = int(request.form.get('course_id'))
        teacher_id = int(request.form.get('teacher_id'))
        course = Course.query.get(course_id)
        course.teacher_id = teacher_id
        db.session.commit()
        flash("教师分配成功！")
        return redirect(url_for('course_list'))
    courses = Course.query.all()
    teachers = User.query.filter_by(role=1).all()
    return render_template('course_list.html', courses=courses, teachers=teachers)

# 编辑课程名称
@app.route('/edit_course/<int:cid>', methods=['GET','POST'])
def edit_course(cid):
    if 'user_id' not in session or session['role'] != 0:
        flash("权限不足！")
        return redirect(url_for('login'))
    course = Course.query.get_or_404(cid)
    if request.method == 'POST':
        new_name = request.form.get('course_name')
        if Course.query.filter(Course.course_name==new_name, Course.id!=cid).first():
            flash("课程名称已存在！")
            return redirect(url_for('edit_course', cid=cid))
        course.course_name = new_name
        db.session.commit()
        flash("课程名称修改成功！")
        return redirect(url_for('course_list'))
    return render_template('edit_course.html', course=course)

@app.route('/del_course/<int:cid>')
def del_course(cid):
    if 'user_id' not in session or session['role'] != 0:
        flash("权限不足！")
        return redirect(url_for('login'))
    course = Course.query.get_or_404(cid)
    Score.query.filter_by(course_id=cid).delete()
    db.session.delete(course)
    db.session.commit()
    flash("课程删除成功！")
    return redirect(url_for('course_list'))

# ==================== 教师路由 ====================
@app.route('/teacher')
def teacher_home():
    if 'user_id' not in session or session['role'] != 1:
        return redirect(url_for('login'))
    return render_template('teacher_index.html', name=session['name'])

@app.route('/score_input', methods=['GET','POST'])
def score_input():
    if 'user_id' not in session or session['role'] != 1:
        return redirect(url_for('login'))
    teacher_id = session['user_id']
    courses = Course.query.filter_by(teacher_id=teacher_id).all()
    students = User.query.filter_by(role=2).all()
    if request.method == 'POST':
        sid = int(request.form.get('student_id'))
        cid = int(request.form.get('course_id'))
        score = float(request.form.get('score'))
        exist = Score.query.filter_by(student_id=sid, course_id=cid).first()
        if exist:
            flash("该学生此课程成绩已录入！")
        else:
            new_score = Score(student_id=sid, course_id=cid, score=score)
            db.session.add(new_score)
            db.session.commit()
            flash("成绩录入成功！")
        return redirect(url_for('score_input'))
    return render_template('score_input.html', courses=courses, students=students)

@app.route('/score_list_teacher')
def score_list_teacher():
    if 'user_id' not in session or session['role'] != 1:
        return redirect(url_for('login'))
    teacher_id = session['user_id']
    my_courses = Course.query.filter_by(teacher_id=teacher_id).all()
    score_data = []
    for c in my_courses:
        for s in c.scores:
            stu = s.student
            score_data.append({
                "id": s.id,
                "course": c.course_name,
                "student": stu.username,
                "class": stu.class_name,
                "score": s.score
            })
    return render_template('score_list_teacher.html', score_data=score_data)

# 教师修改成绩
@app.route('/teacher_edit_score/<int:sid>', methods=['GET','POST'])
def teacher_edit_score(sid):
    if 'user_id' not in session or session['role'] != 1:
        return redirect(url_for('login'))
    score = Score.query.get_or_404(sid)
    teacher_id = session['user_id']
    if score.course.teacher_id != teacher_id:
        flash("无权修改他人课程成绩！")
        return redirect(url_for('score_list_teacher'))
    if request.method == 'POST':
        new_score = float(request.form.get('new_score'))
        score.score = new_score
        db.session.commit()
        flash("成绩修改成功！")
        return redirect(url_for('score_list_teacher'))
    return render_template('edit_score.html', score=score)

# 教师删除成绩
@app.route('/teacher_del_score/<int:sid>')
def teacher_del_score(sid):
    if 'user_id' not in session or session['role'] != 1:
        return redirect(url_for('login'))
    score = Score.query.get_or_404(sid)
    teacher_id = session['user_id']
    if score.course.teacher_id != teacher_id:
        flash("无权删除他人课程成绩！")
        return redirect(url_for('score_list_teacher'))
    db.session.delete(score)
    db.session.commit()
    flash("成绩删除成功！")
    return redirect(url_for('score_list_teacher'))

@app.route('/student_list_teacher')
def student_list_teacher():
    if 'user_id' not in session or session['role'] != 1:
        return redirect(url_for('login'))
    students = User.query.filter_by(role=2).all()
    return render_template('student_list_teacher.html', students=students)

@app.route('/teacher_my_score')
def teacher_my_score():
    if 'user_id' not in session or session['role'] != 1:
        return redirect(url_for('login'))
    teacher_id = session['user_id']
    my_courses = Course.query.filter_by(teacher_id=teacher_id).all()
    score_list = []
    for course in my_courses:
        for sc in course.scores:
            stu = sc.student
            score_list.append({
                "course_name": course.course_name,
                "stu_name": stu.username,
                "stu_class": stu.class_name,
                "score": sc.score
            })
    return render_template('teacher_my_score.html', score_list=score_list)

# ==================== 学生路由 ====================
@app.route('/student')
def student_home():
    if 'user_id' not in session or session['role'] != 2:
        return redirect(url_for('login'))
    return render_template('student_index.html', name=session['name'])

@app.route('/my_score')
def my_score():
    if 'user_id' not in session or session['role'] != 2:
        return redirect(url_for('login'))
    stu_id = session['user_id']
    my_scores = Score.query.filter_by(student_id=stu_id).all()
    return render_template('my_score.html', scores=my_scores)

@app.route('/course_list_stu')
def course_list_stu():
    if 'user_id' not in session or session['role'] != 2:
        return redirect(url_for('login'))
    courses = Course.query.all()
    return render_template('course_list_stu.html', courses=courses)

@app.route('/info_stu')
def info_stu():
    if 'user_id' not in session or session['role'] != 2:
        return redirect(url_for('login'))
    stu = User.query.get(session['user_id'])
    return render_template('info_stu.html', user=stu)

if __name__ == '__main__':
    app.run(debug=True)