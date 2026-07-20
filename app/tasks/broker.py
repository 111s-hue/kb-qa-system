from taskiq_redis import RedisStreamBroker

from app.config import get_settings


broker = RedisStreamBroker(url=get_settings().redis_url)
