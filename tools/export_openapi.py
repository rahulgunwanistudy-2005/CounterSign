"""Print the API schema. The web app's types are generated from it."""

import json

from apps.api.main import create_api
from packages.application.app import build_app
from packages.settings import Settings
from packages.storage.database import build_engine, build_sessions

if __name__ == "__main__":
    settings = Settings(_env_file=None)
    api = create_api(build_app(settings, build_sessions(build_engine(settings.database_url))))
    paths = {path: item for path, item in api.openapi()["paths"].items() if "/acp" not in path}
    print(json.dumps({**api.openapi(), "paths": paths}, indent=1))
