import os
import tempfile

# Demo sign-in has to be asked for. Set before any test imports app.main, which builds the app.
os.environ["AUTH_MODE"] = "demo"
os.environ["ALLOWED_HOSTS"] = "testserver"
# That app opens its database at once, and it must not be the one of the developer
os.environ["TIDETREASURY_DB"] = os.path.join(tempfile.mkdtemp(prefix="tidetreasury-tests-"), "default.db")
