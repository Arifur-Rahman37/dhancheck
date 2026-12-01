import os

# Tests use tiny random-weight models. Never let them pick up the real models/ood_ref.npz.
os.environ["DHAN_OOD_PATH"] = "tests/_no_such_guard.npz"
# Tests never touch the real database, secret or outbox.
os.environ["DHAN_DB_URL"] = "sqlite://"
os.environ["DHAN_SECRET"] = "test-secret"
os.environ["DHAN_DEMO_SEED"] = "0"
