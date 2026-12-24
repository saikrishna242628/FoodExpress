from utils.responses import error_response


def register_error_handlers(app):

    @app.errorhandler(400)
    def bad_request(error):
        return error_response("Bad request", 400)

    @app.errorhandler(401)
    def unauthorized(error):
        return error_response("Authentication required", 401)

    @app.errorhandler(403)
    def forbidden(error):
        return error_response("Access denied", 403)

    @app.errorhandler(404)
    def not_found(error):
        from flask import request

        if not request.path.startswith("/api/"):
            return (
                '<title>FoodExpress</title><main style="font:24px sans-serif;padding:10%;background:#fff9f2"><h1>404</h1><a href="/">Return to FoodExpress</a></main>',
                404,
            )
        return error_response("Resource not found", 404)

    @app.errorhandler(405)
    def method_not_allowed(error):
        return error_response("Method not allowed", 405)

    @app.errorhandler(413)
    def too_large(error):
        return error_response("Request too large", 413)

    @app.errorhandler(500)
    def internal_server_error(error):
        return error_response("Internal server error", 500)
