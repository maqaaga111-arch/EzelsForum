
import os
import secrets
import uuid
from datetime import datetime, timedelta
from functools import wraps

from flask import (
    Flask, render_template, request, redirect,
    url_for, flash, session, abort, send_from_directory
)
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from sqlalchemy import or_

BASE = os.path.abspath(os.path.dirname(__file__))

app = Flask(__name__)
app.config['SECRET_KEY'] = os.environ.get('SECRET_KEY') or secrets.token_hex(32)
app.config['SQLALCHEMY_DATABASE_URI'] = os.environ.get(
    'DATABASE_URL',
    'sqlite:///' + os.path.join(BASE, 'ezel_forum.db')
).replace('postgres://', 'postgresql://', 1)
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['MAX_CONTENT_LENGTH'] = 8 * 1024 * 1024
app.config['UPLOAD_FOLDER'] = os.path.join(BASE, 'static', 'uploads')

os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

db = SQLAlchemy(app)

ALLOWED = {'png', 'jpg', 'jpeg', 'webp', 'gif', 'pdf', 'txt'}

CATEGORIES = [
    'Hesaplar',
    'Sorular',
    'Alım Satımlar',
    'Bilgilendirme'
]

RANKS = [
    'Yeni Üye', 'Aktif Üye', 'Kıdemli Üye',
    'Elite Üye', 'Premium', 'Yönetici', 'Yasaklı Üye'
]


# MODELLER

class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(32), unique=True, nullable=False)
    password = db.Column(db.String(255), nullable=False)
    bio = db.Column(db.String(280), default='')
    avatar = db.Column(db.String(255))
    title = db.Column(db.String(40), default='Yeni Üye')
    is_admin = db.Column(db.Boolean, default=False)
    is_premium = db.Column(db.Boolean, default=False)
    banned_until = db.Column(db.DateTime)
    banned_reason = db.Column(db.String(200))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class Post(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    title = db.Column(db.String(120), nullable=False)
    body = db.Column(db.Text, nullable=False)
    category = db.Column(db.String(40), default='Hesaplar')
    premium = db.Column(db.Boolean, default=False)
    attachment = db.Column(db.String(255))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    author = db.relationship('User')

    @property
    def user(self):
        return self.author

    @property
    def is_premium(self):
        return self.premium

    @property
    def likes(self):
        return Like.query.filter_by(post_id=self.id).all()

    @property
    def comments(self):
        return Comment.query.filter_by(post_id=self.id).all()

    @property
    def like_count(self):
        return Like.query.filter_by(post_id=self.id).count()


class Like(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    post_id = db.Column(db.Integer, db.ForeignKey('post.id'))
    __table_args__ = (db.UniqueConstraint('user_id', 'post_id'),)


class Comment(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    post_id = db.Column(db.Integer, db.ForeignKey('post.id'))
    body = db.Column(db.String(700))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    author = db.relationship('User')


class Follow(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    follower_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    followed_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    __table_args__ = (db.UniqueConstraint('follower_id', 'followed_id'),)


class Bookmark(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    post_id = db.Column(db.Integer, db.ForeignKey('post.id'))
    __table_args__ = (db.UniqueConstraint('user_id', 'post_id'),)


class Notice(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    message = db.Column(db.String(250))
    read = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class Report(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    reporter_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    post_id = db.Column(db.Integer, db.ForeignKey('post.id'))
    reason = db.Column(db.String(250))
    resolved = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class ShareOffer(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    title = db.Column(db.String(100))
    details = db.Column(db.String(700))
    category = db.Column(db.String(40))
    consent = db.Column(db.Boolean, default=False)
    active = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    author = db.relationship('User')


# VERİTABANI

@app.before_request
def ensure_db():
    if not getattr(app, '_db_ready', False):
        db.create_all()
        app._db_ready = True

        admin_name = os.environ.get('ADMIN_USERNAME')
        admin_pass = os.environ.get('ADMIN_PASSWORD')

        if admin_name and admin_pass:
            if not User.query.filter_by(username=admin_name).first():
                admin = User(
                    username=admin_name,
                    password=generate_password_hash(admin_pass),
                    is_admin=True,
                    title='Yönetici'
                )
                db.session.add(admin)
                db.session.commit()


def current_user():
    uid = session.get('uid')
    return db.session.get(User, uid) if uid else None


@app.context_processor
def inject():
    u = current_user()
    return {
        'me': u,
        'notice_count': Notice.query.filter_by(
            user_id=u.id, read=False
        ).count() if u else 0,
        'telegram': 'https://t.me/Maxessa'
    }


# YETKİ KONTROLLERİ

def login_required(fn):
    @wraps(fn)
    def w(*a, **k):
        if not current_user():
            flash('Devam etmek için giriş yap.', 'error')
            return redirect(url_for('login'))
        return fn(*a, **k)
    return w


def admin_required(fn):
    @wraps(fn)
    def w(*a, **k):
        u = current_user()
        if not u or not u.is_admin:
            abort(403)
        return fn(*a, **k)
    return w


def active_required(fn):
    @wraps(fn)
    def w(*a, **k):
        u = current_user()

        if not u:
            return redirect(url_for('login'))

        if u.banned_until and u.banned_until > datetime.utcnow():
            flash('Hesabın geçici olarak kısıtlandı.', 'error')
            return redirect(url_for('index'))

        if u.title == 'Yasaklı Üye':
            flash('Bu hesap işlem yapamaz.', 'error')
            return redirect(url_for('index'))

        return fn(*a, **k)
    return w


def allowed_file(name):
    return (
        '.' in name and
        name.rsplit('.', 1)[1].lower() in ALLOWED
    )


def is_liked(post):
    u = current_user()
    return bool(u and Like.query.filter_by(
        user_id=u.id, post_id=post.id
    ).first())


app.jinja_env.globals['is_liked'] = is_liked


# ANA SAYFA

@app.route('/')
def index():
    q = request.args.get('q', '').strip()
    cat = request.args.get('category', '').strip()

    query = Post.query.order_by(Post.created_at.desc())

    if q:
        query = query.filter(
            or_(
                Post.title.ilike(f'%{q}%'),
                Post.body.ilike(f'%{q}%')
            )
        )

    if cat in CATEGORIES:
        query = query.filter_by(category=cat)

    u = current_user()

    posts = [
        p for p in query.limit(80).all()
        if not p.premium or (u and u.is_premium)
    ]

    return render_template(
        'index.html',
        posts=posts,
        categories=CATEGORIES
    )


# KATEGORİLER

@app.route('/categories')
def categories():
    return render_template(
        'categories.html',
        categories=CATEGORIES
    )


# KAYIT

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        name = request.form.get('username', '').strip()
        pw = request.form.get('password', '')

        if len(name) < 3 or len(name) > 32 or not name.replace('_', '').isalnum():
            flash('Kullanıcı adı 3-32 karakter olmalı.', 'error')

        elif len(pw) < 8:
            flash('Şifre en az 8 karakter olmalı.', 'error')

        elif User.query.filter_by(username=name).first():
            flash('Bu kullanıcı adı alınmış.', 'error')

        else:
            u = User(
                username=name,
                password=generate_password_hash(pw)
            )
            db.session.add(u)
            db.session.commit()
            session['uid'] = u.id
            flash('Hesabın oluşturuldu!', 'success')
            return redirect(url_for('index'))

    return render_template('auth.html', mode='register')


# GİRİŞ

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        u = User.query.filter_by(
            username=request.form.get('username', '').strip()
        ).first()

        if u and check_password_hash(
            u.password, request.form.get('password', '')
        ):
            session['uid'] = u.id
            return redirect(url_for('index'))

        flash('Kullanıcı adı veya şifre hatalı.', 'error')

    return render_template('auth.html', mode='login')


@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('index'))


# GÖNDERİ OLUŞTURMA

@app.route('/post/new', methods=['GET', 'POST'])
@login_required
@active_required
def new_post():
    u = current_user()

    if request.method == 'POST':
        premium = bool(request.form.get('premium'))

        if premium and not u.is_premium:
            abort(403)

        title = request.form.get('title', '').strip()
        body = request.form.get('body', '').strip()
        category = request.form.get('category', 'Hesaplar').strip()

        if not title or not body:
            flash('Başlık ve açıklama gerekli.', 'error')
            return redirect(url_for('new_post'))

        if len(title) > 120:
            flash('Başlık en fazla 120 karakter olabilir.', 'error')
            return redirect(url_for('new_post'))

        if category not in CATEGORIES:
            flash('Geçersiz kategori seçildi.', 'error')
            return redirect(url_for('new_post'))

        file = request.files.get('attachment')
        saved = None

        if file and file.filename:
            if not allowed_file(file.filename):
                flash('Bu dosya türüne izin verilmiyor.', 'error')
                return redirect(url_for('new_post'))

            saved = uuid.uuid4().hex + '_' + secure_filename(file.filename)

            try:
                file.save(os.path.join(app.config['UPLOAD_FOLDER'], saved))
            except Exception:
                app.logger.exception('Dosya kaydedilemedi')
                flash('Dosya yüklenirken hata oluştu.', 'error')
                return redirect(url_for('new_post'))

        try:
            p = Post(
                user_id=u.id,
                title=title,
                body=body,
                category=category,
                premium=premium,
                attachment=saved
            )

            db.session.add(p)
            db.session.commit()

            flash('Gönderin yayınlandı.', 'success')
            return redirect(url_for('index'))

        except Exception:
            db.session.rollback()
            app.logger.exception('Gönderi kaydedilemedi')
            flash('Gönderi kaydedilirken hata oluştu.', 'error')
            return redirect(url_for('new_post'))

    return render_template('new_post.html', categories=CATEGORIES)

# GÖNDERİ DETAYI

@app.route('/post/<int:pid>')
def post_detail(pid):
    p = Post.query.get_or_404(pid)

    if p.premium and not (
        current_user() and current_user().is_premium
    ):
        abort(403)

    comments = Comment.query.filter_by(
        post_id=pid
    ).order_by(Comment.created_at.asc()).all()

    likes = Like.query.filter_by(post_id=pid).count()

    return render_template(
        'post.html',
        post=p,
        comments=comments,
        likes=likes
    )


# BEĞENİ

@app.route('/post/<int:pid>/like', methods=['POST'])
@login_required
@active_required
def like(pid):
    p = Post.query.get_or_404(pid)

    if p.premium and not current_user().is_premium:
        abort(403)

    old = Like.query.filter_by(
        user_id=current_user().id,
        post_id=pid
    ).first()

    if old:
        db.session.delete(old)
    else:
        db.session.add(Like(
            user_id=current_user().id,
            post_id=pid
        ))

        if p.user_id != current_user().id:
            db.session.add(Notice(
                user_id=p.user_id,
                message=f'{current_user().username} gönderini beğendi.'
            ))

    db.session.commit()
    return redirect(request.referrer or url_for('index'))


# YORUM

@app.route('/post/<int:pid>/comment', methods=['POST'])
@login_required
@active_required
def comment(pid):
    p = Post.query.get_or_404(pid)

    if p.premium and not current_user().is_premium:
        abort(403)

    body = request.form.get('body', '').strip()

    if body:
        db.session.add(Comment(
            user_id=current_user().id,
            post_id=pid,
            body=body[:700]
        ))

        if p.user_id != current_user().id:
            db.session.add(Notice(
                user_id=p.user_id,
                message=f'{current_user().username} gönderine yorum yaptı.'
            ))

        db.session.commit()

    return redirect(url_for('post_detail', pid=pid))


# KAYDET

@app.route('/post/<int:pid>/save', methods=['POST'])
@login_required
@active_required
def save_post(pid):
    p = Post.query.get_or_404(pid)

    if p.premium and not current_user().is_premium:
        abort(403)

    old = Bookmark.query.filter_by(
        user_id=current_user().id,
        post_id=pid
    ).first()

    if old:
        db.session.delete(old)
    else:
        db.session.add(Bookmark(
            user_id=current_user().id,
            post_id=pid
        ))

    db.session.commit()
    return redirect(request.referrer or url_for('index'))


# ŞİKÂYET

@app.route('/post/<int:pid>/report', methods=['POST'])
@login_required
@active_required
def report(pid):
    Post.query.get_or_404(pid)

    db.session.add(Report(
        reporter_id=current_user().id,
        post_id=pid,
        reason=request.form.get('reason', 'Uygunsuz içerik')[:250]
    ))

    db.session.commit()
    flash('Şikâyetin yönetime iletildi.', 'success')
    return redirect(request.referrer or url_for('index'))


# PROFİL

@app.route('/profile/<username>')
def profile(username):
    u = User.query.filter_by(username=username).first_or_404()

    viewer = current_user()
    posts_query = Post.query.filter_by(user_id=u.id)

    if not (viewer and viewer.is_premium):
        posts_query = posts_query.filter_by(premium=False)

    posts = posts_query.order_by(Post.created_at.desc()).all()

    return render_template(
        'profile.html',
        user=u,
        posts=posts,
        followers=Follow.query.filter_by(followed_id=u.id).count(),
        following=Follow.query.filter_by(follower_id=u.id).count()
    )


@app.route('/profile/edit', methods=['GET', 'POST'])
@login_required
def edit_profile():
    u = current_user()

    if request.method == 'POST':
        u.bio = request.form.get('bio', '')[:280]
        f = request.files.get('avatar')

        if f and f.filename:
            if not allowed_file(f.filename) or f.mimetype not in (
                'image/png', 'image/jpeg', 'image/webp', 'image/gif'
            ):
                flash('Profil fotoğrafı PNG/JPG/WEBP/GIF olmalı.', 'error')
                return redirect(url_for('edit_profile'))

            name = uuid.uuid4().hex + '_' + secure_filename(f.filename)
            f.save(os.path.join(app.config['UPLOAD_FOLDER'], name))
            u.avatar = name

        db.session.commit()
        return redirect(url_for('profile', username=u.username))

    return render_template('edit_profile.html')


# TAKİP

@app.route('/follow/<int:uid>', methods=['POST'])
@login_required
@active_required
def follow(uid):
    target = User.query.get_or_404(uid)

    if uid != current_user().id:
        old = Follow.query.filter_by(
            follower_id=current_user().id,
            followed_id=uid
        ).first()

        if old:
            db.session.delete(old)
        else:
            db.session.add(Follow(
                follower_id=current_user().id,
                followed_id=uid
            ))

            db.session.add(Notice(
                user_id=uid,
                message=f'{current_user().username} seni takip etmeye başladı.'
            ))

        db.session.commit()

    return redirect(
        request.referrer or
        url_for('profile', username=target.username)
    )


# BİLDİRİMLER

@app.route('/notifications')
@login_required
def notifications():
    items = Notice.query.filter_by(
        user_id=current_user().id
    ).order_by(Notice.created_at.desc()).all()

    for n in items:
        n.read = True

    db.session.commit()
    return render_template('notifications.html', items=items)


# PREMIUM

@app.route('/premium')
def premium():
    return render_template('premium.html')


# GÖNÜLLÜ PAYLAŞIM

@app.route('/share', methods=['GET', 'POST'])
def share():
    if request.method == 'POST':
        if not current_user():
            return redirect(url_for('login'))

        if not request.form.get('consent'):
            flash('Paylaşım sahibinin izni onaylanmalı.', 'error')
        else:
            offer = ShareOffer(
                user_id=current_user().id,
                title=request.form.get('title', '')[:100],
                details=request.form.get('details', '')[:700],
                category=request.form.get('category', 'Genel'),
                consent=True
            )

            db.session.add(offer)
            db.session.commit()

            flash('Gönüllü paylaşım ilanı eklendi.', 'success')
            return redirect(url_for('share'))

    offers = ShareOffer.query.filter_by(
        active=True
    ).order_by(ShareOffer.created_at.desc()).all()

    return render_template('share.html', offers=offers)


# YÖNETİM PANELİ

@app.route('/admin')
@login_required
@admin_required
def admin():
    return render_template(
        'admin.html',
        users=User.query.order_by(User.created_at.desc()).all(),
        reports=Report.query.filter_by(resolved=False).all(),
        offers=ShareOffer.query.order_by(ShareOffer.created_at.desc()).all()
    )


@app.route('/admin/user/<int:uid>', methods=['POST'])
@login_required
@admin_required
def admin_user(uid):
    u = User.query.get_or_404(uid)
    action = request.form.get('action')

    if action == 'premium_on':
        u.is_premium = True
        u.title = 'Premium'

    elif action == 'premium_off':
        u.is_premium = False
        u.title = 'Yeni Üye'

    elif action == 'ban':
        u.title = 'Yasaklı Üye'
        u.banned_reason = request.form.get(
            'reason', 'Yönetici kararı'
        )[:200]

        days = request.form.get('days', '0')

        u.banned_until = (
            datetime.utcnow() + timedelta(days=int(days))
            if days.isdigit() and int(days) > 0
            else None
        )

    elif action == 'unban':
        u.title = 'Yeni Üye'
        u.banned_until = None
        u.banned_reason = None

    elif action == 'rank':
        new_title = request.form.get('title', 'Yeni Üye')[:40]
        u.title = new_title

    db.session.commit()
    return redirect(url_for('admin'))


# ŞİKÂYET ÇÖZÜMLEME

@app.route('/admin/report/<int:rid>', methods=['POST'])
@login_required
@admin_required
def resolve_report(rid):
    r = Report.query.get_or_404(rid)
    r.resolved = True
    db.session.commit()
    flash('Şikâyet çözümlendi.', 'success')
    return redirect(url_for('admin'))


# GÖNÜLLÜ PAYLAŞIMI AÇ / KAPAT

@app.route('/admin/offer/<int:oid>', methods=['POST'])
@login_required
@admin_required
def admin_offer(oid):
    offer = ShareOffer.query.get_or_404(oid)
    offer.active = not offer.active
    db.session.commit()
    return redirect(url_for('admin'))


# GÖNDERİ SİLME

@app.route('/admin/post/<int:pid>/delete', methods=['POST'])
@login_required
@admin_required
def admin_delete_post(pid):
    p = Post.query.get_or_404(pid)

    Like.query.filter_by(post_id=pid).delete()
    Comment.query.filter_by(post_id=pid).delete()
    Bookmark.query.filter_by(post_id=pid).delete()
    Report.query.filter_by(post_id=pid).delete()

    if p.attachment:
        path = os.path.join(
            app.config['UPLOAD_FOLDER'],
            p.attachment
        )
        if os.path.isfile(path):
            os.remove(path)

    db.session.delete(p)
    db.session.commit()

    flash('Gönderi silindi.', 'success')
    return redirect(url_for('admin'))


# YÜKLENEN DOSYALAR

@app.route('/uploads/<filename>')
@login_required
def uploaded_file(filename):
    return send_from_directory(
        app.config['UPLOAD_FOLDER'],
        filename
    )


# HATA SAYFALARI

@app.errorhandler(403)
def forbidden(error):
    return render_template(
        'error.html',
        message='Bu sayfaya erişim iznin yok.'
    ), 403


@app.errorhandler(404)
def not_found(error):
    return render_template(
        'error.html',
        message='Aradığın sayfa bulunamadı.'
    ), 404


@app.errorhandler(413)
def too_large(error):
    return render_template(
        'error.html',
        message='Dosya boyutu 8 MB sınırını aşıyor.'
    ), 413


# UYGULAMAYI BAŞLAT

if __name__ == '__main__':
    app.run(
        host='0.0.0.0',
        port=int(os.environ.get('PORT', 5000)),
        debug=False
    )
