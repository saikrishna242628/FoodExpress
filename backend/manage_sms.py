"""Record or revoke a customer/phone pairing after independent ownership proof."""

import argparse
from getpass import getpass, GetPassWarning
import os
import warnings

from email_validator import validate_email
from dotenv import load_dotenv

from services import sms, sms_store
from services.auth_service import generate_user_id


def main():
    load_dotenv()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("verify", "revoke"))
    args = parser.parse_args()
    os.umask(0o077)
    # Do not fall back to echoed input on an unsupported terminal.
    warnings.filterwarnings("error", category=GetPassWarning)
    try:
        email = getpass("Customer account email (hidden): ").strip()
        owner = generate_user_id(
            validate_email(email, check_deliverability=False).normalized
        )
        if args.action == "revoke":
            sms_store.revoke(owner)
            print("Verification revoked. Existing consents cannot be reused.")
            return
        number = sms.normalize(
            getpass("Independently verified Indian mobile (hidden): ")
        )
        if not number:
            raise ValueError("Invalid number")
        if os.getenv("SMS_SANDBOX_MODE", "true").lower() == "true":
            if number != sms.normalize(os.getenv("SMS_TEST_PHONE")):
                raise ValueError("Not configured")
        if (
            input(
                "After verifying control of both this account and phone, type VERIFIED: "
            )
            != "VERIFIED"
        ):
            raise ValueError("Proof required")
        sms_store.verify(owner, number)
        print("Ownership recorded for 90 days. Each order still requires consent.")
    except Exception:
        raise SystemExit(
            "No verification change confirmed. Check the inputs and private SMS store."
        ) from None


if __name__ == "__main__":
    main()
