import hmac
import secrets

from flask import Blueprint, redirect, render_template, request, session, url_for

from services.store import create_admin, has_admin, verify_admin

pages_bp = Blueprint("pages", __name__)


@pages_bp.get("/")
def dashboard():
    return render_template("index.html", csrf_token=_csrf_token())


@pages_bp.route("/setup", methods=["GET", "POST"])
def setup():
    if has_admin():
        return redirect(url_for("pages.login"))
    error = None
    if request.method == "POST":
        if not _valid_csrf(request.form.get("csrf_token", "")):
            error = "Your setup session expired. Reload the page and try again."
        else:
            username = request.form.get("username", "").strip()
            password = request.form.get("password", "")
            if len(username) < 3 or len(username) > 64:
                error = "Choose a username between 3 and 64 characters."
            elif len(password) < 12:
                error = "Choose a password with at least 12 characters."
            elif not create_admin(username, password):
                error = "An administrator account already exists."
            else:
                return redirect(url_for("pages.login", setup="complete"))
    return render_template(
        "auth.html",
        mode="setup",
        error=error,
        csrf_token=_csrf_token(),
    )


@pages_bp.route("/login", methods=["GET", "POST"])
def login():
    if not has_admin():
        return redirect(url_for("pages.setup"))
    error = None
    if request.method == "POST":
        if not _valid_csrf(request.form.get("csrf_token", "")):
            error = "Your login session expired. Reload the page and try again."
        elif verify_admin(
            request.form.get("username", ""),
            request.form.get("password", ""),
        ):
            session.clear()
            session["admin"] = request.form.get("username", "").strip()
            _csrf_token()
            return redirect(url_for("pages.dashboard"))
        else:
            error = "The username or password is incorrect."
    return render_template(
        "auth.html",
        mode="login",
        error=error,
        csrf_token=_csrf_token(),
        setup_complete=request.args.get("setup") == "complete",
    )


@pages_bp.post("/logout")
def logout():
    if _valid_csrf(request.form.get("csrf_token", "")):
        session.clear()
    return redirect(url_for("pages.login"))


def _csrf_token():
    if "csrf_token" not in session:
        session["csrf_token"] = secrets.token_urlsafe(32)
    return session["csrf_token"]


def _valid_csrf(token):
    expected = session.get("csrf_token", "")
    return bool(expected) and hmac.compare_digest(token, expected)
