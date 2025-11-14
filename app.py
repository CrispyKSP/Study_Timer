from flask import Flask, render_template, request, redirect, url_for, jsonify, flash
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, UserMixin, login_user, logout_user, login_required, current_user
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime, timedelta
from functools import wraps
from time import time
import os
import random

# ============================================
# APP CONFIGURATION
# ============================================

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, 'data', 'focusquest.db')
if not os.path.exists(os.path.dirname(DB_PATH)):
    os.makedirs(os.path.dirname(DB_PATH))

app = Flask(__name__)
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///' + DB_PATH
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['SECRET_KEY'] = 'your-secret-key-change-in-production'

# Initialize SQLAlchemy
db = SQLAlchemy(app)

# Initialize Flask-Login
login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'

# ============================================
# MODELS
# ============================================

class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(200))
    points = db.Column(db.Integer, default=0)
    premium = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    inventory = db.Column(db.String(500), default="")
    
    def set_password(self, password):
        self.password_hash = generate_password_hash(password)
    
    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

class Session(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    minutes = db.Column(db.Integer, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

class TimerSession(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    start_time = db.Column(db.DateTime, nullable=False)
    end_time = db.Column(db.DateTime)
    expected_minutes = db.Column(db.Integer)
    status = db.Column(db.String(20), default='active')

class Item(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    key = db.Column(db.String(80), unique=True, nullable=False)
    name = db.Column(db.String(120))
    cost = db.Column(db.Integer)
    premium_only = db.Column(db.Boolean, default=False)

class Achievement(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    key = db.Column(db.String(50), unique=True)
    name = db.Column(db.String(100))
    description = db.Column(db.String(200))
    icon = db.Column(db.String(50))
    points_reward = db.Column(db.Integer, default=0)

class UserAchievement(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    achievement_id = db.Column(db.Integer, db.ForeignKey('achievement.id'))
    earned_at = db.Column(db.DateTime, default=datetime.utcnow)

class DailyStreak(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    date = db.Column(db.Date, nullable=False)
    sessions_count = db.Column(db.Integer, default=1)

# ============================================
# UTILITIES
# ============================================

@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))

def seed_items():
    items = [
        ('hat', 'Cool Hat', 50, False),
        ('glasses', 'Study Glasses', 60, False),
        ('cape', 'Achievement Cape', 150, True),
        ('crown', 'Focus Crown', 200, True),
        ('wings', 'Productivity Wings', 300, False),
    ]
    for key, name, cost, premium in items:
        if not Item.query.filter_by(key=key).first():
            it = Item(key=key, name=name, cost=cost, premium_only=premium)
            db.session.add(it)
    db.session.commit()

def seed_achievements():
    achievements = [
        ('first_session', 'First Step', 'Complete your first study session', '🎯', 10),
        ('dedicated_learner', 'Dedicated Learner', 'Complete 10 sessions', '📚', 50),
        ('study_master', 'Study Master', 'Complete 50 sessions', '🏆', 200),
        ('century_club', 'Century Club', 'Study for 100 minutes total', '💯', 30),
        ('thousand_hour_scholar', 'Thousand Hour Scholar', 'Study for 1000 minutes total', '⭐', 500),
    ]
    for key, name, desc, icon, pts in achievements:
        if not Achievement.query.filter_by(key=key).first():
            ach = Achievement(key=key, name=name, description=desc, icon=icon, points_reward=pts)
            db.session.add(ach)
    db.session.commit()

def check_achievements(user):
    achievements = []
    total_sessions = Session.query.filter_by(user_id=user.id).count()
    total_minutes = db.session.query(db.func.sum(Session.minutes)).filter_by(user_id=user.id).scalar() or 0
    
    if total_sessions == 1:
        achievements.append('first_session')
    if total_sessions == 10:
        achievements.append('dedicated_learner')
    if total_sessions == 50:
        achievements.append('study_master')
    if total_minutes >= 100:
        achievements.append('century_club')
    if total_minutes >= 1000:
        achievements.append('thousand_hour_scholar')
    
    for ach_key in achievements:
        ach = Achievement.query.filter_by(key=ach_key).first()
        if ach:
            existing = UserAchievement.query.filter_by(user_id=user.id, achievement_id=ach.id).first()
            if not existing:
                ua = UserAchievement(user_id=user.id, achievement_id=ach.id)
                user.points += ach.points_reward
                db.session.add(ua)
    db.session.commit()

def update_streak(user_id):
    today = datetime.utcnow().date()
    streak = DailyStreak.query.filter_by(user_id=user_id, date=today).first()
    if streak:
        streak.sessions_count += 1
    else:
        streak = DailyStreak(user_id=user_id, date=today)
        db.session.add(streak)
    db.session.commit()

def get_current_streak(user_id):
    today = datetime.utcnow().date()
    streak_days = 0
    check_date = today
    while True:
        has_session = DailyStreak.query.filter_by(user_id=user_id, date=check_date).first()
        if has_session:
            streak_days += 1
            check_date -= timedelta(days=1)
        else:
            break
    return streak_days

request_timestamps = {}

def rate_limit(calls=10, period=60):
    def decorator(f):
        @wraps(f)
        def wrapped(*args, **kwargs):
            if not current_user.is_authenticated:
                return f(*args, **kwargs)
            user_key = f"user_{current_user.id}_{f.__name__}"
            now = time()
            if user_key not in request_timestamps:
                request_timestamps[user_key] = []
            request_timestamps[user_key] = [ts for ts in request_timestamps[user_key] if now - ts < period]
            if len(request_timestamps[user_key]) >= calls:
                return jsonify({'error': 'Rate limit exceeded'}), 429
            request_timestamps[user_key].append(now)
            return f(*args, **kwargs)
        return wrapped
    return decorator

# ============================================
# ROUTES - AUTHENTICATION
# ============================================

@app.route('/register', methods=['GET', 'POST'])
def register():
    if current_user.is_authenticated:
        return redirect(url_for('index'))
    if request.method == 'POST':
        username = request.form.get('username')
        email = request.form.get('email')
        password = request.form.get('password')
        
        if User.query.filter_by(username=username).first():
            flash('Username already exists')
            return redirect(url_for('register'))
        if User.query.filter_by(email=email).first():
            flash('Email already exists')
            return redirect(url_for('register'))
        
        user = User(username=username, email=email)
        user.set_password(password)
        db.session.add(user)
        db.session.commit()
        login_user(user)
        return redirect(url_for('index'))
    return render_template('register.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('index'))
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        user = User.query.filter_by(username=username).first()
        
        if user and user.check_password(password):
            login_user(user)
            return redirect(url_for('index'))
        flash('Invalid credentials')
        return redirect(url_for('login'))
    return render_template('login.html')

@app.route('/logout')
@login_required
def logout():
    logout_user()
    return redirect(url_for('index'))

# ============================================
# ROUTES - MAIN APP
# ============================================

@app.route('/')
def index():
    if current_user.is_authenticated:
        return render_template('index.html', user=current_user)
    return render_template('landing.html')

@app.route('/timer')
@login_required
def timer_page():
    return render_template('timer.html', user=current_user)

@app.route('/timer/start', methods=['POST'])
@login_required
@rate_limit(calls=20, period=60)
def start_timer():
    data = request.json
    minutes = int(data.get('minutes', 25))
    timer = TimerSession(user_id=current_user.id, start_time=datetime.utcnow(), expected_minutes=minutes, status='active')
    db.session.add(timer)
    db.session.commit()
    return jsonify({'ok': True, 'timer_id': timer.id})

@app.route('/timer/complete', methods=['POST'])
@login_required
@rate_limit(calls=20, period=60)
def complete_timer():
    data = request.json
    timer_id = data.get('timer_id')
    timer = TimerSession.query.get(timer_id)
    
    if not timer or timer.user_id != current_user.id:
        return jsonify({'ok': False, 'error': 'Invalid timer'}), 400
    if timer.status != 'active':
        return jsonify({'ok': False, 'error': 'Timer not active'}), 400
    
    timer.end_time = datetime.utcnow()
    elapsed = (timer.end_time - timer.start_time).total_seconds() / 60
    
    if elapsed < timer.expected_minutes * 0.9:
        return jsonify({'ok': False, 'error': 'Timer completed too early'}), 400
    
    timer.status = 'completed'
    pts = 20
    if timer.expected_minutes >= 40:
        pts += 5
    
    current_user.points += pts
    session = Session(user_id=current_user.id, minutes=timer.expected_minutes)
    db.session.add(session)
    update_streak(current_user.id)
    check_achievements(current_user)
    db.session.commit()
    
    return jsonify({'ok': True, 'earned': pts, 'total_points': current_user.points})

@app.route('/profile')
@login_required
def profile():
    owned = current_user.inventory.split(',') if current_user.inventory else []
    items = Item.query.all()
    user_achievements = UserAchievement.query.filter_by(user_id=current_user.id).all()
    achievements = [Achievement.query.get(ua.achievement_id) for ua in user_achievements]
    return render_template('profile.html', user=current_user, items=items, owned=owned, achievements=achievements)

@app.route('/buy', methods=['POST'])
@login_required
def buy():
    key = request.form.get('key')
    item = Item.query.filter_by(key=key).first()
    if not item:
        flash('Item not found')
        return redirect(url_for('profile'))
    if item.premium_only and not current_user.premium:
        flash('Premium only item')
        return redirect(url_for('profile'))
    if current_user.points < item.cost:
        flash('Not enough points')
        return redirect(url_for('profile'))
    
    owned = set(current_user.inventory.split(',')) if current_user.inventory else set()
    if key in owned:
        flash('Already owned')
        return redirect(url_for('profile'))
    
    current_user.points -= item.cost
    owned.add(key)
    current_user.inventory = ','.join([o for o in owned if o])
    db.session.commit()
    flash(f'Purchased {item.name}!')
    return redirect(url_for('profile'))

@app.route('/leaderboard')
@login_required
def leaderboard():
    now = datetime.utcnow()
    start_day = now.replace(hour=0, minute=0, second=0, microsecond=0)
    start_week = start_day - timedelta(days=start_day.weekday())
    start_month = start_day.replace(day=1)

    daily = db.session.query(User.username, db.func.sum(Session.minutes)).join(Session, User.id == Session.user_id).filter(Session.created_at >= start_day).group_by(User.username).order_by(db.func.sum(Session.minutes).desc()).all()
    weekly = db.session.query(User.username, db.func.sum(Session.minutes)).join(Session, User.id == Session.user_id).filter(Session.created_at >= start_week).group_by(User.username).order_by(db.func.sum(Session.minutes).desc()).all()
    monthly = db.session.query(User.username, db.func.sum(Session.minutes)).join(Session, User.id == Session.user_id).filter(Session.created_at >= start_month).group_by(User.username).order_by(db.func.sum(Session.minutes).desc()).all()

    return render_template('leaderboard.html', daily=daily, weekly=weekly, monthly=monthly)

@app.route('/stats')
@login_required
def stats():
    total_sessions = Session.query.filter_by(user_id=current_user.id).count()
    total_minutes = db.session.query(db.func.sum(Session.minutes)).filter_by(user_id=current_user.id).scalar() or 0
    start_week = datetime.utcnow() - timedelta(days=7)
    week_minutes = db.session.query(db.func.sum(Session.minutes)).filter(Session.user_id == current_user.id, Session.created_at >= start_week).scalar() or 0
    streak = get_current_streak(current_user.id)
    
    stats_data = {
        'total_sessions': total_sessions,
        'total_minutes': total_minutes,
        'total_hours': round(total_minutes / 60, 1),
        'week_minutes': week_minutes,
        'current_streak': streak
    }
    return render_template('stats.html', stats=stats_data)

@app.route('/motivation')
def motivation_api():
    quotes = [
        "Keep going! Small steps lead to big results.",
        "Focus now, shine later.",
        "You are building your future one session at a time!",
        "Discipline beats motivation.",
        "Success is the sum of small efforts repeated daily."
    ]
    return jsonify({'quote': random.choice(quotes)})

# ============================================
# INITIALIZATION
# ============================================

if __name__ == '__main__':
    with app.app_context():
        db.create_all()
        seed_items()
        seed_achievements()
    app.run(debug=True)