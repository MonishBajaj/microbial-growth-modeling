"""Ask MEATER Cloud directly which probes it lists for an account.

Use this when the dashboard says "MEATER Cloud lists no probes". It bypasses
the dashboard: if this script also gets an empty list, the problem is on the
MEATER app / account side, not in the dashboard.

    python3 scripts/meater_check.py

Standard library only, so it runs on any Python 3 without installing anything.
It asks for the email and password (the password is not shown or saved), then
checks GET /devices every 30 s for 3 minutes (MEATER recommends at most
2 requests per minute) and prints exactly what MEATER returns.
"""

import getpass
import json
import sys
import time
import urllib.error
import urllib.request

BASE = 'https://public-api.cloud.meater.com/v1'
CHECKS = 6
EVERY_SECONDS = 30


def call(method, path, body=None, token=None):
    """Return (HTTP status, parsed JSON or raw text)."""
    headers = {'Content-Type': 'application/json', 'Accept': 'application/json'}
    if token:
        headers['Authorization'] = f'Bearer {token}'
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(BASE + path, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            status, text = resp.status, resp.read().decode()
    except urllib.error.HTTPError as err:
        status, text = err.code, err.read().decode(errors='replace')
    try:
        return status, json.loads(text)
    except ValueError:
        return status, text


def main():
    email = input('MEATER email: ').strip()
    password = getpass.getpass('MEATER password (hidden): ')

    status, body = call('POST', '/login', {'email': email, 'password': password})
    if status != 200:
        print(f'Sign-in failed: HTTP {status} {str(body)[:200]}')
        print('-> This email/password is not a MEATER Cloud account, or the password differs.')
        return 1
    token = body['data']['token']
    print(f'Signed in to MEATER Cloud as {email}.')

    for attempt in range(1, CHECKS + 1):
        status, body = call('GET', '/devices', token=token)
        stamp = time.strftime('%H:%M:%S')
        if status != 200:
            print(f'[{stamp}] GET /devices failed: HTTP {status} {str(body)[:200]}')
        else:
            devices = body.get('data', {}).get('devices', [])
            if devices:
                print(f'[{stamp}] MEATER lists {len(devices)} probe(s):')
                print(json.dumps(devices, indent=2))
                print('-> MEATER sees the probe. The dashboard should find it with this same email.')
                return 0
            print(f'[{stamp}] Check {attempt}/{CHECKS}: MEATER lists no probes for this account.')
        if attempt < CHECKS:
            time.sleep(EVERY_SECONDS)

    print('\nMEATER Cloud never listed a probe for this account.')
    print('-> The probe is not reaching MEATER Cloud under this email. Check, in the MEATER app:')
    print('   1. Settings -> MEATER Cloud is ON and shows this same email.')
    print('   2. The probe is out of the charger and shows a live temperature in the app.')
    print('   3. No other phone/tablet nearby has the MEATER app connected to this probe.')
    print('   4. Keep the app open on screen (and a cook running) while this script checks.')
    return 2


if __name__ == '__main__':
    sys.exit(main())
