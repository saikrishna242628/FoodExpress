
from flask import Blueprint, jsonify, current_app

health_bp = Blueprint("health", __name__)


@health_bp.route("/api/health", methods=["GET"])
def health_check():

    return jsonify({
        "success": True,
        "message": "FoodExpress backend is running!",
        "application": current_app.config["APP_NAME"],
        "environment": current_app.config["ENVIRONMENT"]
    }), 200

