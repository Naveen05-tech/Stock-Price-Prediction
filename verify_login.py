import requests
import sys

base_url = "http://127.0.0.1:5000"
s = requests.Session()

print("1. Checking Root Redirect...")
r = s.get(base_url + '/', allow_redirects=False)
if r.status_code == 302 and 'login' in r.headers.get('Location', ''):
    print("PASS: Redirects to login")
else:
    print(f"FAIL: Status {r.status_code}, Location {r.headers.get('Location')}")

print("\n2. Checking Register...")
# Use a random email to avoid uniqueness error on re-run
import random
email = f"user{random.randint(1000,9999)}@test.com"
r = s.post(base_url + '/login', data={'action': 'register', 'email': email, 'password': 'pass'})
if r.status_code == 200 and 'StockWise' in r.text: # Assuming index page has "StockWise"
    print("PASS: Registered and logged in (Redirected to index)")
else:
    print(f"FAIL: Status {r.status_code}, URL {r.url}")

print("\n3. Checking Logout...")
r = s.get(base_url + '/logout', allow_redirects=False)
if r.status_code == 302 and 'login' in r.headers.get('Location', ''):
    print("PASS: Logout redirects to login")
else:
    print(f"FAIL: Status {r.status_code}, Location {r.headers.get('Location')}")

print("\n4. Checking Google Mock...")
s.cookies.clear() # Ensure logged out
r = s.get(base_url + '/google_login', allow_redirects=False)
if r.status_code == 302 and 'index' in r.headers.get('Location', '') or '/' == r.headers.get('Location', ''):
    # Depending on how url_for('index') resolves, usually /
    print("PASS: Google mock redirects to index")
else:
    print(f"FAIL: Status {r.status_code}, Location {r.headers.get('Location')}")
