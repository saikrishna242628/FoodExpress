import secrets
import mimetypes

from flask import Flask, jsonify, request, session

from config import Config

from routes.health_routes import health_bp
from routes.food_routes import food_bp
from routes.auth_routes import auth_bp
from routes.session_routes import session_bp
from routes.user_routes import user_bp
from routes.admin_routes import admin_bp, portal_bp

from utils.error_handlers import register_error_handlers
from utils.responses import error_response


def create_app():

    from routes.shop import shop
    from operations import configure

    # Windows MIME registry entries vary between machines.
    mimetypes.add_type("image/webp", ".webp")
    mimetypes.add_type("image/svg+xml", ".svg")
    app = Flask(__name__, static_folder="../frontend", static_url_path="/static")
    app.register_blueprint(shop)
    configure(app)

    @app.get("/")
    def website():
        return app.send_static_file("index.html")

    app.config.from_object(Config)
    if app.config["ENVIRONMENT"] == "production" and app.config["TRUST_NGINX"]:
        from werkzeug.middleware.proxy_fix import ProxyFix

        app.wsgi_app = ProxyFix(
            app.wsgi_app, x_for=1, x_proto=1, x_host=0, x_port=0, x_prefix=0
        )

    app.config["MAX_CONTENT_LENGTH"] = 1024 * 1024

    # Register Blueprints
    app.register_blueprint(health_bp)
    app.register_blueprint(food_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(session_bp)
    app.register_blueprint(user_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(portal_bp)

    register_error_handlers(app)

    @app.before_request
    def csrf_protection():
        origin = app.config.get("FOODEXPRESS_ORIGIN")
        if origin:
            # The two HTTPS sites never authorize one another's browser mutations.
            requested = request.host_url.rstrip("/")
            if requested not in (origin, app.config.get("PUBLIC_IP_ORIGIN")):
                return error_response("Invalid origin", 400)
            if request.method in ("POST", "PUT", "PATCH", "DELETE") and (
                request.headers.get("Origin", requested) != requested
                or request.headers.get("Sec-Fetch-Site") == "cross-site"
            ):
                return error_response("Invalid origin", 403)

        if request.endpoint is None:
            return None

        if request.method in ("POST", "PUT", "PATCH", "DELETE"):

            token = request.headers.get("X-CSRF-Token")
            expected = session.get("csrf_token")

            if (
                not token
                or not expected
                or not token.isascii()
                or not secrets.compare_digest(token, expected)
            ):
                return error_response("Invalid or missing CSRF token", 403)

    @app.after_request
    def prevent_private_caching(response):

        if request.path.startswith(("/api/", "/admin")):
            response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "same-origin"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; img-src 'self' https:; style-src 'self' https://fonts.googleapis.com 'unsafe-inline'; font-src 'self' https://fonts.gstatic.com; frame-ancestors 'none'; base-uri 'self'; form-action 'self'"
        )

        return response

    @app.route("/api", methods=["GET"])
    def home():

        return (
            jsonify({"message": "Welcome to FoodExpress API", "status": "running"}),
            200,
        )

    return app


app = create_app()


if __name__ == "__main__":

    app.run(host="127.0.0.1", port=5000, debug=app.config["DEBUG"])
