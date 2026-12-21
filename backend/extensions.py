"""Shared Flask extensions (created once, bound to the app in the factory)."""
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address

limiter = Limiter(get_remote_address, storage_uri="memory://")
