"""Scramble phone numbers, bank accounts and addresses as soon as a file is loaded.

The same value always gives the same code on this computer, so links still work, but the code cannot
be turned back without the key. Keep data/secret.key safe and private: if it is lost, new files will
no longer match saved claims. Set DARWIN_KEY to supply the key another way.
"""
import hashlib, hmac, os, re, secrets
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONTACTS = {'phone': 'PH', 'bank_account': 'BA', 'address': 'AD'}
SCRAMBLED = re.compile(r'(PH|BA|AD)-[0-9a-f]{16}')


def key():
    if os.getenv('DARWIN_KEY'):
        return os.environ['DARWIN_KEY'].encode()
    path = Path(os.getenv('DARWIN_KEY_FILE') or ROOT / 'data/secret.key')
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        try:
            with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), 'w') as f:
                f.write(secrets.token_hex(32))
        except FileExistsError:
            pass
    return path.read_text().strip().encode()


def tidy(field, value):
    """Remove differences that do not matter, such as spaces or a country code."""
    if field == 'phone':
        return re.sub(r'\D', '', value)[-10:]
    if field == 'bank_account':
        return re.sub(r'[^A-Z0-9]', '', value.upper())
    return ' '.join(re.sub(r'[^a-z0-9 ]', ' ', value.lower()).split())


def scramble(field, values):
    """Return the column with each value replaced by a code. Already scrambled values stay as they are."""
    secret, codes = key(), {}
    for value in values.dropna().unique():
        clean = tidy(field, value)
        codes[value] = value if SCRAMBLED.fullmatch(value) else (
            f"{CONTACTS[field]}-{hmac.new(secret, (field + clean).encode(), hashlib.sha256).hexdigest()[:16]}" if clean else None)
    return values.map(codes).astype('string')
