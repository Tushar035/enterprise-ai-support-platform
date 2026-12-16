
from pwdlib import PasswordHash


# Create password hashing utility
# This configures a recommended password-hashing algorithm. With our Argon2 dependency, this uses Argon2id.
password_hash = PasswordHash.recommended()

# This transforms the plain-text password into a secure hash.
def hash_password(password: str) -> str:

    return password_hash.hash(password)

# This checks whether a supplied password matches the stored hash.It does not decrypt the hash.
def verify_password(
    password: str,
    hashed_password: str
) -> bool:

    return password_hash.verify(
        password,
        hashed_password
    )
