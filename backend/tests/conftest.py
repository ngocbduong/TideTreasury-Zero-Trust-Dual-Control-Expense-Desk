import os

# Demo sign-in has to be asked for. Set before any test imports app.main, which builds the app.
os.environ["AUTH_MODE"] = "demo"
