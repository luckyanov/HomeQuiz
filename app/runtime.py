# app/runtime.py
from app.ws.connection_manager import ConnectionManager
from app.game import GameEngine

manager = ConnectionManager()
game_engine = GameEngine()
