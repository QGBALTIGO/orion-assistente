"""Bounded live invalidations; Redis never stores the coordinates themselves."""
import asyncio
from contextlib import suppress
from app.panel_auth import _redis
from redis.exceptions import RedisError

slots=asyncio.Semaphore(32)

def channel(tenant):
    return f"orion:delivery:live:{tenant}"

async def changed(tenant):
    client=_redis()
    try:
        await asyncio.wait_for(client.publish(channel(tenant),"changed"),timeout=.6)
    except (RedisError,OSError,TimeoutError):
        pass
    finally:
        with suppress(Exception):await client.aclose()

async def changes(tenant,request):
    # A five-second heartbeat also expires stale GPS and recovers missed events.
    # Coalesce simultaneous couriers without keeping an open DB transaction.
    while not await request.is_disconnected():
        client=_redis()
        subscriber=client.pubsub()
        try:
            await subscriber.subscribe(channel(tenant))
            while not await request.is_disconnected():
                event=await subscriber.get_message(ignore_subscribe_messages=True,timeout=2)
                if event:
                    await asyncio.sleep(.25)
                    while await subscriber.get_message(ignore_subscribe_messages=True,timeout=0):pass
                    yield None
                else:
                    # Snapshot every ~2 s when idle; clients may fall back to GET.
                    await asyncio.sleep(1)
                    yield None
        except (RedisError,OSError,TimeoutError):
            await asyncio.sleep(5)
            yield None
        finally:
            with suppress(Exception):await subscriber.aclose()
            with suppress(Exception):await client.aclose()
