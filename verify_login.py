"""
verify_login.py – Integration tests for the StockWise Flask app.
Run while the Flask dev server is active:  python verify_login.py
"""
import random
import sys
import requests

BASE = "http://127.0.0.1:5000"
PASS = "\033[92mPASS\033[0m"
FAIL = "\033[91mFAIL\033[0m"

s = requests.Session()
results = []


def check(name: str, condition: bool, detail: str = ""):
    status = PASS if condition else FAIL
    print(f"  {status}  {name}" + (f" — {detail}" if detail else ""))
    results.append(condition)


# ── 1. Unauthenticated redirect ────────────────────────────────────────────────
print("\n[1] Root → login redirect (unauthenticated)")
r = s.get(BASE + "/", allow_redirects=False)
check("Redirects to /login", r.status_code == 302 and "login" in r.headers.get("Location", ""),
      f"status={r.status_code} loc={r.headers.get('Location')}")

# ── 2. Invalid registration ────────────────────────────────────────────────────
print("\n[2] Register with bad email")
r = s.post(BASE + "/login", data={"action": "register", "email": "notanemail", "password": "validpass"}, allow_redirects=True)
check("Rejected bad email", "invalid email" in r.text.lower(), f"status={r.status_code}")

print("\n[3] Register with short password")
r = s.post(BASE + "/login", data={"action": "register", "email": "a@b.com", "password": "123"}, allow_redirects=True)
check("Rejected short password", "password" in r.text.lower(), f"status={r.status_code}")

# ── 3. Valid registration ──────────────────────────────────────────────────────
email = f"user{random.randint(10000, 99999)}@test.com"
print(f"\n[4] Register new account ({email})")
r = s.post(BASE + "/login", data={"action": "register", "email": email, "password": "securepass123"}, allow_redirects=True)
check("Registered and reached index", r.status_code == 200 and ("StockWise" in r.text or "predict" in r.text.lower()),
      f"status={r.status_code} url={r.url}")

# ── 4. Duplicate registration ──────────────────────────────────────────────────
print("\n[5] Duplicate registration")
s2 = requests.Session()
r = s2.post(BASE + "/login", data={"action": "register", "email": email, "password": "securepass123"}, allow_redirects=True)
check("Rejected duplicate email", "already" in r.text.lower(), f"status={r.status_code}")

# ── 5. Logout ──────────────────────────────────────────────────────────────────
print("\n[6] Logout")
r = s.get(BASE + "/logout", allow_redirects=False)
check("Logout → /login", r.status_code == 302 and "login" in r.headers.get("Location", ""),
      f"loc={r.headers.get('Location')}")

# Ensure session is cleared
r = s.get(BASE + "/", allow_redirects=False)
check("Session cleared after logout", r.status_code == 302 and "login" in r.headers.get("Location", ""))

# ── 6. Login with correct credentials ─────────────────────────────────────────
print("\n[7] Login with correct credentials")
r = s.post(BASE + "/login", data={"action": "login", "email": email, "password": "securepass123"}, allow_redirects=True)
check("Login succeeds", r.status_code == 200 and r.url.endswith("/"), f"url={r.url}")

# ── 7. Login with wrong password ──────────────────────────────────────────────
print("\n[8] Login with wrong password")
s3 = requests.Session()
r = s3.post(BASE + "/login", data={"action": "login", "email": email, "password": "wrongpassword"}, allow_redirects=True)
check("Wrong password rejected", "invalid" in r.text.lower(), f"status={r.status_code}")

# ── 8. Predict endpoint (unauthenticated) ──────────────────────────────────────
print("\n[9] /predict without auth")
r = s3.post(BASE + "/predict", json={"ticker": "AAPL"})
check("Returns 401", r.status_code == 401)

# ── 9. Predict endpoint (authenticated) ────────────────────────────────────────
print("\n[10] /predict AAPL (authenticated — may be slow)")
r = s.post(BASE + "/predict", json={"ticker": "AAPL", "days": 10})
if r.status_code == 200:
    data = r.json()
    check("Has 'predicted' key",   "predicted"   in data)
    check("Has 'fundamental' key", "fundamental" in data)
    check("Has 'technical' key",   "technical"   in data)
    check("Has 'model_metrics'",   "model_metrics" in data)
    check("Predicted is a list",   isinstance(data.get("predicted"), list))
else:
    check(f"Predict AAPL returned 200", False, f"status={r.status_code} body={r.text[:200]}")

# ── 10. Invalid ticker ─────────────────────────────────────────────────────────
print("\n[11] /predict invalid ticker")
r = s.post(BASE + "/predict", json={"ticker": "!!!INVALID!!!"})
check("Returns 400", r.status_code == 400, f"status={r.status_code}")

# ── 11. Google mock ────────────────────────────────────────────────────────────
print("\n[12] Google mock login")
s4 = requests.Session()
r = s4.get(BASE + "/google_login", allow_redirects=False)
check("Google mock → index", r.status_code == 302 and ("/" in r.headers.get("Location", "") or "index" in r.headers.get("Location", "")),
      f"loc={r.headers.get('Location')}")

# ── Summary ────────────────────────────────────────────────────────────────────
total  = len(results)
passed = sum(results)
print(f"\n{'='*50}")
print(f"Results: {passed}/{total} passed")
if passed < total:
    sys.exit(1)