"""Where requests arrive. One router per part of the app a person sees:

* `shelf`  — the stories you have, the worlds you can start, making new ones
* `play`   — one story being played: saying, moving, reading, the stream
* `home`   — the client page itself, and the model settings

Every endpoint receives the running app's `Service` through `Depends`
rather than closing over it, so each can be read, and tested, on its own.
"""
from fabula.routes import home, play, shelf

ROUTERS = (shelf.router, play.router, home.router)
